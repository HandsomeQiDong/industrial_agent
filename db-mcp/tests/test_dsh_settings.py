from concurrent.futures import ThreadPoolExecutor
from threading import Event
import pytest
from test_business_integrity import read
from test_user_management import admin,create,session


def dsh_edit(http,**changes):
    return {'version':http.get('/api/settings/dsh').json()['version'],'dsh_web_url':'http://47.102.49.127:3080/','reason':'DSH入口测试',**changes}


def test_save_dsh_audit_cas_preserves_enterprise_information(admin):
    http,_=admin;before=http.get('/api/settings').json()
    body=dsh_edit(http,dsh_web_url='HTTPS://DSH.EXAMPLE.COM/workspace/')
    response=http.put('/api/settings/dsh',json=body);assert response.status_code==200,response.text
    assert response.json()['dsh_web_url']=='https://dsh.example.com/workspace/'
    after=http.get('/api/settings').json()
    assert all(before[key]==after[key] for key in ['company_name','short_name','platform_name','logo_url'])
    assert http.put('/api/settings/dsh',json=body).status_code==409
    entry=http.get('/api/settings/audit').json()['items'][0]
    assert entry['after_data']['dsh_web_url']=='https://dsh.example.com/workspace/'
    # Existing enterprise writes cannot erase the independently managed DSH address.
    fields={key:after[key] for key in ['company_name','short_name','platform_name','version']}
    assert http.put('/api/settings',json={**fields,'short_name':'入口配置独立保存','reason':'修改简称'}).status_code==200
    assert http.get('/api/settings/dsh').json()['dsh_web_url']=='https://dsh.example.com/workspace/'
    reset=http.put('/api/settings/dsh',json=dsh_edit(http,dsh_web_url=None))
    assert reset.status_code==200 and reset.json()['dsh_web_url'] is None
    total=http.get('/api/settings/audit').json()['total']
    assert http.put('/api/settings/dsh',json=dsh_edit(http,dsh_web_url='')).status_code==200
    assert http.get('/api/settings/audit').json()['total']==total


@pytest.mark.parametrize('value',['javascript:alert(1)','//example.com/','http://','http://bad host/','http://a:99999/','http://a:0/','http://user:pass@example.com/','http://example.com/?token=secret','http://example.com/#token','http:\\example.com/','https://example.com/\npath'])
def test_invalid_dsh_addresses_rejected(admin,value):
    http,_=admin
    assert http.put('/api/settings/dsh',json=dsh_edit(http,dsh_web_url=value)).status_code==422


@pytest.mark.parametrize('role',['operator','viewer'])
def test_dsh_settings_admin_only(http,service,role):
    user=create(service,role);session(http,service,user)
    assert http.get('/api/settings/dsh').status_code==403
    assert http.put('/api/settings/dsh',json={}).status_code==403


def test_dsh_settings_csrf_and_not_in_public_branding(admin):
    http,_=admin;body=dsh_edit(http)
    http.headers.pop('X-CSRF-Token')
    assert http.put('/api/settings/dsh',json=body).status_code==403
    http.cookies.clear()
    assert http.get('/api/settings/dsh').status_code==401
    assert 'dsh_web_url' not in http.get('/api/branding').json()


def test_queued_dsh_write_rechecks_admin(admin,service,monkeypatch):
    import system_settings
    http,actor=admin;body=dsh_edit(http);entered,released=Event(),Event();original=system_settings.guard
    def wait(conn):
        entered.set();assert released.wait(10);original(conn)
    monkeypatch.setattr(system_settings,'guard',wait)
    with ThreadPoolExecutor(1) as pool:
        pending=pool.submit(http.put,'/api/settings/dsh',json=body)
        try:
            assert entered.wait(10)
            with service.get_connection() as conn:conn.execute("UPDATE auth.users SET role='viewer' WHERE user_id=%s",(actor['user_id'],))
        finally:released.set()
        assert pending.result(10).status_code==403
