from datetime import timedelta
import re
from uuid import uuid4

from test_business_integrity import TODAY, read
from test_user_management import create, session
from quote_documents import words
from decimal import Decimal

API = '/api/quotes'


def data():
    line = dict(product_name='铸造阀体', model_spec='DN50\nCF8', quantity='2', unit_price='120',
                discount_rate='15', tax_rate='13', net_amount='204.00', tax_amount='26.52', gross_amount='230.52')
    return dict(quote_company_name='铸造测试公司', customer_name='客户'+uuid4().hex,
                quote_date=str(TODAY), valid_until=str(TODAY+timedelta(days=20)),
                gross_total='230.52', internal_remark='不可打印的内部信息', items=[line])


def ok(res):
    assert res.is_success, res.text
    return res.json()


def test_lifecycle(client):
    opts = ok(client.get(API+'/options'))
    assert opts['today']==str(TODAY) and opts['owners']
    no = ok(client.post(API+'/reserve'))['quote_no']
    assert re.fullmatch(r'QUO-\d{8}-\d{4}',no)
    q = ok(client.post(API,json=dict(data(),quote_no=no)))
    url = API+'/'+q['id']
    assert q['quote_no']==no and q['amount_in_words']=='贰佰叁拾元伍角贰分'
    assert ok(client.get(url))['items']==q['items']
    assert ok(client.get(API,params={'keyword':q['customer_name'],'status':'DRAFT'}))['total']==1
    updated = ok(client.put(url,json=dict(q,title='铸件报价')))
    assert client.put(url,json=q).status_code==409
    final = ok(client.post(url+'/finalize',json={'version':updated['version']}))
    assert final['status']=='FINALIZED' and client.put(url,json=final).status_code==409
    assert client.get(url+'/print').content.startswith(b'%PDF')
    void = ok(client.post(url+'/void',json={'version':final['version'],'void_reason':'需求调整'}))
    assert void['status']=='VOID'
    pdf = client.get(url+'/pdf')
    assert 'attachment' in pdf.headers['content-disposition']
    assert '已作废'.encode('utf-16-be').hex().encode() in pdf.content
    assert q['internal_remark'].encode('utf-16-be').hex().encode() not in pdf.content
    copy = ok(client.post(url+'/copy'))
    assert copy['quote_no']!=no and copy['source_quote_id']==q['id'] and copy['status']=='DRAFT'
    assert copy['void_reason'] is None and copy['items'][0]['model_spec']=='DN50\nCF8'
    assert copy['valid_until']==str(TODAY+timedelta(days=opts['validity_days']))
    events=read('SELECT payload FROM auth.quote_events WHERE quote_id IN (%s,%s)',(q['id'],copy['id']))
    assert {r['payload']['event_type'] for r in events}=={'quote.'+v for v in ('created','updated','finalized','voided','pdf_generated','copied')}


def test_validation_and_rounding(client):
    doc = data()
    draft = ok(client.post(API,json=dict(doc,items=[],customer_name='',gross_total='0')))
    assert client.post(API+'/'+draft['id']+'/finalize',json={'version':1}).status_code==422
    for patch in [dict(customer_name=''),dict(items=[],gross_total=0),dict(gross_total='230.54'),dict(currency='USD'),
                  dict(valid_until=str(TODAY-timedelta(days=1)))]:
        assert client.post(API+'/finalize',json={**doc,**patch}).status_code==422
    for k,v in [('quantity','0'),('product_name',''),('unit_price','-1'),('quantity','1.11111'),
                ('discount_rate','101'),('net_amount','203.50'),('tax_rate','13.001')]:
        res=client.post(API+'/finalize',json=dict(doc,items=[{**doc['items'][0],k:v}]))
        assert res.status_code==422 and '第 1 行' in res.json()['error']
    line=dict(product_name='阀体',quantity='100',unit_price='0.0001',discount_rate='50',tax_rate='50')
    q=ok(client.post(API+'/finalize',json=dict(doc,items=[line],freight_amount='1.22',gross_total='1.24')))
    assert q['net_total']=='0.01' and q['tax_total']=='0.01'
    assert words(Decimal('100010001.05'))=='壹亿零壹万零壹元零伍分'


def test_minimal_draft_and_pagination(client):
    opts = ok(client.get(API+'/options'))
    minimal = ok(client.post(API,json={'quote_date':str(TODAY)}))
    assert minimal['items']==[] and minimal['quote_company_name']==opts['company_name']
    assert minimal['valid_until']==str(TODAY+timedelta(days=opts['validity_days']))
    doc = data()
    line = dict(product_name='铸造阀体',quantity='42.4',unit='千克',unit_price='11.50',
                model_spec='DN50\nCF8',discount_rate='',tax_rate='0')
    doc.update(items=[line]*50, gross_total='24380.00')
    q = ok(client.post(API+'/finalize',json=doc))
    assert q['items'][0]['net_amount']=='487.60'
    pdf = client.get(API+'/'+q['id']+'/pdf').content
    assert b'/FontDescriptor' in pdf and b'/MediaBox [0 0 595 842]' in pdf
    def count(value):
        return pdf.count(value.encode('utf-16-be').hex().encode())
    assert count('铸造阀体')==50 and count('未税单价')>1 and count('含税总额')==1
    assert not count('草稿预览') and not count(doc['internal_remark'])
    assert ok(client.get(API,params={'size':1,'page':2}))['items'][0]['id']==minimal['id']
    assert ok(client.get(API,params={'valid_from':str(TODAY+timedelta(days=50))}))['total']==0


def test_owner_and_admin(client,service):
    q=ok(client.post(API,json=data()))
    url=API+'/'+q['id']
    session(client,service,create(service))
    assert ok(client.get(API))['total']==0
    for path in ('','/print','/pdf'):
        assert client.get(url+path).status_code==404
    for path in ('/copy','/void','/finalize'):
        assert client.post(url+path,json=q).status_code==404
    assert client.put(url,json=q).status_code==404
    session(client,service,create(service,'admin'))
    assert ok(client.put(url,json=q))['version']==2
    assert ok(client.post(url+'/void',json={'version':2}))['status']=='VOID'
