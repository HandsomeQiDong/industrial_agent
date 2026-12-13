"""Product catalog and product identity across HTTP/MCP/SQL business operations."""
import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4, UUID
import psycopg
import pytest
from test_business_integrity import read, quote_form, create_quote, action, quote_version, order_form, TODAY
from test_product_bom import form as bom_form, enable, action as bom_action, current as bom_current
from test_user_management import create as create_user, session


def form(**changes):
    return {'product_name':'产品-'+uuid4().hex[:10],'product_model':'Q641F','category':'球阀成品','unit':'台','dn':'DN50','pressure':'PN16','material':'WCB',**changes}

@pytest.fixture
def product(service):return service.insert_table_row('products',form())


def version(product):return str(read('SELECT version FROM public.products WHERE product_id=%s',(product['product_id'],))[0]['version'])


def linked_item(product,**changes):
    return {'product_id':str(product['product_id']),'product':product['product_name'],'product_model':product['product_model'],'quantity':2,'unit':product['unit'],'unit_price':'12.3456','tax_percent':'13',**changes}


def linked_bom(client,product,**changes):
    response=client.post('/api/boms',json=bom_form(product_id=str(product['product_id']),product_code=product['product_code'],product_name=product['product_name'],product_model=product['product_model'],unit=product['unit'],**changes))
    assert response.status_code==201,response.text
    return response.json()['bom_id']


def test_product_crud_numbering_cas_audit_and_duplicate_warning(client,service):
    body=form()
    response=client.post('/api/products',json=body)
    assert response.status_code==201,response.text
    identifier=response.json()['product_id']
    row=client.get('/api/products',params={'selected':identifier}).json()['selected']
    assert re.fullmatch(r'\d{8}-\d{6,}',row['product_code']) and row['version']=='1'
    assert client.post('/api/products',json=body|{'product_code':'MANUAL'}).status_code==422
    assert client.post('/api/products',json=body).json()['duplicate_count']==1
    update=body|{'product_id':identifier,'version':row['version'],'change_reason':'更正名称','product_name':'更正-'+uuid4().hex}
    assert client.put('/api/products',json=update).status_code==200
    assert client.put('/api/products',json=update).status_code==409
    assert client.put('/api/products',json=update|{'version':'2','change_reason':''}).status_code==409
    with pytest.raises(ValueError,match='编号'):
        service.update_table_row('products',{'product_id':identifier},{'product_code':'MANUAL','change_reason':'错误修改'})
    with pytest.raises(ValueError,match='修改原因'):
        service.update_table_row('products',{'product_id':identifier},{'remark':'未填原因'})
    history=client.get('/api/products/workspace',params={'product_id':identifier}).json()
    assert history['changes_total']==2 and history['changes'][0]['reason']=='更正名称'
    response=client.request('DELETE','/api/products',json={'product_id':identifier,'version':'2'})
    assert response.status_code==200,response.text
    assert len(read('SELECT 1 FROM public.product_changes WHERE product_id=%s',(identifier,)))==3
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute('DELETE FROM public.product_changes WHERE product_id=%s',(identifier,))


def test_product_fields_and_default_unit_validation(client,service):
    for changes in [{'product_name':' '},{'product_model':''},{'category':'未知'},{'unit':'乱填'},{'is_active':'false'}]:
        assert client.post('/api/products',json=form(**changes)).status_code in (422,409)
    assert client.post('/api/products',json=form(product_type='定制品',product_model='')).status_code==201
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute("INSERT INTO public.products(product_code,product_name,product_model,category,unit) VALUES('MANUAL','x','y','球阀','台')")


