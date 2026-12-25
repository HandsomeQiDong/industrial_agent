from test_business_integrity import action,create_quote,quote_version,read,TODAY
from datetime import timedelta
from uuid import uuid4

API='/api/sales-flow'

def test_manual_sent_requires_explicit_channel_and_records_real_event(client,customer):
    q=create_quote(client,customer)
    payload=dict(op='mark_sent',id=q,version=quote_version(q),channel='微信')
    assert client.post(API,json=payload).status_code==409
    assert action(client,q,'publish').status_code==200
    payload['version']=quote_version(q)
    assert client.post(API,json={**payload,'channel':' '}).status_code==409
    result=client.post(API,json=payload)
    assert result.status_code==200,result.text
    events=client.get(API,params=dict(op='quote',id=q)).json()['events']
    assert events[0]['action']=='已发送报价' and events[0]['detail']['channel']=='微信'


def test_quote_link_and_tracking(client,customer):
    q=create_quote(client,customer,items=[dict(product='球阀',quantity=2,unit_price=100,tax_percent=13)])
    assert action(client,q,'publish').status_code==200
    def send():
        res=client.post(API,json=dict(op='send',id=q,version=quote_version(q),recipient='销售验收'))
        assert res.status_code==200,res.text
        return res.json()
    first=send()
    share=send()
    for copied in (False,False,True):
        assert client.post(API,json=dict(op='delivery',id=q,share=share['share'],copied=copied)).status_code==200
    controls=client.get(API,params=dict(op='quote',id=q)).json()
    actions=[r['action'] for r in controls['events']]
    assert actions.count('生成确认链接')==2 and actions.count('链接已复制')==1 and actions.count('复制失败，请手动复制或重试')==1
    assert client.get(API,params=dict(op='pdf',id=share['share'])).content.startswith(b'%PDF-')
    assert client.post(API+'/receipt',json={'token':first['token']}).status_code==409
    cookie=client.cookies.get('delivery_session')
    csrf=client.headers.pop('X-CSRF-Token')
    client.cookies.clear()
    try:
        assert client.get(API,params={'op':'tracking'}).status_code==401
        for state in ['已拒绝','已接受','已接受']:
            response=client.post(API+'/receipt',json={'reply':state,'token':share['token'],'note':'核对金额'})
            assert response.status_code==200,response.text
            assert response.json()['quote']['total']=='226.00'
            assert response.json()['status']==state
    finally:
        client.cookies.set('delivery_session',cookie)
        client.headers['X-CSRF-Token']=csrf
    result=action(client,q,'convert')
    assert result.status_code==200,result.text
    oid=result.json()['order_id']
    assert action(client,q,'convert').json()['order_id']==oid
    quote=client.get('/api/quotations',params={'selected':q}).json()['selected']
    assert quote['converted_order_id']==oid
    assert client.get('/api/sales-orders',params={'selected':oid}).json()['selected']['source_quotation_id']==q
    assert client.post(API+'/receipt',json={'token':share['token'],'reply':'已拒绝'}).status_code==409
    result=client.get(API,params=dict(op='tracking',id=oid))
    assert result.status_code==200,result.text
    doc=result.json()['items'][0]
    assert doc['stage']=='待排产' and 'NO_BOM' in doc['lines'][0]['causes']
    assert doc['grand_total']=='226.00'
    assert client.post(API,json=dict(op='plan',id=oid)).status_code==409
    assert client.post(API,json=dict(op='commitment',id=oid,original=doc['due_date'],date=str(TODAY+timedelta(days=31)),reason='客户调整')).status_code==200
    assert client.get(API,params=dict(op='finance',id=oid)).json()['balance']['outstanding']=='226.00'
    assert client.post(API,json=dict(op='entry',id=oid)).status_code==403


