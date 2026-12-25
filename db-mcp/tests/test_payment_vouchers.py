"""Run only against the isolated *_test database through migration 044."""
import base64
from uuid import uuid4

from test_sales_order_documents import create, current
from test_business_integrity import read
from test_user_management import create as create_user, session

API='/api/sales-orders/vouchers'


def test_upload_list_download_and_ledger_unchanged(client,customer):
    order=create(client,customer)
    entries_before=read('SELECT count(*) AS count FROM auth.sales_entries WHERE order_id=%s',(order['order_id'],))[0]['count']
    body=dict(order_id=order['order_id'],file_name='凭证.png',
              content=base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode())
    first=client.post(API,json=body)
    assert first.status_code==201,first.text
    second=client.post(API,json={**body,'file_name':'回单.pdf','content':base64.b64encode(b'%PDF-1.4\nfixture').decode()})
    assert second.status_code==201,second.text
    items=client.get(API,params={'order_id':order['order_id']}).json()['items']
    assert len(items)==2 and 'content' not in items[0]
    downloaded=client.get(API+'/file',params={'id':first.json()['id']})
    assert downloaded.content==b'\x89PNG\r\n\x1a\nfixture'
    assert downloaded.headers['x-content-type-options']=='nosniff'
    assert client.delete(API+'/file',params={'id':first.json()['id']}).status_code==204
    assert client.get(API+'/file',params={'id':first.json()['id']}).status_code==400
    remaining=client.get(API,params={'order_id':order['order_id']}).json()['items']
    assert [item['id'] for item in remaining]==[second.json()['id']]
    deleted=read('SELECT deleted_at,deleted_by FROM auth.sales_payment_vouchers WHERE id=%s',(first.json()['id'],))[0]
    assert deleted['deleted_at'] is not None and deleted['deleted_by']
    assert client.delete(API+'/file',params={'id':first.json()['id']}).status_code==400
    assert current(client,order['order_id'])['grand_total']==order['grand_total']
    assert read('SELECT count(*) AS count FROM auth.sales_entries WHERE order_id=%s',(order['order_id'],))[0]['count']==entries_before
    assert client.post(API,json={**body,'content':base64.b64encode(b'<html>').decode()}).status_code==400
    assert client.get(API+'/file',params={'id':str(uuid4())}).status_code==400


def test_viewer_cannot_access(http,service,client,customer):
    order=create(client,customer)
    user=create_user(service,'viewer')
    session(http,service,user)
    assert http.get(API,params={'order_id':order['order_id']}).status_code==403
    assert http.post(API,json={'order_id':order['order_id']}).status_code==403
    assert http.delete(API+'/file',params={'id':str(uuid4())}).status_code==403