def test_quote_snapshots_lock_specs_rename_revision_and_conversion(client,customer,product,service):
    identifier=create_quote(client,customer,items=[linked_item(product)])
    before=read('SELECT * FROM public.quotation_items WHERE quotation_id=%s',(identifier,))[0]
    assert before['product_snapshot']['product_code']==product['product_code']
    for change in [{'unit':'件'},{'dn':'DN80'},{'product_model':'OTHER'},{'material':'304'}]:
        with pytest.raises(ValueError,match='已被业务引用'):
            service.update_table_row('products',{'product_id':product['product_id']},change|{'change_reason':'新规格'})
    service.update_table_row('products',{'product_id':product['product_id']},{'product_name':'新版名称','change_reason':'名称修正'})
    assert read('SELECT product_snapshot FROM public.quotation_items WHERE item_id=%s',(before['item_id'],))[0]['product_snapshot']==before['product_snapshot']
    assert client.request('DELETE','/api/products',json={'product_id':str(product['product_id']),'version':version(product)}).status_code==409
    assert action(client,identifier,'publish').status_code==200
    revised=action(client,identifier,'revise',revision_reason='修订历史规格')
    assert revised.status_code==200,revised.text
    new_id=revised.json()['quotation_id']
    assert read('SELECT product_snapshot FROM public.quotation_items WHERE quotation_id=%s',(new_id,))[0]['product_snapshot']==before['product_snapshot']
    assert action(client,new_id,'publish').status_code==200
    assert action(client,new_id,'accept').status_code==200
    result=action(client,new_id,'convert');assert result.status_code==200,result.text
    order=read('SELECT * FROM public.orders WHERE source_quotation_item_id IN (SELECT item_id FROM public.quotation_items WHERE quotation_id=%s)',(new_id,))[0]
    assert order['product_id']==before['product_id'] and order['product_snapshot']==before['product_snapshot']
    with pytest.raises(ValueError,match='来源报价'):
        service.update_table_row('orders',{'order_id':order['order_id']},{'product_id':None})


def test_inactive_preserves_existing_quote_but_rejects_new_selection(client,customer,product,service):
    identifier=create_quote(client,customer,items=[linked_item(product)])
    response=client.patch('/api/products',json={'product_id':str(product['product_id']),'version':version(product),'action':'disable','reason':'停止销售'})
    assert response.status_code==200,response.text
    assert client.post('/api/quotations',json=quote_form(customer,items=[linked_item(product)])).status_code==409
    body=quote_form(customer,items=[linked_item(product,quantity=3)])|{'quotation_id':identifier,'version':quote_version(identifier)}
    assert client.put('/api/quotations',json=body).status_code==200
    assert action(client,identifier,'publish').status_code==200
    revised=action(client,identifier,'revise',revision_reason='停用后原单修订');assert revised.status_code==200,revised.text
    assert not any(row['product_id']==str(product['product_id']) for row in client.get('/api/products',params={'active':'1'}).json()['items'])


def test_product_snapshot_forgery_and_identity_consistency(client,customer,product,service):
    identifier=create_quote(client,customer,items=[linked_item(product)])
    item=read('SELECT * FROM public.quotation_items WHERE quotation_id=%s',(identifier,))[0]
    with pytest.raises(ValueError,match='快照'):
        service.update_table_row('quotation_items',{'item_id':str(item['item_id'])},{'product_snapshot':{'product_name':'伪造'}})
    assert client.post('/api/quotations',json=quote_form(customer,items=[linked_item(product,unit='件')])).status_code==409
    assert client.post('/api/quotations',json=quote_form(customer,items=[linked_item(product,dn='DN80')])).status_code==409
    assert item['dn']==product['dn']
    with pytest.raises(ValueError,match='档案不一致'):
        service.insert_table_row('orders',order_form(customer,product_id=str(product['product_id']),product='错误名称',product_model=product['product_model']))


