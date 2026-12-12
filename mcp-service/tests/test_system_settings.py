"""Enterprise configuration boundaries and per-account preferences against local *_test DB."""
import base64
import json
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import psycopg
import pytest
from test_business_integrity import read
from test_user_management import admin, create, session


def edit(http,**changes):
    row=http.get('/api/settings').json()
    return {key:row[key] for key in ('company_name','short_name','platform_name','version')}|{'reason':'系统配置测试',**changes}


def png():
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00\xff\x00\x00\xff'))+chunk(b'IEND',b'')


def test_public_branding_is_minimal_and_conditional(http):
    http.cookies.clear();http.headers.pop('X-CSRF-Token',None)
    response=http.get('/api/branding');assert response.status_code==200,response.text
    assert set(response.json())=={'company_name','short_name','platform_name','logo_url','version'}
    assert http.get('/api/branding',headers={'If-None-Match':response.headers['etag']}).status_code==304
    assert http.get('/api/settings').status_code==401
    assert http.get('/api/preferences').status_code==401
    assert http.post('/api/branding',json={}).status_code==401


def test_enterprise_cas_audit_logo_and_validation(admin,service):
    http,user=admin
    before=edit(http);before_count=read('SELECT count(*) n FROM auth.settings_audit')[0]['n']
    form=before|{'short_name':'配置测试','logo_action':'replace','logo_data':'data:image/png;base64,'+base64.b64encode(png()).decode()}
    response=http.put('/api/settings',json=form);assert response.status_code==200,response.text
    assert int(response.json()['version'])==int(before['version'])+1
    logo=http.get(response.json()['logo_url']);assert logo.content==png() and logo.headers['x-content-type-options']=='nosniff'
    assert http.get('/api/branding/logo?v=old').status_code==404
    assert http.put('/api/settings',json=before).status_code==409
    items=http.get('/api/settings/audit').json();assert items['total']==before_count+1
    entry=items['items'][0];assert entry['actor_name']==user['username'] and entry['reason']=='系统配置测试'
    assert 'logo_data' not in json.dumps(entry)
    for fields in [{'company_name':'  '},{'reason':''},{'unknown':True},{'logo_action':'replace','logo_data':'https://example.com/image.png'},{'logo_action':'replace','logo_data':'data:image/png;base64,YmFk'},{'logo_action':'replace','logo_data':'data:image/svg+xml;base64,PHN2Zz4='}]:
        assert http.put('/api/settings',json=edit(http,**fields)).status_code==422
    current=edit(http)
    assert http.put('/api/settings',json=current).status_code==200
    assert http.get('/api/settings/audit').json()['total']==before_count+1
    removed=http.put('/api/settings',json=edit(http,logo_action='remove'));assert removed.status_code==200 and removed.json()['logo_url'] is None
    http.headers.pop('X-CSRF-Token');assert http.put('/api/settings',json=edit(http,short_name='CSRF')).status_code==403


@pytest.mark.parametrize('role',['operator','viewer'])
def test_ordinary_users_own_preferences_only(http,service,role):
    user=create(service,role);session(http,service,user)
    assert http.get('/api/settings').status_code==403
    assert http.get('/api/settings/audit').status_code==403
    assert http.put('/api/settings',json={}).status_code==403
    assert http.get('/api/settings/rules').json()['editable'] is False
    initial=http.get('/api/preferences').json();assert initial['version']=='0'
    assert not read('SELECT 1 FROM auth.user_preferences WHERE user_id=%s',(user['user_id'],))
    assert 'system.users' not in [page['id'] for page in initial['home_pages']]
    response=http.patch('/api/preferences',json={'version':'0','changes':{'theme':'dark','agent_width':720,'home_page':'sales.orders','nav_expanded':['sales']}})
    assert response.status_code==200,response.text
    assert response.json()['preferences']['theme']=='dark'
    assert http.patch('/api/preferences',json={'version':'0','changes':{'theme':'light'}}).status_code==409
    assert http.patch('/api/preferences',json={'version':'1','changes':{'home_page':'system.users'}}).status_code==403
    other=create(service,'viewer');session(http,service,other)
    assert http.get('/api/preferences').json()['preferences']['theme']=='light'
    assert http.patch('/api/preferences',json={'version':'0','user_id':user['user_id'],'changes':{'theme':'dark'}}).status_code==422
    session(http,service,user);assert http.get('/api/preferences').json()['preferences']['agent_width']==720
    http.headers.pop('X-CSRF-Token');assert http.patch('/api/preferences',json={'version':'1','changes':{'theme':'light'}}).status_code==403


@pytest.mark.parametrize('changes',[{}, {'theme':None},{'compact_nav':'true'},{'agent_width':841},{'agent_width':500.2},{'home_page':'inventory.raw'},{'nav_expanded':['sales','sales']},{'nav_expanded':['unknown']},{'secret':'x'}])
def test_preference_validation(client,changes):
    assert client.patch('/api/preferences',json={'version':'0','changes':changes}).status_code==422


@pytest.mark.parametrize('isolation',['read committed','repeatable read'])
def test_initial_preference_concurrency(http,service,isolation,monkeypatch):
    user=create(service);session(http,service,user)
    barrier=Barrier(2)
    # Register callbacks captured the original factory, so issue two HTTP requests at once;
    # DB-side row locking and explicit versions must prevent a double successful insert.
    def write(theme):
        barrier.wait()
        return http.patch('/api/preferences',json={'version':'0','changes':{'theme':theme}}).status_code
    # Captured factory refers to server DB_CONFIG; default isolation is configured at connection creation.
    monkeypatch.setitem(service.DB_CONFIG,'options','-c default_transaction_isolation='+isolation.replace(' ','\\ '))
    with ThreadPoolExecutor(2) as pool:statuses=list(pool.map(write,['light','dark']))
    assert sorted(statuses)==[200,409]


def test_auth_schema_remains_unavailable_to_mcp_and_audit_immutable(admin,service):
    http,user=admin
    for table in ['platform_settings','settings_audit','user_preferences']:
        with pytest.raises(ValueError):service.query_table(table,schema='auth')
    with pytest.raises(psycopg.Error):
        with service.get_connection() as conn:conn.execute('DELETE FROM auth.platform_settings')
    with pytest.raises(psycopg.Error):
        with service.get_connection() as conn:conn.execute('UPDATE auth.settings_audit SET reason=\'rewrite\'')


def test_forced_password_and_disabled_sessions_cannot_edit(http,service):
    user=create(service,force=True);session(http,service,user)
    assert http.get('/api/preferences').json()['code']=='PASSWORD_CHANGE_REQUIRED'
    assert http.get('/api/branding').status_code==200
    assert http.get('/api/settings/rules').status_code==403


def test_queued_settings_write_rechecks_revoked_admin(admin,service,monkeypatch):
    import system_settings
    http,actor=admin;entered,released=Event(),Event();original=system_settings.guard
    form=edit(http,short_name='不可提交的排队修改')
    def wait_for_demotion(conn):
        entered.set();assert released.wait(timeout=10);original(conn)
    monkeypatch.setattr(system_settings,'guard',wait_for_demotion)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(http.put,'/api/settings',json=form)
        try:
            assert entered.wait(timeout=10)
            with service.get_connection() as conn:conn.execute("UPDATE auth.users SET role='viewer' WHERE user_id=%s",(actor['user_id'],))
        finally:released.set()
        assert pending.result(timeout=10).status_code==403
    assert read('SELECT short_name FROM auth.platform_settings')[0]['short_name']!='不可提交的排队修改'
