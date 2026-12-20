"""Quotation decimal weights across HTTP, MCP, SQL, revision and order conversion."""
from decimal import Decimal
import psycopg
import pytest
from test_business_integrity import quote_form,create_quote,read,quote_version,action
from test_sales_order_documents import current
from test_user_management import admin


def line(quantity='42.4',unit='千克',price='11.50'):
    return dict(product='铸造阀体精度验收',product_model='DN50',quantity=quantity,unit=unit,unit_price=price,discount_percent='0',tax_percent='0')


def selected(client,identifier):
    return client.get('/api/quotations',params={'selected':identifier}).json()['selected']


@pytest.mark.parametrize('quantity,price,amount',[
    ('2.1','11.50','24.15'),('42.4','11.50','487.60'),('0.5','11.50','5.75'),
    ('0.125','80.00','10.00'),('0.000001','5000','0.01'),
    ('2147483646.123456','0.0001','214748.36')])
def test_decimal_create_edit_copy_and_revision(client,customer,quantity,price,amount):
    identifier=create_quote(client,customer,shipping_fee='0',items=[line(quantity,price=price)])
    quote=selected(client,identifier)
    assert Decimal(str(quote['items'][0]['quantity']))==Decimal(quantity)
    assert Decimal(quote['grand_total'])==Decimal(amount)
    payload=quote_form(customer,shipping_fee='0',items=[line(quantity,price=price),line(quantity,price=price)])
    result=client.put('/api/quotations',json=payload|{'quotation_id':identifier,'version':quote['version']})
    assert result.status_code==200,result.text
    quote=selected(client,identifier)
    assert all(Decimal(str(i['quantity']))==Decimal(quantity) for i in quote['items'])
    assert Decimal(quote['grand_total'])==2*Decimal(amount)
    assert action(client,identifier,'publish').status_code==200
    result=action(client,identifier,'revise',revision_reason='小数重量修订验收')
    assert result.status_code==200,result.text
    revised=selected(client,result.json()['quotation_id'])
    assert revised['revision']==2
    assert all(Decimal(str(i['quantity']))==Decimal(quantity) for i in revised['items'])
    assert revised['grand_total']==quote['grand_total']


def test_decimal_quote_converts_exactly_without_inventing_sets(client,customer):
    identifier=create_quote(client,customer,shipping_fee='0',items=[line()])
    assert action(client,identifier,'publish').status_code==200
    assert action(client,identifier,'accept').status_code==200
    result=action(client,identifier,'convert');assert result.status_code==200,result.text
    header=read('SELECT order_id FROM sales_order_headers WHERE source_quotation_id=%s',(identifier,))[0]
    order=current(client,header['order_id'])
    assert Decimal(str(order['items'][0]['quantity']))==Decimal('42.4')
    assert order['items'][0]['unit']=='千克'
    assert Decimal(order['grand_total'])==Decimal('487.60')
    quote=selected(client,identifier)
    assert order['items'][0]['source_quotation_item_id']==quote['items'][0]['item_id']
    assert action(client,identifier,'convert').status_code==409


@pytest.mark.parametrize('quantity,unit', [('0','千克'),('-1','千克'),('0.0000001','千克'),
    ('2.1234567','千克'),('2147483647.000001','千克'),('2.1','件'),('0.5','套'),('2.1','台')])
def test_invalid_quantities_rejected_by_http_mcp_and_direct_sql(client,customer,service,quantity,unit):
    payload=quote_form(customer,items=[line(quantity,unit)])
    result=client.post('/api/quotations',json=payload)
    assert result.status_code==422,result.text
    assert '数量' in result.json()['error']
    identifier=create_quote(client,customer,items=[line('1')])
    saved=selected(client,identifier)['items'][0]
    with pytest.raises(ValueError,match='数量'):
        service.update_table_row('quotation_items',{'item_id':saved['item_id']},{'quantity':quantity,'unit':unit})
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:
            conn.execute('UPDATE quotation_items SET quantity=%s,unit=%s WHERE item_id=%s',(quantity,unit,saved['item_id']))
    stored=read('SELECT quantity,unit FROM quotation_items WHERE item_id=%s',(saved['item_id'],))[0]
    assert stored['quantity']==Decimal('1') and stored['unit']=='千克'


@pytest.mark.parametrize('unit',['件','套','台'])
def test_count_units_keep_integer_rule(client,customer,unit):
    identifier=create_quote(client,customer,items=[line('2',unit)])
    assert Decimal(str(selected(client,identifier)['items'][0]['quantity']))==2


def test_omitted_unit_uses_configured_default_with_decimal_weight(admin,customer,service):
    from test_quotation_base_data import change
    client,_=admin
    previous=next(row['code'] for row in client.get('/api/base-data').json()['items'] if row['category']=='unit' and row['is_default'])
    try:
        assert change(client,'unit','千克',is_default=True).status_code==200
        item=line('0.5');item.pop('unit')
        identifier=create_quote(client,customer,items=[item])
        quote=selected(client,identifier)
        assert quote['items'][0]['unit']=='千克'
        assert Decimal(str(quote['items'][0]['quantity']))==Decimal('0.5')
    finally:
        assert change(client,'unit',previous,is_default=True).status_code==200
