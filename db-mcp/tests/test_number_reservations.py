"""Preallocated numbers stay stable through save, rollback and concurrent use."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
import psycopg
from test_business_integrity import read,create_quote,quote_form,TODAY
from test_sales_order_documents import form as order_form,current
from test_products import form as product_form
from test_user_management import create as create_user,session
from test_production_plans import planning,act as plan_action
from test_inventory import stock
from test_product_master import administrator

def reserve(client,kind='customers',**extra):
    r=client.post('/api/number-reservations',json={'kind':kind,**extra})
    assert r.status_code==200,r.text
    return r.json()

def headers(r):return {'X-Number-Reservation':r['token']}

@pytest.mark.parametrize('kind',['customers','orders','quotations','boms','production-plans','work-orders','products','categories','templates','racks','batches','documents'])
def test_each_number_kind_and_draft_reopen(client,service,kind):
    session(client,service,create_user(service,role='admin'))
    r=reserve(client,kind)
    assert r['number'] and reserve(client,kind,token=r['token'])==r
    assert reserve(client,kind)['number']!=r['number']

def test_customer_number_visible_before_save_and_consumed_once(client):
    before=read('SELECT count(*) AS n FROM customers')[0]['n']
    r=reserve(client)
    assert read('SELECT count(*) AS n FROM customers')[0]['n']==before
    saved=client.post('/api/customers',json={'customer_name':'编号客户-'+uuid4().hex},headers=headers(r))
    assert saved.status_code==201,saved.text
    row=client.get('/api/customers',params={'selected':saved.json()['customer_id']}).json()['selected']
    assert row['customer_code']==r['number']
    assert client.post('/api/customers',json={'customer_name':'重复编号'},headers=headers(r)).status_code==409

def test_order_multiline_rollback_keeps_reserved_document_number(client,customer,service):
    r=reserve(client,'orders');body=order_form(customer)
    uid=client.get('/api/auth/me').json()['user_id']
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:
            conn.execute("SELECT set_config('app.number_token',%s,true),set_config('app.number_user',%s,true)",(r['token'],uid))
            for quantity in (1,0):
                conn.execute('INSERT INTO orders(customer_id,customer,product,quantity,due_date) VALUES(%s,%s,%s,%s,%s)',
                    (customer['customer_id'],customer['customer_name'],'事务回滚验收',quantity,body['items'][0]['due_date']))
    assert reserve(client,'orders',token=r['token'])==r
    saved=client.post('/api/sales-orders',json=body,headers=headers(r))
    assert saved.status_code==201,saved.text
    assert saved.json()['order_id']==r['number']
    assert len(current(client,r['number'])['items'])==2

def test_quotation_and_product_keep_the_reserved_identity(client,customer):
    q=reserve(client,'quotations');result=client.post('/api/quotations',json=quote_form(customer),headers=headers(q))
    assert result.status_code==201,result.text
    row=client.get('/api/quotations',params={'selected':result.json()['quotation_id']}).json()['selected']
    assert row['quotation_number']==q['number']
    p=reserve(client,'products');result=client.post('/api/products',json=product_form(),headers=headers(p))
    assert result.status_code==201,result.text
    row=client.get('/api/products',params={'selected':result.json()['product_id']}).json()['selected']
    assert row['product_code']==p['number']

def test_tokens_are_bound_to_account_kind_and_write_permission(client,service):
    r=reserve(client)
    assert client.post('/api/products',json=product_form(),headers=headers(r)).status_code==409
    session(client,service,create_user(service,role='operator'))
    assert client.post('/api/number-reservations',json={'kind':'customers','token':r['token']}).status_code==409
    assert client.post('/api/customers',json={'customer_name':'别人的编号'},headers=headers(r)).status_code==409
    assert client.post('/api/number-reservations',json={'kind':'templates'}).status_code==409
    session(client,service,create_user(service,role='viewer'))
    assert client.post('/api/number-reservations',json={'kind':'customers'}).status_code==403

def test_parallel_allocations_are_unique(client,service):
    uid=client.get('/api/auth/me').json()['user_id']
    def allocate(_):
        with service.get_connection() as conn:return conn.execute("SELECT auth.reserve_number('customers',%s,NULL) AS r",(uid,)).fetchone()['r']['number']
    with ThreadPoolExecutor(max_workers=6) as pool:values=list(pool.map(allocate,range(18)))
    assert len(set(values))==18

def test_only_one_concurrent_insert_can_consume_a_token(client,service):
    r=reserve(client);uid=client.get('/api/auth/me').json()['user_id']
    def save(_):
        try:
            with service.get_connection() as conn:
                conn.execute("SELECT set_config('app.number_token',%s,true),set_config('app.number_user',%s,true)",(r['token'],uid))
                return conn.execute("INSERT INTO customers(customer_name) VALUES('并发编号消费') RETURNING customer_code").fetchone()['customer_code']
        except psycopg.errors.CheckViolation:return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(save,range(2)))
    assert sorted(result)==sorted([r['number'],'conflict'])

def test_reserved_bom_number_is_saved(client):
    from test_product_bom import form,current
    r=reserve(client,'boms');response=client.post('/api/boms',json=form(),headers=headers(r))
    assert response.status_code==201,response.text
    assert current(response.json()['bom_id'])['bom_code']==r['number']

def test_reserved_plan_and_work_order_numbers(client,planning):
    r=reserve(client,'production-plans');response=client.post('/api/production-plans',json=planning,headers=headers(r))
    assert response.status_code==201,response.text
    identifier=response.json()['plan_id']
    assert read('SELECT plan_number FROM production_plans WHERE plan_id=%s',(identifier,))[0]['plan_number']==r['number']
    assert plan_action(client,identifier,'confirm').status_code==200
    r=reserve(client,'work-orders');response=client.post('/api/work-orders',headers=headers(r),json={
        'plan_id':identifier,'owner_id':planning['owner_id'],'quantity':1,'start_date':planning['start_date'],'finish_date':planning['finish_date']})
    assert response.status_code==201,response.text
    assert read('SELECT work_order_number FROM production_work_orders WHERE work_order_id=%s',(response.json()['work_order_id'],))[0]['work_order_number']==r['number']

def test_reserved_inventory_numbers(client,stock):
    r=reserve(client,'racks');response=client.post('/api/inventory/racks',headers=headers(r),json={'rack_name':'预留货架-'+uuid4().hex})
    assert response.status_code==201,response.text
    assert response.json()['rack_code']==r['number']
    r=reserve(client,'batches');response=client.post('/api/inventory/batches',headers=headers(r),json={'item_id':stock['item']['item_id']})
    assert response.status_code==201,response.text
    assert response.json()['batch_code']==r['number']
    r=reserve(client,'documents');response=client.post('/api/inventory/documents',headers=headers(r),json={
        'kind':'期初入库','business_date':TODAY.isoformat(),'lines':[{'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'1'}]})
    assert response.status_code==201,response.text
    assert response.json()['document_number']==r['number']

def test_reserved_category_and_template_numbers(administrator):
    client=administrator
    for kind,key,table,code,body in [('categories','category_id','product_categories','category_code',{'name':'预留分类-'+uuid4().hex,'reason':'编号验收','model_required':False}),
        ('templates','template_id','product_attribute_templates','template_code',{'name':'预留模板-'+uuid4().hex,'reason':'编号验收'})]:
        r=reserve(client,kind);response=client.post('/api/products/'+kind,json=body,headers=headers(r))
        assert response.status_code==200,response.text
        assert read('SELECT '+code+' FROM '+table+' WHERE '+key+'=%s',(response.json()[key],))[0][code]==r['number']
