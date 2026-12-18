"""Actual PostgreSQL stock postings; no production credentials or mocked balances."""
import base64
import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4
import psycopg
import pytest
from test_business_integrity import read,order_form,TODAY
from test_products import form as product_form,linked_bom
from test_product_bom import enable
from test_production_plans import create as plan_create,act as plan_action
from test_production_execution import wo,run,report
from test_user_management import create as create_user,session

def create(client,resource,body):
    if resource=='items' and not body.get('product_id'):
        category=next(c for c in client.get('/api/products/options').json()['category_records'] if c.get('system_key')=='raw.steel.1')
        response=client.post('/api/products',json={'product_name':body['item_name'],'product_model':body.get('model',''),'category_id':category['category_id'],'unit':body['unit'],'can_sell':False,'can_purchase':True,'can_manufacture':body.get('sourcing') in ('自制','外购/自制'),'stock_category':body['category']})
        assert response.status_code==201,response.text
        body=body|{'product_id':response.json()['product_id']}
    response=client.post('/api/inventory/'+resource,json=body)
    assert response.status_code==201,response.text
    return response.json()
def document(client,stock,kind='期初入库',quantity='10',**changes):
    line={'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':quantity}
    return create(client,'documents',{'kind':kind,'business_date':TODAY.isoformat(),'lines':[line],**changes})
def act(client,doc,action='post',reason=''):
    row=read('SELECT version FROM inventory_documents WHERE document_id=%s',(doc['document_id'],))[0]
    return client.patch('/api/inventory/documents',json={'document_id':doc['document_id'],'version':str(row['version']),'action':action,'reason':reason})
def post(client,doc):
    response=act(client,doc);assert response.status_code==200,response.text;return response.json()
def balance(stock,rack=None):
    rows=read('SELECT quantity FROM inventory_balances WHERE item_id=%s AND rack_id=%s AND batch_id=%s',(stock['item']['item_id'],rack or stock['rack']['rack_id'],stock['batch']['batch_id']))
    return rows[0]['quantity'] if rows else Decimal(0)
def ledger(doc):return read('SELECT * FROM inventory_ledger WHERE document_id=%s AND reverses_id IS NULL ORDER BY created_at',(doc['document_id'],))

@pytest.fixture
def stock(client):
    rack=create(client,'racks',{'rack_name':'货架-'+uuid4().hex[:10]})
    item=create(client,'items',{'item_name':'阀体-'+uuid4().hex[:10],'model':'DN50 WCB','category':'原材料','unit':'件','batch_tracked':True})
    batch=create(client,'batches',{'item_id':item['item_id'],'supplier_name':'铸件供应商','supplier_batch':'LOT-A','furnace_number':'HEAT-1'})
    return {'rack':rack,'item':item,'batch':batch}

@pytest.fixture
def production(client,customer,service,stock):
    product=service.insert_table_row('products',product_form())
    order=service.insert_table_row('orders',order_form(customer,product_id=product['product_id'],product=product['product_name'],product_model=product['product_model'],unit=product['unit'],quantity=6))
    components=[{'line_id':str(uuid4()),'item_id':stock['item']['item_id'],'material_code':stock['item']['item_code'],'material_name':stock['item']['item_name'],'model':stock['item']['model'],'unit':stock['item']['unit'],'kind':'原材料','quantity':'2'},
                {'line_id':str(uuid4()),'material_code':'LEGACY-'+uuid4().hex[:8],'material_name':'未关联辅料','unit':'件','kind':'外购件','quantity':'1'}]
    bom=linked_bom(client,product,components=components);enable(client,bom)
    p={'order_id':order['order_id'],'bom_id':bom,'owner_id':client.get('/api/auth/me').json()['user_id'],'quantity':6,'start_date':TODAY.isoformat(),'finish_date':TODAY.isoformat()}
    p['plan_id']=plan_create(client,p);r=plan_action(client,p['plan_id'],'confirm');assert r.status_code==200,r.text
    work=wo(client,p);run(client,work)
    result=report(client,work,6);assert result.status_code==201,result.text
    item=create(client,'items',{'product_id':product['product_id'],'item_name':product['product_name'],'model':product['product_model'],'category':'成品','unit':product['unit'],'batch_tracked':True,'sourcing':'自制'})
    batch=create(client,'batches',{'item_id':item['item_id']})
    return {'work':work,'order':order,'item':item,'batch':batch,'product':product,'report_id':result.json()['report_id']}

