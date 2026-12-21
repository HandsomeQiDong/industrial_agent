from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
import pytest
import psycopg
from test_business_integrity import service,read
from test_production_plans import planning,create as create_plan,act as plan_act

@pytest.fixture
def execution(client,planning):
    identifier=create_plan(client,planning)
    result=plan_act(client,identifier,'confirm');assert result.status_code==200,result.text
    return {**planning,'plan_id':identifier}

def wo(client,p,quantity=6,remark=''):
    response=client.post('/api/work-orders',json={'plan_id':p['plan_id'],'owner_id':p['owner_id'],'remark':remark,'quantity':quantity,'start_date':p['start_date'],'finish_date':p['finish_date']})
    assert response.status_code==201,response.text
    return response.json()['work_order_id']
def current(identifier):return read('SELECT *,xmin::text AS version FROM public.production_work_orders WHERE work_order_id=%s',(identifier,))[0]
def action(client,identifier,action,reason=''):
    return client.patch('/api/work-orders',json={'work_order_id':identifier,'version':current(identifier)['version'],'action':action,'reason':reason})
def run(client,identifier):
    for state in ('release','start'):
        r=action(client,identifier,state);assert r.status_code==200,r.text
def report(client,identifier,good=0,scrap=0,**changes):
    return client.post('/api/work-orders/reports',json={'work_order_id':identifier,'good_quantity':good,'scrap_quantity':scrap,**changes})
def progress(identifier):return read('SELECT * FROM public.plan_execution WHERE plan_id=%s',(identifier,))[0]

def test_batch_scrap_replenishment_and_real_progress(client,execution):
    w=wo(client,execution);run(client,w)
    result=report(client,w,4,2,minutes=30,issue='铸件不良')
    assert result.status_code==201,result.text
    assert action(client,w,'finish').status_code==200
    p=progress(execution['plan_id']);assert p['good_quantity']==4 and p['scrap_quantity']==2 and str(p['completion_percent'])=='66.67'
    detail=lambda:client.get('/api/production-plans',params={'selected':execution['plan_id']}).json()['selected']
    assert detail()['gap']==2 and not detail()['close_ready']
    replacement=wo(client,execution,2,'铸件不良补产');run(client,replacement)
    assert report(client,replacement,2).status_code==201
    assert action(client,replacement,'finish').status_code==200
    p=progress(execution['plan_id']);assert p['good_quantity']==6 and p['execution_status']=='已完成'
    assert service.query_table('orders',{'order_id':execution['order_id']})['data'][0]['status']=='待生产'
    assert detail()['good_quantity']==6 and detail()['gap']==0 and detail()['close_ready']

def test_cancel_preserves_good_and_releases_only_unfinished(client,execution):
    w=wo(client,execution);run(client,w)
    assert report(client,w,2).status_code==201
    assert action(client,w,'cancel','取消剩余任务').status_code==200
    other=wo(client,execution,5)
    assert action(client,other,'release').status_code==409
    service.update_table_row('production_work_orders',{'work_order_id':other},{'quantity':4})
    assert action(client,other,'release').status_code==200
    assert progress(execution['plan_id'])['good_quantity']==2

def test_append_only_reversal_correction_and_closed_plan(client,execution):
    w=wo(client,execution);run(client,w)
    original=report(client,w,6).json()['report_id']
    assert action(client,w,'finish').status_code==200
    assert plan_act(client,execution['plan_id'],'close','管理结束').status_code==200
    assert action(client,w,'reopen','错报更正').status_code==409
    assert plan_act(client,execution['plan_id'],'reopen','核对错报').status_code==200
    assert action(client,w,'reopen','更正合格与报废分类').status_code==200
    assert action(client,w,'resume').status_code==409
    r=report(client,w,reverses_id=original,reason='原报工分类错误')
    assert r.status_code==201,r.text
    assert report(client,w,reverses_id=original,reason='重复冲销').status_code==409
    assert report(client,w,5,1,reason='更正为5合格1报废').status_code==201
    assert action(client,w,'finish').status_code==200
    assert progress(execution['plan_id'])['good_quantity']==5
    assert progress(execution['plan_id'])['scrap_quantity']==1
    records=client.get('/api/work-orders/reports',params={'work_order_id':w}).json()['items']
    assert len(records)==3 and any(r['reversed'] for r in records)
    with pytest.raises(ValueError):service.update_table_row('production_reports',{'report_id':original},{'good_quantity':0})
    with pytest.raises(ValueError):service.delete_table_row('production_reports',{'report_id':original},confirm=True)