def test_receipt_expiry_and_manual_correction(client,customer,monkeypatch):
    import sales_flow
    q=create_quote(client,customer)
    assert action(client,q,'publish').status_code==200
    share=client.post(API,json=dict(op='send',id=q,version=quote_version(q),recipient='测试')).json()
    invalid=client.post(API+'/receipt',json=dict(token='x'*43,reply='已接受'))
    assert invalid.status_code==409
    with monkeypatch.context() as context:
        context.setattr(sales_flow,'today',lambda:TODAY+timedelta(days=4000))
        expired=client.post(API+'/receipt',json=dict(token=share['token'],reply='已接受'))
        assert expired.status_code==409 and '过期' in expired.text
    assert action(client,q,'reject').status_code==200
    reply=client.post(API+'/receipt',json=dict(token=share['token'],reply='已接受'))
    assert reply.status_code==200 and reply.json()['status']=='已接受'
    events=client.get(API,params=dict(op='quote',id=q)).json()['events']
    assert [e['action'] for e in events[:2]]==['客户已接受','人工代录已拒绝']


def test_credit_enforced(client,customer):
    from test_business_integrity import service
    with service.get_connection() as c:
        c.execute('UPDATE customers SET credit_limit=100 WHERE customer_id=%s',(customer['customer_id'],))
    q=create_quote(client,customer,items=[dict(product='球阀',quantity=2,unit_price='120',discount_percent='15',tax_percent='13')])
    control=client.get(API,params=dict(op='quote',id=q)).json()
    assert control['blocked'] and control['credit_code']=='CREDIT_LIMIT'
    for state in ['publish','accept']: assert action(client,q,state).status_code==200
    result=action(client,q,'convert')
    assert result.status_code==409 and '信用额度' in result.text and result.json()['code']=='CREDIT_LIMIT'
    result=client.patch('/api/quotations',headers={'X-Sales-Lite':'1'},json={
        'quotation_id':q,'version':quote_version(q),'action':'convert'})
    assert result.status_code==410 and result.json()['code']=='WORKSPACE_REMOVED'
    assert not read('SELECT 1 FROM sales_order_headers WHERE source_quotation_id=%s',(q,))


def test_stock_hold_concurrent_and_release(client,customer,service,product,stock):
    from concurrent.futures import ThreadPoolExecutor
    from test_inventory import create
    pid=product['product_id']
    item=create(client,'items',dict(product_id=pid,item_name=product['product_name'],model=product['product_model'],
        category='成品',unit=product['unit'],batch_tracked=True,sourcing='自制'))
    target=dict(rack=stock['rack'],item=item,batch=create(client,'batches',dict(item_id=item['item_id'])))
    post(client,document(client,target,'期初入库','6'))
    def reserve(_):
        return service.insert_table_row('orders',order_form(customer,product_id=pid,product=product['product_name'],
            product_model=product['product_model'],unit=product['unit'],quantity=4))
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(reserve,range(2)))
    def holds():return read('SELECT * FROM auth.sales_holds WHERE product_id=%s ORDER BY quantity',(pid,))
    small,big=holds()
    assert [small['quantity'],big['quantity']]==[2,4]
    with service.get_connection() as c:
        c.execute("UPDATE orders SET status='已取消' WHERE order_id=%s",(big['line_id'],))
    assert len(holds())==1 and holds()[0]['quantity']==2
    post(client,document(client,target,'销售出库','2',order_id=small['line_id']))
    assert [r['quantity'] for r in holds()]==[2]  # 2 still to ship, released stock now available
    post(client,document(client,target,'销售出库','2',order_id=small['line_id']))
    assert not holds()


def test_customer_and_settings(client,customer):
    assert client.get(API,params=dict(op='settings')).json()['validity_days']>0
    assert client.post(API,json=dict(op='config')).status_code==403
    assert client.post(API,json=dict(op='follow',id=customer['customer_id'],note='询价',owner='业务',status='跟进中')).status_code==200
    assert client.get(API,params=dict(op='customer',id=customer['customer_id'])).json()['follows'][0]['note']=='询价'
    assert client.post('/api/customers',json=dict(customer_name=customer['customer_name'])).status_code==409

from test_user_management import admin
from test_inventory import production, stock, document, post
from test_products import product, linked_item
from test_business_integrity import order_form, quote_form


