"""Decimal sales quantities survive HTTP, PostgreSQL and amount calculations."""
from decimal import Decimal
import pytest
import psycopg
from test_sales_order_documents import form,current,body
from test_business_integrity import read,order_form

@pytest.mark.parametrize('unit,quantity,total', [('千克','21.2','243.80'),('克','0.125','1.44'),('吨','0.000001','0.00'),('米','2.345678','26.98')])
def test_decimal_document_roundtrip(client,customer,unit,quantity,total):
    payload=form(customer)
    payload['shipping_fee']='0'
    payload['items']=payload['items'][:1]
    payload['items'][0].update(unit=unit,quantity=quantity,line_unit_price='11.5',discount_percent='0',tax_percent='0')
    response=client.post('/api/sales-orders',json=payload)
    assert response.status_code==201,response.text
    saved=current(client,response.json()['order_id'])
    assert Decimal(str(saved['items'][0]['quantity']))==Decimal(quantity)
    assert Decimal(saved['grand_total'])==Decimal(total)
    changed=body(saved);changed['items'][0]['quantity']='0.5'
    response=client.put('/api/sales-orders',json=changed)
    assert response.status_code==200,response.text
    saved=current(client,saved['order_id'])
    assert Decimal(str(saved['quantity']))==Decimal('0.5')
    assert Decimal(saved['grand_total'])==Decimal('5.75')

@pytest.mark.parametrize('unit,quantity',[('千克','0'),('克','-1'),('千克','0.0000001'),('千克','2147483647.1'),('件','1.2'),('套','0.5'),('箱','2.1'),('千克',True)])
def test_reject_invalid_quantity_without_persisting(client,customer,unit,quantity):
    payload=form(customer);payload['items'][0].update(unit=unit,quantity=quantity)
    response=client.post('/api/sales-orders',json=payload)
    assert response.status_code==422,response.text

def test_legacy_order_can_save_decimal_weight(client,customer):
    response=client.post('/api/orders',json=order_form(customer,unit='千克',quantity='21.2',unit_price='11.5'))
    assert response.status_code==201,response.text
    saved=read('SELECT quantity,amount FROM orders WHERE order_id=%s',(response.json()['order_id'],))[0]
    assert saved['quantity']==Decimal('21.2') and saved['amount']==Decimal('243.80')
    document=current(client,response.json()['order_id']);changed=body(document)
    changed['items'][0]['quantity']='0.25'
    changed['items'][0]['line_unit_price']=document['items'][0]['unit_price']
    response=client.put('/api/sales-orders',json=changed)
    assert response.status_code==200,response.text
    updated=current(client,document['order_id'])
    assert Decimal(str(updated['items'][0]['quantity']))==Decimal('0.25')
    assert Decimal(updated['amount'])==Decimal('2.88')

@pytest.mark.parametrize('unit,quantity',[('件','1.2'),('千克','0.0000001')])
def test_database_rejects_invalid_quantity_directly(service,customer,unit,quantity):
    saved=service.insert_table_row('orders',order_form(customer,unit='千克',quantity='1'))
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:
            conn.execute('UPDATE orders SET unit=%s,quantity=%s WHERE order_id=%s',(unit,quantity,saved['order_id']))
