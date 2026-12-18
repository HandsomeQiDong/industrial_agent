from uuid import uuid4
from test_business_integrity import TODAY
from test_inventory import stock,document,act,post


def test_purchase_confirmation_partial_receipts_and_cancellation(client,stock):
    body={'purchase_id':str(uuid4()),'supplier':'测试供应商','due_date':TODAY.isoformat(),
          'lines':[{'item_id':stock['item']['item_id'],'quantity':'10','unit_price':'12.34'}]}
    r=client.post('/api/fulfillment/purchases',json=body);assert r.status_code==201,r.text
    row=r.json()
    r=client.patch('/api/fulfillment/purchases',json={'record_id':row['purchase_id'],'version':row['version'],'action':'confirm'})
    assert r.status_code==200,r.text;row=r.json()
    first=document(client,stock,'采购入库','4',purchase_id=row['purchase_id']);post(client,first)
    more=document(client,stock,'采购入库','7',purchase_id=row['purchase_id'])
    assert act(client,more).status_code==409
    last=document(client,stock,'采购入库','6',purchase_id=row['purchase_id']);post(client,last)
    data=client.get('/api/fulfillment/purchases',params={'selected':row['purchase_id']}).json()
    assert float(data['selected']['display_lines'][0]['received'])==10
    cancel={'record_id':row['purchase_id'],'version':row['version'],'action':'void','reason':'采购取消'}
    assert client.patch('/api/fulfillment/purchases',json=cancel).status_code==409
    assert act(client,last,'reverse','撤销收货').status_code==200
    assert act(client,first,'reverse','撤销收货').status_code==200
    assert client.patch('/api/fulfillment/purchases',json=cancel).status_code==200
    assert act(client,more).status_code==409