def test_shipping_and_history(client,production,stock):
    target={**production,'rack':stock['rack']}
    oid=target['order']['order_id']
    def progress():
        result=client.get(API,params=dict(op='tracking',id=oid))
        assert result.status_code==200,result.text
        return result.json()['items'][0]
    from test_production_execution import action as work_action
    assert progress()['stage']=='生产中'
    assert work_action(client,target['work'],'finish').status_code==200
    assert progress()['stage']=='待发运'
    assert '已完工未入库' in progress()['risks']
    params=dict(kind='生产入库',work_order_id=target['work'])
    def suggest():return client.get('/api/inventory/requirements',params=params).json()
    info=suggest()
    assert info['item']['item_id']==target['item']['item_id'] and int(info['remaining'])==6
    receipt=document(client,target,'生产入库','6',work_order_id=target['work'])
    assert suggest()['draft']['document_id']==receipt['document_id']
    from test_business_integrity import service
    from test_inventory import act
    with service.get_connection() as c:c.execute('UPDATE auth.sales_config SET require_trace=true')
    try:
        refusal=act(client,receipt)
        assert refusal.status_code==409 and '投入' in refusal.text
    finally:
        with service.get_connection() as c:c.execute('UPDATE auth.sales_config SET require_trace=false')
    post(client,receipt)
    params=dict(kind='销售出库',order_id=oid)
    assert float(suggest()['remaining'])==6
    outbound=document(client,target,'销售出库','6',order_id=oid)
    post(client,outbound)
    assert progress()['stage']=='已发运'
    body={'shipment_id':str(uuid4()),'document_id':outbound['document_id'],'shipped_date':TODAY.isoformat()}
    response=client.post('/api/fulfillment/shipments',json=body)
    assert response.status_code==201,response.text
    update={**body,'version':response.json()['version'],'status':'已签收','signed_date':TODAY.isoformat(),'signed_quantity':'6','receiver':'收货员'}
    result=client.put('/api/fulfillment/shipments',json=update)
    assert result.status_code==200,result.text
    repeated=client.put('/api/fulfillment/shipments',json=update)
    assert repeated.status_code==200 and repeated.json()['version']==result.json()['version']
    doc=progress()
    assert doc['lines'][0]['plans'][0]['status']=='可关闭'
    assert doc['lines'][0]['shipments'][0]['batches']
    assert doc['stage']==doc['status']=='已签收'
    assert doc['actual_delivery_date']==str(TODAY) and doc['updated_at']
    header=client.get('/api/sales-orders',params={'selected':oid}).json()['selected']
    assert header['status']==header['items'][0]['status']==doc['stage']
    assert header['actual_delivery_date']==str(TODAY)
    assert header['updated_at']==doc['updated_at']
    export=client.get('/api/sales-orders',params=dict(export=1,keyword=oid))
    assert export.status_code==200 and '已签收' in export.text and str(TODAY) in export.text
    assert client.get('/api/orders',params={'selected':oid}).json()['selected']['status']=='已签收'
    assert [h['detail']['after'] for h in reversed(doc['lines'][0]['history']) if h['action']=='履约阶段']==list(range(6))


def test_capacity_to_draft(admin,customer,service,monkeypatch):
    from test_product_bom import create, enable
    from test_production_plans import act
    import sales_capacity
    client,user=admin
    order=service.insert_table_row('orders',order_form(customer,product='试制'+uuid4().hex[:8]))
    oid=order['order_id']
    bom=create(client,product_name=order['product'])
    enable(client,bom)
    async def fake_solver(payload):
        assert payload['demands'][0]['quantity']==3
        return {'status':'optimal','has_solution':True,'plan':[dict(production=3,period=2)]}
    monkeypatch.setattr(sales_capacity,'solve',fake_solver)
    result=client.post(API,json=dict(op='suggest',id=oid,hours=2,capacity=8,setup=1))
    assert result.status_code==200,result.text
    assert not read('SELECT FROM production_plans WHERE order_id=%s',(oid,))
    result=client.post(API,json=dict(op='adopt',id=oid,proposal=result.json()['id']))
    assert result.status_code==200,result.text
    assert client.post(API,json=dict(op='plan',id=oid)).status_code==409
    def doc():return client.get(API,params=dict(op='tracking',id=oid)).json()['items'][0]
    assert doc()['stage']=='待排产' and not doc()['eta']
    assert '计划待确认' in doc()['risks']
    assert act(client,result.json()['plan_id'],'confirm').status_code==200
    assert doc()['stage']=='已排产'
    assert doc()['eta']==str(TODAY+timedelta(days=1))