def test_bom_and_plan_use_product_identity_instead_of_same_name(client,customer,product,service):
    second=service.insert_table_row('products',form(product_name=product['product_name'],dn='DN80'))
    first_bom=linked_bom(client,product);enable(client,first_bom)
    wrong_bom=linked_bom(client,second);enable(client,wrong_bom)
    order=service.insert_table_row('orders',order_form(customer,product_id=str(product['product_id']),product=product['product_name'],product_model=product['product_model']))
    with pytest.raises(ValueError,match='同一个产品档案'):
        service.update_table_row('orders',{'order_id':order['order_id']},{'bom_id':wrong_bom})
    service.update_table_row('orders',{'order_id':order['order_id']},{'bom_id':first_bom})
    options=client.get('/api/production-plans/options',params={'order_id':order['order_id']}).json()
    assert first_bom in [r['bom_id'] for r in options['boms']] and wrong_bom not in [r['bom_id'] for r in options['boms']]
    owner=read('SELECT user_id FROM auth.users WHERE is_active LIMIT 1')[0]['user_id']
    response=client.post('/api/production-plans',json={'order_id':order['order_id'],'bom_id':wrong_bom,'owner_id':str(owner),'quantity':1,'start_date':TODAY.isoformat(),'finish_date':TODAY.isoformat()})
    assert response.status_code==201,response.text
    plan=response.json()['plan_id'];v=read('SELECT xmin::text AS version FROM public.production_plans WHERE plan_id=%s',(plan,))[0]['version']
    assert client.patch('/api/production-plans',json={'plan_id':plan,'version':v,'action':'confirm'}).status_code==409
    assert read('SELECT product_id FROM public.product_boms WHERE bom_id=%s',(first_bom,))[0]['product_id']==UUID(str(product['product_id']))
    workspace=client.get('/api/products/workspace',params={'product_id':str(product['product_id'])}).json()
    assert workspace['boms_total']==1 and workspace['orders_total']==1


def test_bom_revision_retains_snapshot_after_product_rename(client,product,service):
    identifier=linked_bom(client,product);enable(client,identifier)
    previous=bom_current(identifier)['product_snapshot']
    service.update_table_row('products',{'product_id':product['product_id']},{'product_name':'改名后的产品','change_reason':'标准名称更新'})
    revised=bom_action(client,identifier,'revise',change_reason='保留历史母件')
    assert revised.status_code==200,revised.text
    assert bom_current(revised.json()['bom_id'])['product_snapshot']==previous


def test_product_export_all_filtered_rows_and_formula_safety(client,service):
    prefix='导出-'+uuid4().hex
    for i in range(53):service.insert_table_row('products',form(product_name=prefix+str(i)))
    service.insert_table_row('products',form(product_name='=1+2',remark=prefix))
    result=client.get('/api/products/export',params={'keyword':prefix,'page':9,'selected':'ignored'})
    assert result.status_code==200 and result.content.startswith(b'\xef\xbb\xbf')
    rows=list(csv.reader(io.StringIO(result.content.decode('utf-8-sig'))));assert len(rows)==54
    assert client.get('/api/products',params={'keyword':prefix}).json()['total']==53
    formula=client.get('/api/products/export',params={'keyword':'=1+2'})
    assert "'=1+2" in formula.content.decode('utf-8-sig')


def test_product_viewer_permissions_and_csrf(http,service):
    user=create_user(service,'viewer');session(http,service,user)
    assert http.get('/api/products').status_code==200 and http.get('/api/products/export').status_code==200
    assert http.post('/api/products',json=form()).status_code==403
    user=create_user(service);session(http,service,user);http.headers.pop('X-CSRF-Token')
    assert http.post('/api/products',json=form()).status_code==403


