"""Document identity, exact conversion, CAS and legacy execution compatibility."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import psycopg
import pytest
from test_business_integrity import TODAY,read,order_form,create_quote,action
from test_user_management import create as create_user,session

def form(customer,**changes):
    return dict(customer_id=customer['customer_id'],owner_name='销售验收',order_date=TODAY.isoformat(),shipping_fee='100.00',
        payment_terms='预付30%',delivery_address='客户工厂',items=[dict(product='球阀',product_model='DN50',quantity=3,unit='台',line_unit_price='12.3456',discount_percent='5.12',tax_percent='13',due_date=(TODAY+timedelta(days=30)).isoformat()),
        dict(product='支架',quantity=2,unit='件',line_unit_price='20',tax_percent='6',due_date=(TODAY+timedelta(days=35)).isoformat())],**changes)
def current(client,identifier):
    response=client.get('/api/sales-orders',params={'selected':identifier})
    assert response.status_code==200,response.text
    return response.json()['selected']
def create(client,customer,**changes):
    response=client.post('/api/sales-orders',json=form(customer,**changes))
    assert response.status_code==201,response.text
    return current(client,response.json()['order_id'])
def body(document):
    from sales_orders import Document,Line
    data={key:document[key] for key in Document.model_fields if key in document and key!='items'}
    data['items']=[{key:row[key] for key in Line.model_fields if key in row} for row in document['items']]
    return data

def test_manual_document_one_header_two_execution_lines(client,customer):
    d=create(client,customer)
    assert d['status']=='待排产'
    assert d['items_count']==2 and d['quantity'] is None and d['unit'] is None
    assert len(d['items'])==2 and {r['sales_order_id'] for r in d['items']}=={d['order_id']}
    assert Decimal(d['grand_total'])==Decimal(d['amount'])+Decimal(d['tax_total'])+Decimal('100')
    assert d['customer']==customer['customer_name'] and d['created_by']!='历史资料'
    assert current(client,d['items'][1]['order_id'])['order_id']==d['order_id']
    listing=client.get('/api/sales-orders',params={'customer':customer['customer_id']}).json()
    assert listing['total']==1

def test_accepted_quote_converts_once_with_exact_totals_and_snapshots(client,customer):
    identifier=create_quote(client,customer,shipping_fee='100.00',payment_terms='预付',delivery_address='原交货地点',items=[
        dict(product='精度验算',quantity=987,unit_price='0.0001',discount_percent='50',tax_percent='13',dn='DN80',pressure='PN16',material='WCB',connection='法兰',actuator='气动',technical_requirements='出厂试压记录随货'),
        dict(product='第二项',quantity=2,unit_price='18.2345',discount_percent='6.78',tax_percent='6')])
    assert action(client,identifier,'publish').status_code==200
    assert action(client,identifier,'accept').status_code==200
    quote=client.get('/api/quotations',params={'selected':identifier}).json()['selected']
    response=action(client,identifier,'convert');assert response.status_code==200,response.text
    headers=read('SELECT * FROM sales_order_headers WHERE source_quotation_id=%s',(identifier,));assert len(headers)==1
    d=current(client,headers[0]['order_id'])
    assert len(d['items'])==2 and d['pricing_mode']=='standard'
    assert Decimal(d['amount'])==Decimal(quote['net_total']) and Decimal(d['tax_total'])==Decimal(quote['tax_total'])
    assert Decimal(d['grand_total'])==Decimal(quote['grand_total'])
    assert d['items'][0]['source_quotation_item_id']==quote['items'][0]['item_id']
    assert d['created_by']==client.get('/api/auth/me').json()['username']
    converted_quote=client.get('/api/quotations',params={'selected':identifier}).json()['selected']
    assert {row['generated_document_id'] for row in converted_quote['items']}=={d['order_id']}
    quoted_specs={'dn':'DN80','pressure':'PN16','material':'WCB','connection':'法兰','actuator':'气动','technical_requirements':'出厂试压记录随货'}
    assert d['items'][0]['source_technical_snapshot']==quoted_specs and d['items'][0]['product_id'] is None
    workspace=client.get('/api/orders/workspace',params={'order_id':d['order_id']}).json()
    assert workspace['items'][0]['source_technical_snapshot']==quoted_specs
    assert read('SELECT source_technical_snapshot FROM sales_order_lines WHERE line_id=%s',(d['items'][0]['order_id'],))[0]['source_technical_snapshot']==quoted_specs
    assert d['payment_terms']=='预付' and d['delivery_address']=='原交货地点'
    assert action(client,identifier,'convert').status_code==409
    changed=body(d);changed['shipping_fee']='200'
    assert client.put('/api/sales-orders',json=changed).status_code==409
    assert current(client,d['order_id'])['shipping_fee']==d['shipping_fee']
    address=body(d)
    address['delivery_address']='新交货地点'
    assert client.put('/api/sales-orders',json=address).status_code==200
    assert current(client,d['order_id'])['delivery_address']=='新交货地点'
    assert read('SELECT delivery_address FROM quotations WHERE quotation_id=%s',(identifier,))[0]['delivery_address']=='原交货地点'

def test_edit_cas_atomic_and_removed_line_identity(client,customer):
    d=create(client,customer);payload=body(d);first=d['items'][0]['order_id'];second=d['items'][1]['order_id']
    payload['items'][0]['quantity']=4
    assert client.put('/api/sales-orders',json=payload).status_code==200
    assert client.put('/api/sales-orders',json=payload).status_code==409
    after=current(client,d['order_id']);assert [r['order_id'] for r in after['items']]==[first,second]
    payload=body(after);payload['items'][1]['line_id']='不属于本单据'
    assert client.put('/api/sales-orders',json=payload).status_code==409
    assert current(client,d['order_id'])['version']==after['version']
    payload=body(after);payload['items']=payload['items'][1:]
    assert client.put('/api/sales-orders',json=payload).status_code==200
    after=current(client,d['order_id']);assert after['items'][0]['order_id']==second
    assert client.post('/api/orders/milestones',json={'order_id':d['order_id']}).status_code==200

def test_legacy_goods_and_free_text_or_conversion_remark(client,customer,service):
    legacy=service.insert_table_row('orders',order_form(customer,unit_price=None,remark='普通业务备注'))
    d=current(client,legacy['order_id']);assert d['pricing_mode']=='legacy' and d['amount'] is None and d['grand_total'] is None
    payload=body(d);payload['items'][0]['line_unit_price']='0';payload['shipping_fee']=None
    response=client.put('/api/sales-orders',json=payload);assert response.status_code==200,response.text
    d=current(client,d['order_id']);assert Decimal(d['amount'])==0 and d['grand_total'] is None
    from sales_orders import legacy_commercial
    assert legacy_commercial('普通业务备注') is None
    assert legacy_commercial('{"产品":"自由备注"}') is None
    assert legacy_commercial('{"报价单":"旧号","版本":1,"报价单运费":"100.00"}')['报价单运费']=='100.00'

def test_followups_snapshots_and_real_plan_aggregate(client,customer,service):
    d=create(client,customer);line=d['items'][1]
    owner=client.get('/api/auth/me').json()['user_id']
    response=client.post('/api/production-plans',json={'order_id':line['order_id'],'owner_id':owner,'quantity':1,'start_date':TODAY.isoformat(),'finish_date':(TODAY+timedelta(days=20)).isoformat()})
    assert response.status_code==201,response.text
    workspace=client.get('/api/orders/workspace',params={'order_id':line['order_id']}).json()
    assert workspace['related_counts']['plans']==1 and len(workspace['items'])==2
    assert workspace['plans'][0]['order_id']==line['order_id']
    assert sum(int(row['good_quantity']) for row in workspace['items'])==0
    latest=current(client,d['order_id']);payload=body(latest);payload['items']=payload['items'][:1]
    assert client.put('/api/sales-orders',json=payload).status_code==409
    assert len(current(client,d['order_id'])['items'])==2

def test_sql_grouping_guard_and_viewer_permission(client,customer,service,http):
    d=create(client,customer)
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('UPDATE orders SET sales_order_id=%s WHERE order_id=%s',('other',d['items'][1]['order_id']))
    viewer=create_user(service,role='viewer');session(http,service,viewer)
    assert http.get('/api/sales-orders',params={'selected':d['order_id']}).status_code==200
    assert http.put('/api/sales-orders',json=body(d)).status_code==403


def test_production_reports_still_reference_stable_document_line(client,customer):
    from test_product_bom import create as create_bom,enable
    from test_production_plans import create as create_plan,act as plan_action
    from test_production_execution import wo,run,report
    d=create(client,customer);line=d['items'][0]
    bom=create_bom(client,product_name=line['product'],product_model=line['product_model'])
    enable(client,bom)
    owner=client.get('/api/auth/me').json()['user_id']
    plan={'order_id':line['order_id'],'bom_id':bom,'owner_id':owner,'quantity':2,'start_date':TODAY.isoformat(),'finish_date':(TODAY+timedelta(days=10)).isoformat()}
    plan['plan_id']=create_plan(client,plan)
    response=plan_action(client,plan['plan_id'],'confirm');assert response.status_code==200,response.text
    work=wo(client,plan,quantity=2);run(client,work)
    response=report(client,work,good=1);assert response.status_code==201,response.text
    workspace=client.get('/api/orders/workspace',params={'order_id':d['order_id']}).json()
    first=workspace['items'][0]
    assert first['order_id']==line['order_id'] and first['good_quantity']==1 and first['planned_quantity']==2
    assert first['report_count']==1 and workspace['related_counts']=={'plans':1,'work_orders':1}
    assert current(client,d['order_id'])['status']=='待排产'


def test_mixed_status_ignores_cancelled_lines_for_active_document(client,customer):
    d=create(client,customer);payload=body(d);payload['items'][1]['status']='已取消'
    response=client.put('/api/sales-orders',json=payload);assert response.status_code==200,response.text
    d=current(client,d['order_id']);assert d['status']=='待排产'
    payload=body(d);payload['items'][0].update(status='已交付',actual_delivery_date=TODAY.isoformat())
    assert client.put('/api/sales-orders',json=payload).status_code==200
    assert current(client,d['order_id'])['status']=='已签收'


def test_concurrent_quote_conversion_commits_only_one_document(client,customer,service):
    from test_business_integrity import quote_version
    identifier=create_quote(client,customer)
    assert action(client,identifier,'publish').status_code==200
    assert action(client,identifier,'accept').status_code==200
    payload=service.QuoteAction(quotation_id=identifier,version=quote_version(identifier),action='convert')
    barrier=Barrier(2)
    def convert():
        barrier.wait()
        try:service.mutate_quote('PATCH',payload);return 'created'
        except ValueError:return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:convert(),range(2)))
    assert sorted(results)==['conflict','created']
    assert len(read('SELECT order_id FROM sales_order_headers WHERE source_quotation_id=%s',(identifier,)))==1