def test_prices_approval_finance(admin,customer,product):
    import base64
    client,_=admin
    pid=product['product_id']
    cid=customer['customer_id']
    def price(**kwargs):
        r=client.post(API,json=dict(op='price',id=pid,currency='CNY',**kwargs))
        assert r.status_code==200,r.text
    price(price='110',floor='100',tax='13')
    price(customer_id=cid,price='105')
    info=client.get(API,params=dict(op='product',customer_id=cid,product_id=pid))
    assert info.status_code==200,info.text
    assert info.json()['source']=='协议价' and info.json()['tax']=='13.00'
    items=[linked_item(product,unit_price='90')]
    assert client.post('/api/quotations',json=quote_form(customer,items=items)).status_code==409
    q=create_quote(client,customer,items=items,price_reason='批量优惠')
    assert action(client,q,'publish').status_code==200
    key=dict(id=q,version=quote_version(q))
    assert client.post(API,json=dict(op='send',**key,recipient='客户')).status_code==409
    assert client.post(API,json=dict(op='approve',reason='授权优惠',**key)).status_code==200
    assert client.post(API,json=dict(op='send',**key,recipient='客户')).status_code==200
    assert action(client,q,'accept').status_code==200
    oid=action(client,q,'convert').json()['order_id']
    for kind in ['合同','收款计划','回款','发票']:
        result=client.post(API,json=dict(op='entry',id=oid,kind=kind,number=str(uuid4()),amount='50',
            seller='测试企业',terms='按月结算',date=str(TODAY-timedelta(days=1)),attachment=base64.b64encode(b'%PDF-1.4').decode()))
        assert result.status_code==200,result.text
        data=client.get(API,params=dict(op='finance',id=oid)).json()
        if kind=='合同':
            assert client.get(API,params=dict(op='contract',id=data['entries'][0]['id'])).content==b'%PDF-1.4'
        if kind=='收款计划':assert data['balance']['overdue']=='50.00'
        risks=client.get(API,params=dict(op='tracking',id=oid)).json()['items'][0]['risks']
        assert ('回款逾期' in risks)==(kind=='收款计划')
    assert data['balance']['overdue'] in ('0','0.00')
    assert data['balance']['outstanding']=='153.40'


def test_initialized_terms_and_discount_control(admin,customer,product):
    from test_sales_order_documents import form
    client,_=admin
    config=client.get(API,params=dict(op='settings')).json()
    assert 'members' in config and 'setup' in config
    try:
        policy=dict(config,op='config',lead_days=7,discount_limit=10,tax=13,industries=['铸造'],sources=['官网'])
        assert client.post(API,json=policy).status_code==200
        assert client.post(API,json=dict(op='price',id=product['product_id'],currency='CNY',price='120',floor='80')).status_code==200
        item=linked_item(product,unit_price='120',discount_percent='15')
        q=create_quote(client,customer,items=[item],payment_terms='月结30天',delivery_address='成品仓')
        assert action(client,q,'publish').status_code==200
        key=dict(id=q,version=quote_version(q))
        assert client.get(API,params=dict(op='quote',id=q)).json()['pending']
        assert action(client,q,'accept').status_code==409
        assert client.post(API,json=dict(op='send',recipient='测试',**key)).status_code==409
        manual=form(customer)
        manual['items']=[dict(item,due_date=str(TODAY+timedelta(days=7)))]
        line=manual['items'][0]
        line['line_unit_price']=line.pop('unit_price')
        assert client.post('/api/sales-orders',json=manual).status_code==409
        line.update(discount_percent=0,tax_percent=None)
        assert client.post('/api/sales-orders',json=manual).status_code==409
        line.update(tax_percent=13,line_unit_price=None)
        assert client.post('/api/sales-orders',json=manual).status_code==409
        assert client.post('/api/orders',json=order_form(customer)).status_code==409
        assert client.post(API,json=dict(op='approve',reason='授权优惠',**key)).status_code==200
        assert client.post(API,json=dict(op='send',recipient='测试',**key)).status_code==200
        assert action(client,q,'accept').status_code==200
        oid=action(client,q,'convert').json()['order_id']
        order=client.get('/api/sales-orders',params={'selected':oid}).json()['selected']
        assert order['grand_total']=='230.52' and order['payment_terms']=='月结30天' and order['delivery_address']=='成品仓'
    finally:
        assert client.post(API,json=dict(config,op='config')).status_code==200


