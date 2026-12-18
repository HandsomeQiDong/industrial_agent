"""Account lifecycle, credential confidentiality, permissions and last-admin concurrency."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier,Event
from uuid import uuid4
import json

import psycopg
import pytest

from test_business_integrity import read


PASSWORD=' Initial-Password-123 '
NEW_PASSWORD=' New-Password-456 '


def create(service,role='operator',force=False,username=None):
    with service.get_connection() as conn:
        return conn.execute('''INSERT INTO auth.users(username,password_hash,role,must_change_password)
          VALUES(%s,%s,%s,%s) RETURNING user_id::text,username''',
          (username or 'account-'+uuid4().hex,service.password_hash(PASSWORD),role,force)).fetchone()


def session(http,service,user):
    token,csrf=uuid4().hex,uuid4().hex
    with service.get_connection() as conn:
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",(service.token_hash(token),user['user_id'],csrf))
    http.cookies.clear();http.cookies.set('delivery_session',token);http.headers['X-CSRF-Token']=csrf
    return token


@pytest.fixture
def admin(http,service):
    user=create(service,'admin');session(http,service,user)
    return http,user


def selected(http,identifier):
    response=http.get('/api/users',params={'selected':identifier})
    assert response.status_code==200,response.text
    return response.json()['selected']


def test_admin_list_create_idempotency_and_no_secret_fields(admin,service):
    http,user=admin
    body={'user_id':str(uuid4()),'username':'new.'+uuid4().hex,'display_name':'新同事','role':'viewer','password':PASSWORD}
    first=http.post('/api/users',json=body);assert first.status_code==201,first.text
    assert http.post('/api/users',json=body).status_code==201
    assert first.json()['must_change_password'] is True
    assert 'password_hash' not in first.text and PASSWORD not in first.text
    audit=http.get('/api/users/audit',params={'user_id':body['user_id']}).json()
    assert audit['total']==1
    assert 'password_hash' not in json.dumps(audit) and PASSWORD not in json.dumps(audit)
    assert audit['items'][0]['actor_name']==user['username']
    duplicate={**body,'user_id':str(uuid4()),'username':body['username'].upper()}
    assert http.post('/api/users',json=duplicate).status_code==409
    assert http.post('/api/users',json={**body,'user_id':str(uuid4()),'username':'x'*101}).status_code==422
    assert http.request('DELETE','/api/users',json={}).status_code==405


def test_named_admin_is_not_privileged_and_viewer_cannot_write(http,service):
    user=create(service,'viewer');session(http,service,user)
    assert http.get('/api/users').status_code==403
    assert http.get('/api/users/audit',params={'user_id':user['user_id']}).status_code==403
    for method,path in [('post','/api/orders'),('put','/api/customers'),('patch','/api/quotations'),('post','/api/boms'),('post','/api/production-plans'),('post','/api/work-orders/reports')]:
        assert getattr(http,method)(path,json={}).status_code==403
    assert http.get('/api/orders').status_code==200
    assert http.post('/api/notifications/read',json={'category':'product'}).status_code==200
    operator=create(service);session(http,service,operator)
    assert http.get('/api/users').status_code==403
    # Even a historical account literally named admin needs an explicit grant.
    literal=read("SELECT user_id::text,username FROM auth.users WHERE username='admin'")
    if not literal:literal=[create(service,username='admin')]
    session(http,service,literal[0]);assert http.get('/api/users').status_code==403


def test_first_login_password_change_blocks_business_and_revokes_sessions(http,service):
    user=create(service,force=True)
    http.cookies.clear()
    response=http.post('/api/auth/login',json={'username':user['username'],'password':PASSWORD})
    assert response.status_code==200,response.text
    http.headers['X-CSRF-Token']=response.json()['csrf_token']
    assert response.json()['must_change_password'] is True
    assert http.get('/api/orders').json()['code']=='PASSWORD_CHANGE_REQUIRED'
    assert http.post('/api/auth/password',json={'current_password':'wrong','new_password':NEW_PASSWORD}).status_code==422
    assert http.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':PASSWORD}).status_code==422
    result=http.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':NEW_PASSWORD})
    assert result.status_code==200,result.text
    assert http.get('/api/auth/me').status_code==401
    assert not read('SELECT 1 FROM auth.sessions WHERE user_id=%s',(user['user_id'],))
    assert service.authenticate(user['username'],PASSWORD) is None
    logged=service.authenticate(user['username'],NEW_PASSWORD)
    assert logged and logged['must_change_password'] is False
    assert read('SELECT last_login_at FROM auth.users WHERE user_id=%s',(user['user_id'],))[0]['last_login_at']


def test_reset_disable_role_change_and_stale_updates(admin,service):
    http,_=admin;other=create(service);old_token=uuid4().hex
    with service.get_connection() as conn:
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,'other',NOW()+INTERVAL '1 hour')",(service.token_hash(old_token),other['user_id']))
    current=selected(http,other['user_id'])
    update={'user_id':other['user_id'],'version':current['version'],'reason':'职责变更','display_name':'审核同事','role':'viewer'}
    assert http.put('/api/users',json=update).status_code==200
    assert service.session_user(old_token) is None
    assert http.put('/api/users',json=update).status_code==409
    current=selected(http,other['user_id'])
    reset=http.patch('/api/users',json={'user_id':other['user_id'],'version':current['version'],'reason':'忘记密码','action':'reset-password','password':NEW_PASSWORD})
    assert reset.status_code==200,reset.text
    assert service.authenticate(other['username'],NEW_PASSWORD)['must_change_password'] is True
    current=selected(http,other['user_id'])
    assert http.patch('/api/users',json={'user_id':other['user_id'],'version':current['version'],'reason':'离职','action':'disable'}).status_code==200
    assert service.authenticate(other['username'],NEW_PASSWORD) is None
    current=selected(http,other['user_id'])
    assert http.patch('/api/users',json={'user_id':other['user_id'],'version':current['version'],'reason':'返岗','action':'enable'}).status_code==200
    assert service.authenticate(other['username'],NEW_PASSWORD)
    records=http.get('/api/users/audit',params={'user_id':other['user_id']}).json()
    assert {entry['action'] for entry in records['items']} >= {'编辑账号资料','重置密码','停用账号','启用账号'}


def test_self_protection_csrf_and_generic_tools_cannot_manage_auth(admin,service):
    http,user=admin;current=selected(http,user['user_id'])
    for action in ('disable','enable','reset-password'):
        values={'user_id':user['user_id'],'version':current['version'],'reason':'本人','action':action}
        if action=='reset-password':values['password']=NEW_PASSWORD
        assert http.patch('/api/users',json=values).status_code==409
    assert http.put('/api/users',json={'user_id':user['user_id'],'version':current['version'],'display_name':'自己','role':'viewer','reason':'自降权'}).status_code==409
    csrf=http.headers.pop('X-CSRF-Token')
    assert http.post('/api/users',json={}).status_code==403
    http.headers['X-CSRF-Token']=csrf
    for table in ('users','sessions','user_audit','user_admin_guard'):
        with pytest.raises(ValueError):service.query_table(table,schema='auth')
        with pytest.raises(ValueError):service.update_table_row(table,{'user_id':user['user_id']},{'role':'admin'},schema='auth')


def test_login_does_not_invalidate_admin_edit_version(admin,service):
    http,_=admin;user=create(service);before=selected(http,user['user_id'])
    assert service.authenticate(user['username'],PASSWORD)
    assert selected(http,user['user_id'])['version']==before['version']
    response=http.put('/api/users',json={'user_id':user['user_id'],'version':before['version'],'display_name':'正常编辑','role':'operator','reason':'资料调整'})
    assert response.status_code==200,response.text
    assert response.json()['version']!=before['version']


def test_explicit_cli_grant_and_disabled_account(service,http):
    user=create(service);token=session(http,service,user)
    service.manage_user('grant-admin',user['username'])
    assert service.session_user(token) is None
    assert read('SELECT role FROM auth.users WHERE user_id=%s',(user['user_id'],))[0]['role']=='admin'
    assert read('SELECT action FROM auth.user_audit WHERE user_id=%s ORDER BY created_at DESC LIMIT 1',(user['user_id'],))[0]['action']=='授予管理员角色'
    disabled=create(service)
    with service.get_connection() as conn:conn.execute('UPDATE auth.users SET is_active=FALSE WHERE user_id=%s',(disabled['user_id'],))
    with pytest.raises(ValueError,match='先启用'):service.manage_user('grant-admin',disabled['username'])


def test_queued_admin_write_rechecks_revoked_role(admin,service,monkeypatch):
    import user_management
    http,actor=admin;entered,released=Event(),Event();original=user_management.guard
    username='queued-'+uuid4().hex
    def wait_for_demotion(conn):
        entered.set()
        assert released.wait(timeout=10)
        original(conn)
    monkeypatch.setattr(user_management,'guard',wait_for_demotion)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(http.post,'/api/users',json={'username':username,'display_name':'排队请求','role':'admin','password':PASSWORD})
        try:
            assert entered.wait(timeout=10)
            with service.get_connection() as conn:conn.execute("UPDATE auth.users SET role='viewer' WHERE user_id=%s",(actor['user_id'],))
        finally:released.set()
        assert pending.result(timeout=10).status_code==403
    assert not read('SELECT 1 FROM auth.users WHERE username=%s',(username,))


def test_password_guess_limit_and_append_only_audit(http,service):
    user=create(service);session(http,service,user)
    for attempt in range(5):
        response=http.post('/api/auth/password',json={'current_password':'wrong','new_password':NEW_PASSWORD})
        assert response.status_code==(401 if attempt==4 else 422)
    assert http.get('/api/auth/me').status_code==401
    with pytest.raises(psycopg.Error):
        with service.get_connection() as conn:conn.execute('DELETE FROM auth.user_audit WHERE user_id=%s',(user['user_id'],))
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('DELETE FROM auth.users WHERE user_id=%s',(user['user_id'],))


@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_disable_preserves_last_admin(service,isolation):
    a,b=create(service,'admin'),create(service,'admin');identifiers=[a['user_id'],b['user_id']]
    others=read("SELECT user_id::text FROM auth.users WHERE role='admin' AND is_active AND user_id<>ALL(%s::uuid[])",(identifiers,))
    with service.get_connection() as conn:
        conn.execute("UPDATE auth.users SET is_active=FALSE WHERE role='admin' AND is_active AND user_id<>ALL(%s::uuid[])",(identifiers,))
    barrier=Barrier(2)
    def disable(identifier):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation)
                conn.execute("SELECT count(*) FROM auth.users WHERE role='admin' AND is_active")
                barrier.wait(timeout=10)
                conn.execute('UPDATE auth.users SET is_active=FALSE WHERE user_id=%s',(identifier,))
            return True
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return False
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:outcomes=list(pool.map(disable,identifiers))
        assert sorted(outcomes)==[False,True]
        assert read("SELECT count(*) AS n FROM auth.users WHERE role='admin' AND is_active")[0]['n']==1
    finally:
        with service.get_connection() as conn:
            conn.execute('UPDATE auth.users SET is_active=TRUE WHERE user_id=ANY(%s::uuid[])',([*identifiers,*[u['user_id'] for u in others]],))