def test_plan_freeze_unfinished_close_and_work_order_freeze(client,execution):
    w=wo(client,execution)
    assert plan_act(client,execution['plan_id'],'revoke','调整').status_code==409
    assert plan_act(client,execution['plan_id'],'close','还有工单').status_code==409
    run(client,w)
    with pytest.raises(ValueError):service.update_table_row('production_work_orders',{'work_order_id':w},{'quantity':5})
    assert action(client,w,'finish').status_code==409
    assert action(client,w,'pause','缺料待处理').status_code==200
    assert report(client,w,1).status_code==409
    assert action(client,w,'resume').status_code==200
    assert report(client,w,1).status_code==201
    assert action(client,w,'cancel','保留产出，取消余量').status_code==200
    assert plan_act(client,execution['plan_id'],'revoke','已有报工').status_code==409
    assert plan_act(client,execution['plan_id'],'close','结束管理').status_code==200

def test_atomic_events_notifications_and_account_scope(client,execution):
    w=wo(client,execution);run(client,w)
    user=client.get('/api/auth/me').json()['user_id']
    own=client.get('/api/work-orders?mine=1').json();assert w in [r['work_order_id'] for r in own['items']]
    assert read("SELECT 1 FROM auth.notifications WHERE recipient_id=%s AND page_name='planning.work-orders' AND record_id=%s",(user,w))
    before=len(read('SELECT 1 FROM public.production_events WHERE work_order_id=%s',(w,)))
    assert report(client,w,7,issue='失败的报工不应通知').status_code==409
    assert len(read('SELECT 1 FROM public.production_events WHERE work_order_id=%s',(w,)))==before
    body={'work_order_id':w,'report_id':str(uuid4()),'good_quantity':1,'issue':'真实异常'}
    assert client.post('/api/work-orders/reports',json=body).status_code==201
    assert client.post('/api/work-orders/reports',json=body).status_code==201
    assert len(read('SELECT 1 FROM public.production_reports WHERE report_id=%s',(body['report_id'],)))==1
    assert read("SELECT 1 FROM auth.notifications WHERE body='真实异常' AND recipient_id=%s",(user,))
    del client.headers['X-CSRF-Token'];assert report(client,w,1).status_code==403
    client.cookies.clear();assert client.get('/api/work-orders').status_code==401

def test_my_todo_filters_keep_history_accessible(client,execution):
    w=wo(client,execution);run(client,w)
    assert w in [x['work_order_id'] for x in client.get('/api/work-orders?mine=1&todo=1').json()['items']]
    assert report(client,w,6).status_code==201
    assert action(client,w,'finish').status_code==200
    result=client.get('/api/work-orders',params={'mine':'1','todo':'1','selected':w}).json()
    assert w not in [x['work_order_id'] for x in result['items']]
    assert result['selected']['status']=='已完工'

@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_release_cannot_overallocate(client,execution,isolation):
    ids=[wo(client,execution,4),wo(client,execution,4)];barrier=Barrier(2)
    def release(identifier):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation);conn.execute('SELECT count(*) FROM public.production_work_orders').fetchone();barrier.wait(timeout=10)
                conn.execute("UPDATE public.production_work_orders SET status='已下达' WHERE work_order_id=%s",(identifier,))
            return 'ok'
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure):return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(release,ids))
    assert sorted(result)==['ok','rejected']
    assert progress(execution['plan_id'])['pending_quantity']==4

@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_reports_cannot_overreport(client,execution,isolation):
    w=wo(client,execution);run(client,w);barrier=Barrier(2)
    def produce(_):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation);conn.execute('SELECT count(*) FROM public.production_reports').fetchone();barrier.wait(timeout=10)
                conn.execute('INSERT INTO public.production_reports(work_order_id,good_quantity) VALUES(%s,4)',(w,))
            return 'ok'
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure):return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(produce,range(2)))
    assert sorted(result)==['ok','rejected']
    assert progress(execution['plan_id'])['good_quantity']==4
