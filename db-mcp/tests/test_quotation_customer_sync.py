"""Integration coverage for the existing isolated DB suite; never target ECS."""
import pytest
from test_business_integrity import create_quote, action


@pytest.mark.parametrize('converted', [False, True])
def test_existing_quote_reads_current_customer_without_rewriting_document(client, customer, service, converted):
    identifier = create_quote(client, customer)
    if converted:
        for name in ('publish', 'accept', 'convert'):
            response = action(client, identifier, name)
            assert response.status_code == 200, response.text
    before = client.get('/api/quotations', params={'selected': identifier}).json()['selected']
    with service.get_connection() as conn:
        conn.execute("UPDATE public.customers SET customer_name=%s,contact_name=%s,phone=%s,email=%s,address=%s WHERE customer_id=%s",
                     ('同步客户-'+identifier, '最新联系人', '13800000000', 'latest@example.test', '最新地址', customer['customer_id']))
    response = client.get('/api/quotations', params={'selected': identifier})
    assert response.status_code == 200, response.text
    after = response.json()['selected']
    assert after['customer_current']['phone'] == '13800000000'
    assert after['customer_current']['contact_name'] == '最新联系人'
    assert after['customer_current']['email'] == 'latest@example.test'
    assert after['customer_current']['address'] == '最新地址'
    for field in ('version', 'status', 'converted_at', 'customer_snapshot', 'items', 'grand_total', 'payment_terms', 'delivery_address'):
        assert after[field] == before[field], field
    rows = client.get('/api/quotations', params={'keyword': '同步客户-'+identifier}).json()['items']
    assert any(row['quotation_id'] == identifier and row['customer_current']['phone'] == '13800000000' for row in rows)
    # Clearing a current field is a real update, not a request to restore history.
    with service.get_connection() as conn:
        conn.execute('UPDATE public.customers SET phone=NULL,email=%s WHERE customer_id=%s', ('', customer['customer_id']))
    cleared = client.get('/api/quotations', params={'selected': identifier}).json()['selected']
    assert cleared['customer_current']['phone'] is None
    assert cleared['customer_current']['email'] == ''
    assert cleared['customer_snapshot'] == before['customer_snapshot']