@pytest.mark.parametrize('isolation',['read committed','repeatable read'])
def test_reference_creation_and_spec_edit_are_serialized(client,customer,product,service,isolation):
    identifier=create_quote(client,customer)
    barrier=Barrier(2)
    def run(link):
        try:
            with service.get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL '+isolation)
                barrier.wait(timeout=10)
                if link:
                    conn.execute('INSERT INTO public.quotation_items(quotation_id,line_number,product_id,product,product_model,quantity,unit,unit_price) VALUES(%s,3,%s,%s,%s,1,%s,1)',(identifier,product['product_id'],product['product_name'],product['product_model'],product['unit']))
                else:conn.execute("UPDATE public.products SET unit='件',change_reason='规格更换' WHERE product_id=%s",(product['product_id'],))
            return True
        except (psycopg.errors.CheckViolation,psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(run,True);b=pool.submit(run,False);results=[a.result(),b.result()]
    assert sum(results)==1

def test_renamed_product_can_use_historical_bom_for_new_order_and_plan(client,customer,product,service):
    bom=linked_bom(client,product);enable(client,bom)
    new_name='规范产品名称-'+uuid4().hex[:8]
    service.update_table_row('products',{'product_id':product['product_id']},{'product_name':new_name,'change_reason':'规范名称'})
    order=service.insert_table_row('orders',order_form(customer,product_id=str(product['product_id']),product=new_name,product_model=product['product_model']))
    service.update_table_row('orders',{'order_id':order['order_id']},{'bom_id':bom})
    owner=read('SELECT user_id FROM auth.users WHERE is_active LIMIT 1')[0]['user_id']
    response=client.post('/api/production-plans',json={'order_id':order['order_id'],'bom_id':bom,'owner_id':str(owner),'quantity':1,'start_date':TODAY.isoformat(),'finish_date':TODAY.isoformat()})
    assert response.status_code==201,response.text
    identifier=response.json()['plan_id']
    v=read('SELECT xmin::text AS version FROM public.production_plans WHERE plan_id=%s',(identifier,))[0]['version']
    result=client.patch('/api/production-plans',json={'plan_id':identifier,'version':v,'action':'confirm'})
    assert result.status_code==200,result.text


def test_temporary_quote_order_can_link_matching_product_before_planning(client,customer,service):
    name='临时产品-'+uuid4().hex[:8]
    identifier=create_quote(client,customer,items=[{'product':name,'product_model':'CUSTOM','quantity':1,'unit':'台','unit_price':'10'}])
    assert action(client,identifier,'publish').status_code==200
    assert action(client,identifier,'accept').status_code==200
    assert action(client,identifier,'convert').status_code==200
    item=read('SELECT * FROM public.quotation_items WHERE quotation_id=%s',(identifier,))[0]
    order=read('SELECT * FROM public.orders WHERE source_quotation_item_id=%s',(item['item_id'],))[0]
    product=service.insert_table_row('products',form(product_name=name,product_model='CUSTOM'))
    service.update_table_row('orders',{'order_id':order['order_id']},{'product_id':str(product['product_id'])})
    linked=read('SELECT * FROM public.orders WHERE order_id=%s',(order['order_id'],))[0]
    assert str(linked['product_id'])==str(product['product_id']) and linked['product_snapshot']['product_name']==name
    assert read('SELECT product_id,product_snapshot FROM public.quotation_items WHERE item_id=%s',(item['item_id'],))[0]=={'product_id':None,'product_snapshot':None}
    with pytest.raises(ValueError,match='不可再次更换'):
        service.update_table_row('orders',{'order_id':order['order_id']},{'product_id':None})


def test_stopped_master_unit_is_not_selectable_for_new_business(client,customer,service):
    product=service.insert_table_row('products',form(unit='克'))
    identifier=create_quote(client,customer,items=[linked_item(product)])
    with service.get_connection() as conn:conn.execute("UPDATE auth.base_data SET is_active=FALSE WHERE category='unit' AND code='克'")
    try:
        assert client.post('/api/products',json=form(unit='克')).status_code==409
        record=client.get('/api/products',params={'selected':str(product['product_id'])}).json()['selected']
        assert record['unit_enabled'] is False
        assert client.post('/api/quotations',json=quote_form(customer,items=[linked_item(product)])).status_code==409
        body=quote_form(customer,items=[linked_item(product,unit_price='11')])|{'quotation_id':identifier,'version':quote_version(identifier)}
        assert client.put('/api/quotations',json=body).status_code==200
    finally:
        with service.get_connection() as conn:conn.execute("UPDATE auth.base_data SET is_active=TRUE WHERE category='unit' AND code='克'")
