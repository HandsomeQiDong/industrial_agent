"""Run only with an isolated localhost *_test database migrated through 026."""
from uuid import uuid4
from test_business_integrity import read, TODAY
from test_inventory import stock, production, document, act, post


def inspection(client, p, **changes):
    result=client.post('/api/fulfillment/inspections',json={
        'inspection_id':str(uuid4()),'work_order_id':p['work'],'batch_id':p['batch']['batch_id'],
        'quantity':'6','accepted':'5','disposition':'隔离返工',
        'checks':[{'name':'尺寸','standard':'按图纸','actual':'5件符合，1件超差','result':'不合格'}],**changes})
    assert result.status_code==201,result.text
    return result.json()


def action(client, record, action='confirm', resource='inspections'):
    key='inspection_id' if resource=='inspections' else 'shipment_id'
    return client.patch('/api/fulfillment/'+resource,json={'record_id':record[key],'version':record['version'],'action':action,'reason':'测试更正'})


def test_release_batches_retests_and_receipt_reversal(client,production,stock,service):
    p=production
    with service.get_connection() as conn:
        conn.execute("INSERT INTO product_quality_policies(product_id,required,reason) VALUES(%s,true,'测试强制检验')",(p['product']['product_id'],))
    target={**p,'rack':stock['rack']}
    receipt=document(client,target,'生产入库','6',work_order_id=p['work'])
    assert act(client,receipt).status_code==409
    first=inspection(client,p)
    result=action(client,first);assert result.status_code==200,result.text
    first=result.json()
    assert act(client,receipt).status_code==409
    retry=inspection(client,p,parent_id=first['inspection_id'],quantity='1',accepted='1',checks=[{'name':'复检','standard':'按图纸','actual':'符合','result':'合格'}])
    result=action(client,retry);assert result.status_code==200,result.text
    retry=result.json()
    post(client,receipt)
    assert action(client,retry,'void').status_code==409
    assert action(client,first,'void').status_code==409
    assert act(client,receipt,'reverse','撤销入库').status_code==200
    assert action(client,retry,'void').status_code==200
    assert action(client,first,'void').status_code==200


def test_advisory_policy_and_duplicate_inspections(client,production,stock):
    p=production
    assert client.get('/api/fulfillment/policy',params={'product_id':p['product']['product_id']}).json()['required'] is False
    row=inspection(client,p)
    assert action(client,row).status_code==200
    duplicate=inspection(client,p)
    assert action(client,duplicate).status_code==409
    assert action(client,row).status_code==409
    receipt=document(client,{**p,'rack':stock['rack']},'生产入库','6',work_order_id=p['work'])
    post(client,receipt)
    progress=client.get('/api/fulfillment/progress',params={'work_order_id':p['work']}).json()
    assert float(progress['received'])==6 and float(progress['pending_receipt'])==0


def test_shipment_signoff_and_reverse_protection(client,production,stock):
    p=production; target={**p,'rack':stock['rack']}
    post(client,document(client,target,'生产入库','6',work_order_id=p['work']))
    outbound=document(client,target,'销售出库','3',order_id=p['order']['order_id']);post(client,outbound)
    body={'shipment_id':str(uuid4()),'document_id':outbound['document_id'],'shipped_date':TODAY.isoformat()}
    response=client.post('/api/fulfillment/shipments',json=body);assert response.status_code==201,response.text
    row=response.json()
    assert act(client,outbound,'reverse','测试冲销').status_code==409
    update={**body,'version':row['version'],'status':'已签收','signed_date':TODAY.isoformat(),'signed_quantity':'4','receiver':'收货员'}
    assert client.put('/api/fulfillment/shipments',json=update).status_code==409
    update['signed_quantity']='2'
    assert client.put('/api/fulfillment/shipments',json=update).status_code==409
    update['remark']='短收1件，等待核实'
    result=client.put('/api/fulfillment/shipments',json=update);assert result.status_code==200,result.text
    assert action(client,result.json(),'void','shipments').status_code==200
    assert act(client,outbound,'reverse','测试冲销').status_code==200


def test_concurrent_confirmations_do_not_double_allocate(client,production,service):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    import psycopg
    first=inspection(client,production)
    second=inspection(client,production)
    gate=Barrier(2)
    def confirm(record):
        gate.wait()
        try:
            with service.get_connection() as conn:
                conn.execute("UPDATE quality_lots SET status='已确认' WHERE inspection_id=%s",(record['inspection_id'],))
            return True
        except psycopg.errors.CheckViolation:
            return False
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(confirm,[first,second]))
    assert sorted(results)==[False,True]


def test_input_consistency_and_policy_permissions(client,production):
    p=production
    body={'work_order_id':p['work'],'batch_id':p['batch']['batch_id'],'quantity':'1','accepted':'1',
          'checks':[{'name':'尺寸','standard':'图纸','actual':'超差','result':'不合格'}]}
    assert client.post('/api/fulfillment/inspections',json=body).status_code==409
    result=client.put('/api/fulfillment/policy',json={'product_id':p['product']['product_id'],'required':True,'version':0,'reason':'按图纸检验'})
    assert result.status_code==403
    assert client.get('/api/fulfillment/policy',params={'product_id':p['product']['product_id']}).json()['required'] is False
