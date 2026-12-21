from uuid import uuid4
import base64
from test_business_integrity import TODAY,read,order_form
from test_products import product
from test_inventory import stock,production,document,post
from test_production_execution import action as work_action


def create(client,resource,body):
    response=client.post('/api/fulfillment/'+resource,json=body)
    assert response.status_code==201,response.text
    return response.json()


def change(client,resource,row,key,action='confirm'):
    return client.patch('/api/fulfillment/'+resource,json={'record_id':row[key],'version':row['version'],'action':action,'reason':'测试更正'})


def test_route_ready_only_after_publication(client, product):
    pid = product['product_id']

    def ready():
        result = client.get('/api/sales-flow', params={'op': 'product', 'product_id': pid})
        assert result.status_code == 200, result.text
        return result.json()['process_ready']

    assert not ready()
    row = create(client, 'technical', {
        'document_id': str(uuid4()), 'product_id': pid, 'kind': '工艺路线',
        'code': 'RT-' + uuid4().hex, 'revision': '1', 'title': '测试工艺路线',
        'effective_from': TODAY.isoformat(), 'content': '造型 → 浇注 → 检验'
    })
    assert not ready()
    assert change(client, 'technical', row, 'document_id').status_code == 200
    assert ready()


def test_technical_release_overlap_file_and_immutable_version(client,production):
    body={'document_id':str(uuid4()),'product_id':production['product']['product_id'],'kind':'图纸','code':'DRAW-'+uuid4().hex,'revision':'1','title':'测试图纸','effective_from':TODAY.isoformat(),'content':'测试技术要求','file_name':'test.pdf','file_content':base64.b64encode(b'%PDF-1.4 test').decode()}
    row=create(client,'technical',body)
    assert 'file_data' not in row
    result=change(client,'technical',row,'document_id');assert result.status_code==200,result.text;row=result.json()
    assert client.get('/api/fulfillment/technical-file',params={'document_id':row['document_id']}).content==b'%PDF-1.4 test'
    assert client.put('/api/fulfillment/technical',json={**body,'version':row['version'],'content':'改写'}).status_code==409
    newer=create(client,'technical',{**body,'document_id':str(uuid4()),'revision':'2'})
    assert change(client,'technical',newer,'document_id').status_code==409
    assert change(client,'technical',row,'document_id','void').status_code==200
    assert change(client,'technical',newer,'document_id').status_code==200


def test_cost_uses_actual_net_issues_and_freezes_snapshot(client,production,stock):
    p=production
    post(client,document(client,stock,'期初入库','20'))
    post(client,document(client,stock,'生产领料','4',work_order_id=p['work']))
    body={'cost_id':str(uuid4()),'work_order_id':p['work'],'rates':[],'hourly_rate':'60','outsourcing':'10','overhead':'5','basis':'测试核算依据'}
    row=create(client,'costs',body)
    assert change(client,'costs',row,'cost_id').status_code==409
    assert work_action(client,p['work'],'finish').status_code==200
    assert change(client,'costs',row,'cost_id').status_code==409
    body.update(version=row['version'],rates=[{'item_id':stock['item']['item_id'],'price':'2.50'}])
    result=client.put('/api/fulfillment/costs',json=body);assert result.status_code==200,result.text;row=result.json()
    result=change(client,'costs',row,'cost_id');assert result.status_code==200,result.text;row=result.json()
    assert float(row['snapshot']['material_amount'])==10
    assert float(row['snapshot']['total'])==25
    assert row['snapshot']['good_quantity']==6
    assert client.put('/api/fulfillment/costs',json={**body,'version':row['version'],'overhead':'20'}).status_code==409
    assert change(client,'costs',row,'cost_id','void').status_code==200


def test_work_order_retains_released_document_after_retirement(client,production,service):
    from test_production_plans import create as plan_create,act as plan_action
    from test_production_execution import wo
    p=production
    body={'product_id':p['product']['product_id'],'kind':'作业指导书','code':'WI-'+uuid4().hex,'revision':'1','title':'现场作业','effective_from':TODAY.isoformat(),'content':'检查图纸版本后执行'}
    doc=create(client,'technical',body)
    r=change(client,'technical',doc,'document_id');assert r.status_code==200,r.text;doc=r.json()
    source=read('SELECT * FROM production_work_orders WHERE work_order_id=%s',(p['work'],))[0]
    order=service.insert_table_row('orders',order_form({'customer_id':p['order']['customer_id']},product_id=p['product']['product_id'],product=p['product']['product_name'],product_model=p['product']['product_model'],unit=p['product']['unit'],quantity=6))
    plan={'order_id':order['order_id'],'bom_id':str(source['bom_id']),'owner_id':str(source['owner_id']),'quantity':6,'start_date':TODAY.isoformat(),'finish_date':TODAY.isoformat()}
    plan['plan_id']=plan_create(client,plan)
    assert plan_action(client,plan['plan_id'],'confirm').status_code==200
    work=wo(client,plan)
    r=work_action(client,work,'release');assert r.status_code==200,r.text
    bound=client.get('/api/fulfillment/work-documents',params={'work_order_id':work}).json()
    assert any(x['document_id']==doc['document_id'] for x in bound)
    assert change(client,'technical',doc,'document_id','void').status_code==200
    assert client.get('/api/fulfillment/work-documents',params={'work_order_id':work}).json()==bound
