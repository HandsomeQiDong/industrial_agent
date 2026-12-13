"""Currency/unit rules share DB enforcement for HTTP, MCP and direct SQL."""
import psycopg
import pytest
from test_user_management import admin
from test_business_integrity import quote_form, create_quote, read, quote_version, action


def catalog(client, category, code):
    return next(row for row in client.get('/api/base-data').json()['items'] if row['category']==category and row['code']==code)


def change(client,category,code,**changes):
    row=catalog(client,category,code)
    body={k:row[k] for k in ('category','code','is_active','is_default','sort_order','version')}
    return client.patch('/api/base-data',json=body|{'reason':'基础数据验收',**changes})


def test_catalog_permissions_versions_and_defaults(admin,service):
    client,_=admin
    assert len(client.get('/api/base-data').json()['items'])>=26
    before=catalog(client,'currency','GBP')
    response=change(client,'currency','GBP',sort_order=61)
    assert response.status_code==200,response.text
    body={k:before[k] for k in ('category','code','is_active','is_default','sort_order','version')}
    assert client.patch('/api/base-data',json=body|{'reason':'过期版本'}).status_code==409
    assert change(client,'currency','CNY',is_active=False).status_code==409
    assert change(client,'currency','USD',is_default=True).status_code==200
    assert catalog(client,'currency','USD')['is_default']
    assert change(client,'currency','CNY',is_default=True).status_code==200
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute("DELETE FROM auth.base_data WHERE category='unit' AND code='吨'")
    client.headers.pop('X-CSRF-Token')
    assert client.patch('/api/base-data',json=body|{'reason':'CSRF'}).status_code==403


def test_catalog_operator_can_read_not_write(client):
    assert client.get('/api/base-data').status_code==200
    assert change(client,'unit','吨',is_active=False).status_code==403


def test_foreign_currency_roundtrip_revision_and_conversion_guard(client,customer,service):
    identifier=create_quote(client,customer,currency='USD',shipping_fee='50')
    quote=client.get('/api/quotations',params={'selected':identifier}).json()['selected']
    assert quote['currency']=='USD'
    assert quote['net_total']=='75.04' and quote['tax_total']=='4.82' and quote['grand_total']=='129.86'
    assert action(client,identifier,'publish').status_code==200
    assert action(client,identifier,'accept').status_code==200
    assert action(client,identifier,'convert').status_code==409
    item=quote['items'][0]
    with pytest.raises(ValueError,match='人民币'):
        service.insert_table_row('orders',{'customer_id':customer['customer_id'],'source_quotation_item_id':item['item_id'],'product':item['product'],'quantity':item['quantity'],'unit':item['unit'],'unit_price':item['unit_price'],'order_date':quote['quote_date'],'due_date':quote['delivery_date']})
    other=create_quote(client,customer,currency='EUR')
    assert action(client,other,'publish').status_code==200
    result=action(client,other,'revise',revision_reason='保留币种')
    assert result.status_code==200,result.text
    assert read('SELECT currency FROM public.quotations WHERE quotation_id=%s',(result.json()['quotation_id'],))[0]['currency']=='EUR'


def test_stopped_unit_preserves_history_reorder_and_blocks_new_rows(admin,customer,service):
    client,_=admin
    items=[{'product':'历史升单位','quantity':2,'unit':'升','unit_price':'10'}, {'product':'正常件','quantity':1,'unit':'件','unit_price':'2'}]
    identifier=create_quote(client,customer,items=items)
    ids=read('SELECT item_id FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number',(identifier,))
    assert change(client,'unit','升',is_active=False).status_code==200
    try:
        assert client.post('/api/quotations',json=quote_form(customer,items=items)).status_code==409
        body=quote_form(customer,items=[dict(i,product_model='') for i in reversed(items)])|{'quotation_id':identifier,'version':quote_version(identifier)}
        response=client.put('/api/quotations',json=body)
        assert response.status_code==200,response.text
        after=read('SELECT item_id,unit FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number',(identifier,))
        assert [r['item_id'] for r in after]==[r['item_id'] for r in reversed(ids)]
        body['items'].append(items[0]);body['version']=quote_version(identifier)
        assert client.put('/api/quotations',json=body).status_code==409
        assert len(read('SELECT 1 FROM public.quotation_items WHERE quotation_id=%s',(identifier,)))==2
        with pytest.raises(ValueError,match='计量单位'):
            service.insert_table_row('quotation_items',dict(items[0],quotation_id=identifier,line_number=3))
        with pytest.raises(psycopg.errors.CheckViolation):
            with service.get_connection() as conn:conn.execute("INSERT INTO public.quotation_items(quotation_id,line_number,product,quantity,unit,unit_price) VALUES(%s,3,'直接SQL',1,'升',1)",(identifier,))
    finally:assert change(client,'unit','升',is_active=True).status_code==200