def test_inventory_master_numbers_cas_and_product_identity(client,stock,service):
    for resource,code in [('items','item_code'),('racks','rack_code'),('batches','batch_code')]:
        record=stock[{'items':'item','racks':'rack','batches':'batch'}[resource]]
        assert re.fullmatch(r'\d{8}-\d{6,}',record[code])
        assert client.get('/api/inventory/'+resource,params={'selected':record[{'items':'item_id','racks':'rack_id','batches':'batch_id'}[resource]]}).status_code==200
    body={'rack_id':stock['rack']['rack_id'],'version':'1','rack_name':'改名-'+uuid4().hex,'is_active':True}
    assert client.put('/api/inventory/racks',json=body).status_code==200
    assert client.put('/api/inventory/racks',json=body).status_code==409
    with pytest.raises(ValueError):service.insert_table_row('inventory_items',{'item_code':'CUSTOM','item_name':'非法手填','category':'原材料','unit':'件'})
    # The unified master now creates its product identity atomically for legacy callers.
    result=client.post('/api/inventory/items',json={'category':'成品','item_name':'自动建立主档','unit':'台'})
    assert result.status_code==201 and result.json()['product_id']

def test_draft_no_effect_post_once_reversal_and_readonly_ledger(client,stock,service):
    doc=document(client,stock);assert balance(stock)==0
    posted=post(client,doc);assert balance(stock)==10 and len(ledger(doc))==1
    assert client.patch('/api/inventory/documents',json={'document_id':doc['document_id'],'version':doc['version'],'action':'post'}).status_code==409
    with pytest.raises(ValueError):service.update_table_row('inventory_documents',{'document_id':doc['document_id']},{'lines':[doc['lines'][0]|{'quantity':'100'}]})
    with service.get_connection() as conn:
        for table in ('inventory_ledger','inventory_balances','inventory_trace_links','inventory_changes'):
            assert not conn.execute("SELECT has_table_privilege(current_user,%s,'UPDATE') AS ok",('public.'+table,)).fetchone()['ok']
    assert act(client,doc,'reverse').status_code==409
    assert act(client,doc,'reverse','录入有误').status_code==200
    assert balance(stock)==0
    assert len(read('SELECT * FROM inventory_ledger WHERE document_id=%s',(doc['document_id'],)))==2
    assert act(client,doc,'reverse','重复冲销').status_code==409