def test_customer_separates_sales_and_print_documents(client,customer):
    from test_quote_documents import data,ok
    cid=customer['customer_id']
    q=create_quote(client,customer)
    no=ok(client.post('/api/quotes/reserve'))['quote_no']
    doc=ok(client.post('/api/quotes',json=dict(data(),customer_id=cid,quote_no=no)))
    assert [r['id'] for r in ok(client.get('/api/quotes',params=dict(customer_id=cid)))['items']]==[doc['id']]
    assert ok(client.get('/api/quotes',params=dict(customer_id=str(uuid4()))))['total']==0
    assert [r['quotation_id'] for r in ok(client.get('/api/quotations',params=dict(customer=cid)))['items']]==[q]
    assert ok(client.get('/api/customers',params=dict(selected=cid)))['selected']['quotation_count']==1


def test_customer_csv(client):
    body=dict(op='import',csv='客户名称,税号,联系人,联系电话,行业,客户来源,销售负责人\n'+''.join('销售试验'+uuid4().hex+',,,,,,\n' for _ in range(100)))
    preview=client.post(API,json=body)
    assert preview.status_code==200 and preview.json()['saved']==0
    saved=client.post(API,json={**body,'confirm':True})
    assert saved.status_code==200 and saved.json()['saved']==100,saved.text[:300]
    assert client.post(API,json={**body,'confirm':True}).json()['saved']==0


def test_parameter_merge(service):
    import psycopg
    import pytest
    from psycopg.types.json import Jsonb
    fields=[dict(key='unit_weight',type='number',label='单件重量'),dict(key='material',type='text',label='材质')]
    merged=read('SELECT sales_normalize_parameters(%s) AS fields',(Jsonb(fields*2),))[0]['fields']
    assert len(merged)==2 and merged[1]['label']=='材料牌号'
    with pytest.raises(psycopg.errors.CheckViolation):
        read('SELECT sales_normalize_parameters(%s)',(Jsonb(fields+[dict(fields[0],label='总重')]),))

def test_team_access(admin,service):
    from test_user_management import session, create
    client,root=admin
    team='销售组'+uuid4().hex[:6]
    staff={job:create(service) for job in ('sales','manager','planner','finance')}
    for job,person in staff.items():
        result=client.post(API,json=dict(op='assign',id=str(person['user_id']),job=job,team=team))
        assert result.status_code==200,result.text
    own=service.insert_table_row('customers',{'customer_name':team,'owner_name':staff['sales']['username']})
    other=service.insert_table_row('customers',{'customer_name':'外部'+team})
    q=create_quote(client,other)
    order=service.insert_table_row('orders',order_form(other))
    for job in ('sales','manager'):
        session(client,service,staff[job])
        assert client.get('/api/auth/me').json()['sales_job']==job
        res=client.get('/api/customers',params={'selected':other['customer_id']}).json()
        assert res['total']==1 and res['items'][0]['customer_id']==own['customer_id'] and res['selected'] is None
        assert other['customer_name'] not in client.get('/api/customers/export').text
        assert client.get('/api/quotations',params={'selected':q}).json()['selected'] is None
        assert client.get('/api/sales-orders',params={'selected':order['order_id']}).json()['selected'] is None
        assert client.get(API,params={'op':'tracking'}).json()['total']==0
        assert client.post('/api/quotations',json=quote_form(other)).status_code==409
        assert client.get(API,params={'op':'quote','id':q}).status_code==409
        assert client.post(API,json={'op':'credit','id':own['customer_id'],'limit':23}).status_code==403
    session(client,service,staff['planner'])
    assert client.post('/api/sales-orders',json={}).status_code==403
    assert client.get(API,params={'op':'tracking'}).json()['total']>0
    session(client,service,staff['finance'])
    assert client.post(API,json=dict(op='credit',id=own['customer_id'],limit='1000.20',reason='季度复核')).status_code==200
    assert client.post('/api/quotations',json=quote_form(own)).status_code==403
    session(client,service,root)
    assert client.get(API,params=dict(op='customer',id=own['customer_id'])).json()['credit']['remaining']=='1000.20'