def test_stopped_currency_and_invalid_codes(admin,customer,service):
    client,_=admin
    identifier=create_quote(client,customer,currency='JPY')
    assert change(client,'currency','JPY',is_active=False).status_code==200
    try:
        assert client.post('/api/quotations',json=quote_form(customer,currency='JPY')).status_code==409
        body=quote_form(customer,currency='JPY')|{'quotation_id':identifier,'version':quote_version(identifier)}
        assert client.put('/api/quotations',json=body).status_code==200
        assert client.post('/api/quotations',json=quote_form(customer,currency='XYZ')).status_code==409
        assert client.post('/api/quotations',json=quote_form(customer,currency='usd')).status_code==422
        with pytest.raises(ValueError,match='币种'):
            service.update_table_row('quotations',{'quotation_id':identifier},{'currency':'XYZ'})
    finally:assert change(client,'currency','JPY',is_active=True).status_code==200


def test_replace_at_max_rows_and_transactional_rollback(client,customer):
    items=[{'product':'产品'+str(i),'quantity':1,'unit':'件','unit_price':'1'} for i in range(100)]
    identifier=create_quote(client,customer,items=items)
    items[0]['product']='替换产品'
    body=quote_form(customer,items=items)|{'quotation_id':identifier,'version':quote_version(identifier)}
    response=client.put('/api/quotations',json=body)
    assert response.status_code==200,response.text
    items[0]['unit']='乱填单位';body['version']=quote_version(identifier)
    assert client.put('/api/quotations',json=body).status_code==409
    assert len(read('SELECT 1 FROM public.quotation_items WHERE quotation_id=%s',(identifier,)))==100
    assert read('SELECT unit FROM public.quotation_items WHERE quotation_id=%s AND line_number=1',(identifier,))[0]['unit']=='件'


def test_configured_defaults_apply_to_http_mcp_and_sql(admin,customer,service):
    client,_=admin
    assert change(client,'currency','USD',is_default=True).status_code==200
    assert change(client,'unit','件',is_default=True).status_code==200
    try:
        identifier=create_quote(client,customer)
        row=read('SELECT currency FROM public.quotations WHERE quotation_id=%s',(identifier,))[0]
        assert row['currency']=='USD'
        assert all(i['unit']=='件' for i in read('SELECT unit FROM public.quotation_items WHERE quotation_id=%s',(identifier,)))
        service.insert_table_row('quotation_items',{'quotation_id':identifier,'line_number':3,'product':'默认单位','quantity':1,'unit_price':'1'})
        assert read('SELECT unit FROM public.quotation_items WHERE quotation_id=%s AND line_number=3',(identifier,))[0]['unit']=='件'
        # An older client that omits currency during edit must retain the existing currency.
        body=quote_form(customer)|{'quotation_id':identifier,'version':quote_version(identifier)}
        assert client.put('/api/quotations',json=body).status_code==200
        assert read('SELECT currency FROM public.quotations WHERE quotation_id=%s',(identifier,))[0]['currency']=='USD'
    finally:
        assert change(client,'currency','CNY',is_default=True).status_code==200
        assert change(client,'unit','台',is_default=True).status_code==200