@pytest.mark.parametrize('change',[{'batch_id':None},{'batch_id':str(uuid4())},{'quantity':'1.5'},{'rack_id':str(uuid4())}])
def test_http_mcp_sql_reject_invalid_lines(client,stock,service,change):
    line={'line_id':str(uuid4()),'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'1'}|change
    body={'kind':'期初入库','business_date':TODAY.isoformat(),'lines':[line]}
    assert client.post('/api/inventory/documents',json=body).status_code in (409,422)
    with pytest.raises(ValueError):service.insert_table_row('inventory_documents',body)

def test_no_negative_and_all_lines_atomic(client,stock):
    post(client,document(client,stock))
    doc=document(client,stock,'其他出库',lines=[{'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'6'} for _ in range(2)])
    assert act(client,doc).status_code==409
    assert balance(stock)==10 and ledger(doc)==[]
    assert read('SELECT status FROM inventory_documents WHERE document_id=%s',(doc['document_id'],))[0]['status']=='草稿'

def test_same_batch_multi_rack_atomic_move_and_reversal(client,stock):
    post(client,document(client,stock))
    other=create(client,'racks',{'rack_name':'目标-'+uuid4().hex})
    line={'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'3','to_rack_id':other['rack_id']}
    doc=document(client,stock,'货架移位',lines=[line]);post(client,doc)
    assert balance(stock)==7 and balance(stock,other['rack_id'])==3 and len(ledger(doc))==2
    assert act(client,doc,'reverse','货架登记错误').status_code==200
    assert balance(stock)==10 and balance(stock,other['rack_id'])==0
    bad=document(client,stock,'货架移位',lines=[line|{'to_rack_id':stock['rack']['rack_id']}]);assert act(client,bad).status_code==409

def test_stocktake_detects_aba_balance_changes_and_posts_difference(client,stock):
    post(client,document(client,stock))
    current=read('SELECT * FROM inventory_balances WHERE item_id=%s',(stock['item']['item_id'],))[0]
    line={'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'8','expected_quantity':'10','expected_version':str(current['version'])}
    count=document(client,stock,'盘点调整',lines=[line])
    issued=document(client,stock,'其他出库','1');post(client,issued);assert act(client,issued,'reverse','退回').status_code==200
    assert balance(stock)==10 and act(client,count).status_code==409
    current=read('SELECT * FROM inventory_balances WHERE item_id=%s',(stock['item']['item_id'],))[0]
    count=document(client,stock,'盘点调整',lines=[line|{'expected_version':str(current['version'])}]);post(client,count)
    assert balance(stock)==8 and ledger(count)[0]['quantity']==-2

@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_issue_cannot_overdraw(client,stock,service,isolation):
    post(client,document(client,stock))
    docs=[document(client,stock,'其他出库','6') for _ in range(2)];barrier=Barrier(2)
    def attempt(doc):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation);conn.execute('SELECT quantity FROM inventory_balances LIMIT 1');barrier.wait(timeout=10)
                conn.execute("UPDATE inventory_documents SET status='已过账' WHERE document_id=%s",(doc['document_id'],))
            return True
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return False
    with ThreadPoolExecutor(max_workers=2) as pool:assert sum(pool.map(attempt,docs))==1
    assert balance(stock)==4

def test_inventory_batches_and_used_item_rules(client,stock,service):
    post(client,document(client,stock))
    with pytest.raises(ValueError):service.update_table_row('inventory_items',{'item_id':stock['item']['item_id']},{'batch_tracked':False})
    with pytest.raises(ValueError):service.update_table_row('inventory_batches',{'batch_id':stock['batch']['batch_id']},{'furnace_number':'改炉号'})
    assert service.update_table_row('inventory_batches',{'batch_id':stock['batch']['batch_id']},{'remark':'补充说明'})
    assert client.get('/api/inventory/items',params={'selected':stock['item']['item_id']}).json()['selected']['used']

def test_production_inputs_return_limits_trace_and_sales(client,stock,production,service):
    post(client,document(client,stock,'采购入库','20'))
    issue=document(client,stock,'生产领料','8',work_order_id=production['work']);post(client,issue);source=ledger(issue)[0]
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    receipt_line={'item_id':finished['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':finished['batch']['batch_id'],'quantity':'3','inputs':[{'issue_ledger_id':str(source['ledger_id']),'quantity':'5'}]}
    receipt=document(client,finished,'生产入库',work_order_id=production['work'],lines=[receipt_line]);post(client,receipt)
    assert balance(stock)==12 and balance(finished)==3
    over=document(client,finished,'生产入库',work_order_id=production['work'],lines=[receipt_line|{'quantity':'4','inputs':[]}]);assert act(client,over).status_code==409
    bad_return=document(client,stock,'生产退料',work_order_id=production['work'],lines=[issue['lines'][0]|{'line_id':str(uuid4()),'quantity':'4','source_ledger_id':str(source['ledger_id'])}]);assert act(client,bad_return).status_code==409
    returned=document(client,stock,'生产退料',work_order_id=production['work'],lines=[issue['lines'][0]|{'line_id':str(uuid4()),'quantity':'3','source_ledger_id':str(source['ledger_id'])}]);post(client,returned)
    assert balance(stock)==15
    excess=document(client,finished,'生产入库',work_order_id=production['work'],lines=[receipt_line|{'quantity':'1','inputs':[{'issue_ledger_id':str(source['ledger_id']),'quantity':'1'}]}]);assert act(client,excess).status_code==409
    sales=document(client,finished,'销售出库','2',order_id=production['order']['order_id']);post(client,sales)
    trace=client.get('/api/inventory/workspace',params={'batch_id':stock['batch']['batch_id']});assert trace.status_code==200,trace.text
    data=trace.json();assert len(data['downstream'])==1 and any(x['order_id']==production['order']['order_id'] and x['customer'] for x in data['ledger'])
    assert read('SELECT status FROM orders WHERE order_id=%s',(production['order']['order_id'],))[0]['status']=='待生产'
    assert act(client,issue,'reverse','不能先冲销领料').status_code==409
    assert act(client,receipt,'reverse','已售出库存不足').status_code==409
    assert act(client,sales,'reverse','客户未提货').status_code==200
    assert act(client,receipt,'reverse','更正生产批次').status_code==200
    assert client.get('/api/inventory/workspace',params={'batch_id':stock['batch']['batch_id']}).json()['downstream']==[]

def test_cross_work_order_allocation_rejected(client,stock,production):
    post(client,document(client,stock))
    other=document(client,stock,'其他出库','1');post(client,other)
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    receipt=document(client,finished,'生产入库',work_order_id=production['work'],lines=[{'item_id':finished['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':finished['batch']['batch_id'],'quantity':'1','inputs':[{'issue_ledger_id':str(ledger(other)[0]['ledger_id']),'quantity':'1'}]}])
    assert act(client,receipt).status_code==409
    assert balance(finished)==0

def test_unallocated_receipts_are_explicit(client,stock,production):
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    post(client,document(client,finished,'生产入库','1',work_order_id=production['work']))
    r=client.get('/api/inventory/workspace',params={'batch_id':finished['batch']['batch_id']});assert r.status_code==200,r.text
    assert r.json()['unallocated_receipts']==1 and r.json()['upstream']==[]
    # Product specs are frozen by inventory references as by quotes/orders/BOM.
    with pytest.raises(ValueError):
        from test_business_integrity import service
        service.update_table_row('products',{'product_id':production['product']['product_id']},{'unit':'件','change_reason':'不能改单位'})

def test_sales_quantity_limit_and_snapshot(client,stock,production):
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    post(client,document(client,finished,'期初入库','10'))
    post(client,document(client,finished,'销售出库','4',order_id=production['order']['order_id']))
    excess=document(client,finished,'销售出库','3',order_id=production['order']['order_id']);assert act(client,excess).status_code==409
    assert balance(finished)==6

def test_attachments_validation_auth_and_download(client,stock,http,service):
    body={'batch_id':stock['batch']['batch_id'],'file_name':'质保书.pdf','content':base64.b64encode(b'%PDF-1.4\nQA only').decode()}
    r=client.post('/api/inventory/attachments',json=body);assert r.status_code==201,r.text
    r=client.get('/api/inventory/attachments',params=r.json());assert r.content==b'%PDF-1.4\nQA only' and 'attachment;' in r.headers['content-disposition']
    assert client.post('/api/inventory/attachments',json=body|{'content':base64.b64encode(b'<script>alert(1)</script>').decode()}).status_code==409
    viewer=create_user(service,'viewer');session(http,service,viewer)
    assert http.get('/api/inventory/balances').status_code==200
    assert http.get('/api/inventory/export').status_code==200
    assert http.post('/api/inventory/attachments',json=body).status_code==403
    assert http.post('/api/inventory/racks',json={'rack_name':'禁止'}).status_code==403
    http.cookies.clear();assert http.get('/api/inventory/balances').status_code==401

def test_export_all_filtered_rows_csv_safety_and_empty_header(client):
    prefix='导出-'+uuid4().hex
    for n in range(53):create(client,'racks',{'rack_name':prefix+str(n)})
    create(client,'racks',{'rack_name':'=1+2 '+prefix})
    r=client.get('/api/inventory/export',params={'resource':'racks','keyword':prefix,'page':99});assert r.status_code==200,r.text
    rows=list(csv.reader(io.StringIO(r.content.decode('utf-8-sig'))));assert len(rows)==55 and any(row[1].startswith("'=1+2") for row in rows[1:])
    empty=client.get('/api/inventory/export',params={'resource':'racks','keyword':uuid4().hex});assert len(list(csv.reader(io.StringIO(empty.content.decode('utf-8-sig')))))==1

def test_bom_explicit_item_link_validation_and_no_guessing(client,stock,service):
    from test_product_bom import form as bom_form
    line=bom_form()['components'][0]|{'item_id':stock['item']['item_id'],'material_code':stock['item']['item_code'],'material_name':stock['item']['item_name'],'model':stock['item']['model'],'unit':stock['item']['unit']}
    result=client.post('/api/boms',json=bom_form(components=[line]));assert result.status_code==201,result.text
    assert client.post('/api/boms',json=bom_form(components=[line|{'material_code':'猜测编号'}])).status_code==409
    with pytest.raises(ValueError):service.update_table_row('inventory_items',{'item_id':stock['item']['item_id']},{'model':'DN80'})

def test_retry_same_document_id_is_idempotent_and_cannot_overwrite(client,stock):
    identifier=str(uuid4())
    body={'document_id':identifier,'kind':'期初入库','business_date':TODAY.isoformat(),'lines':[{'line_id':str(uuid4()),'item_id':stock['item']['item_id'],'rack_id':stock['rack']['rack_id'],'batch_id':stock['batch']['batch_id'],'quantity':'2'}]}
    a=create(client,'documents',body);b=create(client,'documents',body)
    assert a['document_id']==b['document_id'] and a['version']==b['version']
    post(client,a);again=create(client,'documents',body);assert again['status']=='已过账' and balance(stock)==2
    assert client.post('/api/inventory/documents',json=body|{'remark':'不能覆盖'}).status_code==409

def test_bom_requirements_only_direct_children_and_deduct_net_issues(client,stock,production,service):
    result=client.get('/api/inventory/requirements',params={'work_order_id':production['work']});assert result.status_code==200,result.text
    assert result.json()['unlinked']==['未关联辅料'] and Decimal(result.json()['items'][0]['suggested'])==12
    post(client,document(client,stock,'采购入库','20'))
    issued=document(client,stock,'生产领料','5',work_order_id=production['work']);post(client,issued)
    result=client.get('/api/inventory/requirements',params={'work_order_id':production['work']});assert Decimal(result.json()['items'][0]['suggested'])==7

def test_report_reversal_blocked_after_finished_receipt(client,stock,production):
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    receipt=document(client,finished,'生产入库','3',work_order_id=production['work']);post(client,receipt)
    response=report(client,production['work'],reverses_id=production['report_id'],reason='更正报工')
    assert response.status_code==409 and '入库' in response.json()['error']
    assert act(client,receipt,'reverse','先更正入库').status_code==200
    assert report(client,production['work'],reverses_id=production['report_id'],reason='已冲销入库').status_code==201

@pytest.mark.parametrize('isolation',['READ COMMITTED','REPEATABLE READ'])
def test_concurrent_receipt_and_report_reversal_preserve_output_limit(client,stock,production,service,isolation):
    finished={'item':production['item'],'batch':production['batch'],'rack':stock['rack']}
    receipt=document(client,finished,'生产入库','3',work_order_id=production['work']);barrier=Barrier(2)
    def attempt(receive):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation);conn.execute('SELECT revision FROM inventory_control');barrier.wait(timeout=10)
                if receive:conn.execute("UPDATE inventory_documents SET status='已过账' WHERE document_id=%s",(receipt['document_id'],))
                else:conn.execute('INSERT INTO production_reports(work_order_id,reverses_id,reason) VALUES(%s,%s,%s)',(production['work'],production['report_id'],'并发更正'))
            return True
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return False
    with ThreadPoolExecutor(max_workers=2) as pool:assert sum(pool.map(attempt,[True,False]))==1
    good=read('SELECT good_quantity FROM work_order_totals WHERE work_order_id=%s',(production['work'],))[0]['good_quantity']
    assert balance(finished)<=good

def test_receipt_with_consumption_cannot_be_erased_using_other_receipts(client,stock):
    a=document(client,stock,'采购入库','10');post(client,a)
    post(client,document(client,stock,'采购入库','20'))
    issue=document(client,stock,'其他出库','1');post(client,issue)
    assert balance(stock)==29 and act(client,a,'reverse','不能抹掉已使用来源').status_code==409
    assert act(client,issue,'reverse','先更正下游').status_code==200
    assert act(client,a,'reverse','再更正来源').status_code==200 and balance(stock)==20

def test_order_cannot_shrink_or_change_product_after_sales_issue(client,stock,customer,service):
    product=service.insert_table_row('products',product_form())
    order=service.insert_table_row('orders',order_form(customer,product_id=product['product_id'],product=product['product_name'],product_model=product['product_model'],unit=product['unit'],quantity=6))
    item=create(client,'items',{'item_name':product['product_name'],'category':'成品','unit':product['unit'],'product_id':product['product_id']})
    batch=create(client,'batches',{'item_id':item['item_id']});finished={'item':item,'batch':batch,'rack':stock['rack']}
    post(client,document(client,finished,'期初入库','10'));sales=document(client,finished,'销售出库','4',order_id=order['order_id']);post(client,sales)
    with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':order['order_id']},{'quantity':3})
    with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':order['order_id']},{'status':'已取消'})
    assert act(client,sales,'reverse','撤销未发货出库').status_code==200
    assert service.update_table_row('orders',{'order_id':order['order_id']},{'quantity':3})
    other=service.insert_table_row('customers',{'customer_name':'另一客户-'+uuid4().hex})
    with pytest.raises(ValueError):service.update_table_row('orders',{'order_id':order['order_id']},{'customer_id':other['customer_id']})
