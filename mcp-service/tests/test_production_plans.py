from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
from uuid import uuid4
import psycopg
import pytest
from test_business_integrity import service,read,order_form,TODAY
from test_product_bom import create as create_bom,enable


@pytest.fixture
def planning(client,customer):
    order=service.insert_table_row('orders',order_form(customer,quantity=10))
    bom=create_bom(client)
    enable(client,bom)
    owner=client.get('/api/auth/me').json()['user_id']
    body=dict(order_id=order['order_id'],bom_id=bom,owner_id=owner,quantity=6,start_date=TODAY.isoformat(),finish_date=(TODAY+timedelta(days=10)).isoformat())
    return body


def current(identifier):return read('SELECT *,xmin::text AS version FROM public.production_plans WHERE plan_id=%s',(identifier,))[0]
def create(client,body):
    response=client.post('/api/production-plans',json=body)
    assert response.status_code==201,response.text
    return response.json()['plan_id']
def act(client,identifier,action,reason=''):
    return client.patch('/api/production-plans',json={'plan_id':identifier,'version':current(identifier)['version'],'action':action,'reason':reason})


def test_split_reservation_and_release(client,planning):
    a=create(client,planning);b=create(client,planning)
    assert client.get('/api/production-plans/options',params={'order_id':planning['order_id']}).json()['order']['reserved_quantity']==0
    assert act(client,a,'confirm').status_code==200
    over=act(client,b,'confirm');assert over.status_code==409 and '4 台' in over.json()['error']
    assert act(client,a,'revoke').status_code==409
    assert act(client,a,'revoke','调整批次').status_code==200
    assert act(client,b,'confirm').status_code==200
    assert act(client,b,'cancel','取消本批').status_code==200
    assert act(client,a,'confirm').status_code==200
    assert act(client,a,'close','计划管理结束，非报工').status_code==200
    assert act(client,b,'confirm').status_code==409
    assert client.get('/api/production-plans/options',params={'order_id':planning['order_id']}).json()['order']['reserved_quantity']==6
    assert service.query_table('orders',{'order_id':planning['order_id']})['data'][0]['status']=='待生产'


def test_dates_bom_and_terminal_order(client,planning):
    assert client.post('/api/production-plans',json={**planning,'finish_date':(TODAY-timedelta(days=1)).isoformat()}).status_code==422
    a=create(client,{**planning,'finish_date':(TODAY+timedelta(days=40)).isoformat()})
    assert act(client,a,'confirm').status_code==409
    service.update_table_row('production_plans',{'plan_id':a},{'delay_reason':'客户沟通后延后'})
    assert act(client,a,'confirm').status_code==200
    b=create(client,{**planning,'bom_id':None})
    assert act(client,b,'confirm').status_code==409
    service.update_table_row('orders',{'order_id':planning['order_id']},{'status':'已交付','actual_delivery_date':TODAY.isoformat()})
    assert act(client,b,'confirm').status_code==409
    assert client.post('/api/production-plans',json=planning).status_code==409
    assert act(client,a,'close','销售已交付，结束计划').status_code==200


def test_freeze_history_and_order_guard(client,planning):
    a=create(client,planning)
    assert act(client,a,'confirm').status_code==200
    for fields in ({'quantity':7},{'remark':'绕过冻结'},{'start_date':(TODAY+timedelta(days=1)).isoformat()}):
        with pytest.raises(ValueError):service.update_table_row('production_plans',{'plan_id':a},fields)
    for fields in ({'quantity':5},{'product':'其他产品'},{'status':'已取消'},{'bom_id':planning['bom_id']}):
        with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':planning['order_id']},fields)
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('DELETE FROM public.production_plans WHERE plan_id=%s',(a,))
    assert act(client,a,'revoke','调整数量').status_code==200
    service.update_table_row('production_plans',{'plan_id':a},{'quantity':4,'history':[]})
    history=current(a)['history']
    assert len(history)==4 and history[-1]['by']=='MCP/数据库'
    assert history[-1]['before']['quantity']==6 and history[-1]['after']['quantity']==4


def test_bom_historical_version_and_materials(client,planning):
    a=create(client,planning);assert act(client,a,'confirm').status_code==200
    service.update_table_row('product_boms',{'bom_id':planning['bom_id']},{'status':'已停用'})
    result=client.get('/api/production-plans/materials',params={'plan_id':a})
    assert result.status_code==200,result.text
    assert result.json()['quantity']==6
    assert result.json()['materials'][0]['required_quantity']=='12.000000'
    assert act(client,a,'close','版本停用后保留历史用料').status_code==200
    assert str(current(a)['bom_id'])==planning['bom_id']


def test_invalid_bom_date_and_matching(client,planning):
    other=create_bom(client,product_name='其他产品');enable(client,other)
    a=create(client,{**planning,'bom_id':other})
    assert act(client,a,'confirm').status_code==409
    future=create_bom(client,valid_from=(TODAY-timedelta(days=3)).isoformat(),valid_to=(TODAY+timedelta(days=1)).isoformat());enable(client,future)
    b=create(client,{**planning,'bom_id':future,'start_date':(TODAY+timedelta(days=2)).isoformat()})
    assert act(client,b,'confirm').status_code==409


def test_idempotent_create_versions_auth(client,planning):
    body={**planning,'plan_id':str(uuid4())}
    a=create(client,body);assert create(client,body)==a
    assert len(read('SELECT 1 FROM public.production_plans WHERE plan_id=%s',(a,)))==1
    version=current(a)['version']
    service.update_table_row('production_plans',{'plan_id':a},{'remark':'MCP已更新'})
    assert client.put('/api/production-plans',json={**planning,'plan_id':a,'version':version}).status_code==409
    assert client.get('/api/production-plans',params={'order':planning['order_id'],'selected':a}).json()['selected']['plan_id']==a
    del client.headers['X-CSRF-Token']
    assert client.post('/api/production-plans',json=planning).status_code==403
    client.cookies.clear();assert client.get('/api/production-plans').status_code==401


def test_quantity_and_inactive_owner(client,planning):
    for quantity in (0,-1,1.5,True):
        assert client.post('/api/production-plans',json={**planning,'quantity':quantity}).status_code==422
        with pytest.raises(ValueError):service.insert_table_row('production_plans',{**planning,'quantity':quantity})
    with service.get_connection() as conn:
        other=conn.execute('INSERT INTO auth.users(username,password_hash) VALUES(%s,%s) RETURNING user_id',
            ('plan-owner-'+uuid4().hex,service.password_hash('test-only'))).fetchone()['user_id']
    a=create(client,{**planning,'owner_id':str(other)})
    assert act(client,a,'confirm').status_code==200
    with service.get_connection() as conn:conn.execute('UPDATE auth.users SET is_active=false WHERE user_id=%s',(other,))
    assert act(client,a,'close','负责人离职后保留历史').status_code==200
    assert client.post('/api/production-plans',json={**planning,'owner_id':str(other)}).status_code==409


@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_confirmation_never_overbooks(client,planning,isolation):
    identifiers=[create(client,planning),create(client,planning)]
    barrier=Barrier(2)
    def confirm(identifier):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation)
                conn.execute('SELECT count(*) FROM public.production_plans').fetchone()
                barrier.wait(timeout=10)
                conn.execute("UPDATE public.production_plans SET status='已确认' WHERE plan_id=%s",(identifier,))
            return 'ok'
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure):return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(confirm,identifiers))
    assert sorted(result)==['ok','rejected']
    assert read("SELECT sum(quantity) AS n FROM public.production_plans WHERE order_id=%s AND status='已确认'",(planning['order_id'],))[0]['n']==6
