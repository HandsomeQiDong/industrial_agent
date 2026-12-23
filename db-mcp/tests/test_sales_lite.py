"""Light workbench writes use the same sessions, business tables and production rules."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest

from test_business_integrity import TODAY, action, create_quote, quote_version, read
from test_product_bom import enable
from test_products import linked_bom, linked_item, product
from test_production_plans import act
from test_sales_order_documents import body, current, form

LIGHT = {'X-Sales-Lite': '1'}
ORDERS = '/api/sales-orders'


def light_action(client, quote, name):
    return client.patch('/api/quotations', headers=LIGHT, json={
        'quotation_id': quote, 'version': quote_version(quote), 'action': name,
    })


def direct(customer, product, **changes):
    data = form(customer)
    line = linked_item(product, **changes)
    line['line_unit_price'] = line.pop('unit_price')
    line['due_date'] = data['items'][0]['due_date']
    data['items'] = [line]
    return data


@pytest.fixture
def policy(service):
    previous = read('SELECT auto_plan,require_bom,discount_limit FROM auth.sales_config')[0]

    def update(**values):
        with service.get_connection() as conn:
            conn.execute('UPDATE auth.sales_config SET auto_plan=%(auto_plan)s, '
                         'require_bom=%(require_bom)s, discount_limit=%(discount_limit)s', previous | values)
    try:
        yield update
    finally:
        update()


def test_credit_only_with_header(client, customer, service, product):
    with service.get_connection() as conn:
        conn.execute('UPDATE customers SET credit_limit=1 WHERE customer_id=%s', (customer['customer_id'],))
    data = direct(customer, product)
    assert client.post(ORDERS, json=data, headers=LIGHT).status_code == 201
    for headers in ({}, {'X-Sales-Lite': '0'}):
        blocked = client.post(ORDERS, json=data, headers=headers)
        assert blocked.status_code == 409 and '信用额度' in blocked.text

    q = create_quote(client, customer, items=[linked_item(product)])
    for name in ('publish', 'accept'):
        assert action(client, q, name).status_code == 200
    assert action(client, q, 'convert').status_code == 409
    assert light_action(client, q, 'convert').status_code == 200


def test_setting_ends_with_transaction(service):
    import sales_lite
    with service.get_connection() as conn:
        for end in (conn.commit, conn.rollback):
            sales_lite.configure(conn, True)
            query = "SELECT current_setting('app.sales_lite', true) AS flag"
            assert conn.execute(query).fetchone()['flag'] == '1'
            end()
            assert conn.execute(query).fetchone()['flag'] != '1'


def test_discount_and_production_rules(client, customer, product, policy):
    policy(discount_limit=10)
    data = direct(customer, product, discount_percent=20)
    assert client.post(ORDERS, json=data).status_code == 409
    assert client.post(ORDERS, json=data, headers=LIGHT).status_code == 201
    assert client.post(ORDERS, json=form(customer), headers=LIGHT).status_code == 409
    q = create_quote(client, customer, items=[linked_item(product, discount_percent=20)])
    assert light_action(client, q, 'publish').status_code == 200
    assert action(client, q, 'accept').status_code == 409
    assert light_action(client, q, 'accept').status_code == 200
    assert action(client, q, 'convert').status_code == 409
    policy(discount_limit=10, require_bom=True)
    for result in (light_action(client, q, 'convert'), client.post(ORDERS, json=data, headers=LIGHT)):
        assert result.status_code == 409 and 'BOM' in result.text
    enable(client, linked_bom(client, product))
    assert light_action(client, q, 'convert').status_code == 200
    data['items'][0]['line_unit_price'] = '80'
    rejected = client.post(ORDERS, json=data, headers=LIGHT)
    assert rejected.status_code == 409 and '调价' in rejected.text


@pytest.mark.parametrize('quoted', [False, True])
def test_edit_window_and_auto_plan(client, customer, product, service, policy, quoted):
    policy(auto_plan=True, require_bom=True)
    enable(client, linked_bom(client, product))
    if quoted:
        q = create_quote(client, customer, items=[linked_item(product)], payment_terms='月结')
        before = client.get('/api/quotes', params={'customer_id': customer['customer_id']}).json()['total']
        for name in ('publish', 'accept', 'convert'):
            result = light_action(client, q, name)
            assert result.status_code == 200, result.text
        assert client.get('/api/quotes', params={'customer_id': customer['customer_id']}).json()['total'] == before
    else:
        result = client.post(ORDERS, headers=LIGHT, json=direct(customer, product))
        assert result.status_code == 201, result.text
    oid = result.json()['order_id']

    def change(*, line=None, **fields):
        payload = body(current(client, oid))
        payload.update(fields)
        if line:
            payload['items'][0].update(line)
        return client.put(ORDERS, json=payload, headers=LIGHT)

    original = current(client, oid)
    assert original['status'] == '待排产'
    assert change(line={'status': '已取消'}).status_code == 409
    if quoted:
        for field, value in dict(quantity=8, line_unit_price='22', tax_percent=6,
                                 discount_percent=9, product_id=None, unit='套', product='替代产品').items():
            assert change(line={field: value}).status_code == 409
        for field in ('payment_terms', 'shipping_fee', 'owner_name'):
            assert change(**{field: '123'}).status_code == 409
        with pytest.raises(psycopg.errors.CheckViolation):
            with service.get_connection() as conn:
                conn.execute("UPDATE sales_order_headers SET payment_terms='预付' WHERE order_id=%s", (oid,))
    else:
        assert change(payment_terms='货到付款').status_code == 200
    updated = change(delivery_address='新仓库', line={'due_date': str(TODAY+timedelta(days=35))},
                     commitment_reason='客户变更')
    assert updated.status_code == 200, updated.text
    assert current(client, oid)['delivery_address'] == '新仓库'
    plan = read('SELECT plan_id FROM production_plans WHERE order_id=%s', (original['items'][0]['line_id'],))[0]
    assert act(client, str(plan['plan_id']), 'confirm').status_code == 200
    assert current(client, oid)['status'] == '已排产'
    assert change(delivery_address='另一地址').status_code == 409
    assert change(line={'due_date': str(TODAY+timedelta(days=36))}, commitment_reason='改期').status_code == 409
    assert change(remark='表头备注', line={'remark': '明细备注'}).status_code == 200
    assert current(client, oid)['items'][0]['remark'] == '明细备注'


def test_light_customer_preserves_other_fields(client, service):
    name = '轻销售' + uuid4().hex
    cid = client.post('/api/customers', headers=LIGHT, json={'customer_name': name}).json()['customer_id']
    with service.get_connection() as conn:
        conn.execute("UPDATE customers SET credit_limit=100,tax_id=%s,status='合作客户' WHERE customer_id=%s",
                     (name, cid))
    row = client.get('/api/customers', params={'selected': cid}).json()['selected']
    payload = dict(customer_id=cid, version=row['version'], customer_name=name, phone='12345678')
    assert client.put('/api/customers', headers=LIGHT, json=payload).status_code == 200
    saved = read('SELECT * FROM customers WHERE customer_id=%s', (cid,))[0]
    assert saved['phone'] == '12345678' and saved['status'] == '合作客户'
    assert saved['tax_id'] == name and saved['credit_limit'] == 100
    assert saved['owner_name'] == client.get('/api/auth/me').json()['username']
    follow = dict(op='follow', id=cid, note='核实交期', owner=saved['owner_name'], status='跟进中')
    assert client.post('/api/sales-flow', headers=LIGHT, json=follow).status_code == 200
    rows = client.get('/api/customers', params={'keyword': name, 'recent_followup': 1}).json()['items']
    assert rows[0]['recent_followup'] == follow['note']


@pytest.mark.parametrize('source,stage,can_change_terms,can_change_delivery', [
    (None, '待排产', True, True),
    ('Q1', '待排产', False, True),
    ('Q1', '已排产', False, False),
    (None, '生产中', False, False),
    (None, '待发运', False, False),
    ('Q1', '已发运', False, False),
    (None, '已签收', False, False),
    ('Q1', '已取消', False, False),
])
def test_guard_edit_fields(source, stage, can_change_terms, can_change_delivery):
    from sales_orders import Document
    import sales_lite

    data = form({'customer_id': str(uuid4())})
    for idx, row in enumerate(data['items']):
        row['line_id'] = str(idx)
    payload = Document.model_validate(data)
    header = dict(source_quotation_id=source, pricing_mode='standard', payment_terms=payload.payment_terms,
                  delivery_address=payload.delivery_address, shipping_fee=payload.shipping_fee)
    previous = {line.line_id: dict(line.model_dump(), customer_id=payload.customer_id, owner_name=payload.owner_name,
                                   order_date=payload.order_date) for line in payload.items}
    payload.remark = '客户已确认'
    payload.items[1].remark = '分箱'
    sales_lite.guard_edit(payload, header, previous, stage)
    for key, value, permitted in [('payment_terms', '月结', can_change_terms), ('items', payload.items[:1], can_change_terms),
                                   ('delivery_address', '新地址', can_change_delivery)]:
        edited = payload.model_copy(update={key: value})
        if permitted:
            sales_lite.guard_edit(edited, header, previous, stage)
        else:
            with pytest.raises(ValueError):
                sales_lite.guard_edit(edited, header, previous, stage)
    if not can_change_terms:
        payload.items[0].discount_percent = Decimal('20')
        with pytest.raises(ValueError):
            sales_lite.guard_edit(payload, header, previous, stage)


def test_guard_approval_is_separate_from_production(monkeypatch):
    import sales_flow
    import sales_lite
    from sales_orders import Line
    from types import SimpleNamespace
    from unittest.mock import Mock

    for flag in ('0', '1', 'true', None):
        request = SimpleNamespace(headers={'X-Sales-Lite': flag})
        assert sales_lite.enabled(request) == (flag == '1')
    conn = Mock()
    sales_lite.configure(conn, False)
    conn.execute.assert_not_called()
    sales_lite.configure(conn, True)
    conn.execute.assert_called_once_with("SELECT set_config('app.sales_lite','1',true)")
    review = dict(pending=True, unlinked=[], bom_blocked=False)
    monkeypatch.setattr(sales_flow, 'review', lambda *_: review)
    with pytest.raises(ValueError, match='审批'):
        sales_flow.guard_quote(conn, {})
    sales_flow.guard_quote(conn, {}, light=True)
    review['bom_blocked'] = True
    with pytest.raises(ValueError, match='BOM'):
        sales_flow.guard_quote(conn, {}, convert=True, light=True)
    review['unlinked'] = [1]
    with pytest.raises(ValueError, match='产品'):
        sales_flow.guard_quote(conn, {}, light=True)
    line = Line.model_validate(form({'customer_id': str(uuid4())})['items'][0])
    sales_lite.guard_fulfillment(line, None)
    line.status = '已取消'
    with pytest.raises(ValueError):
        sales_lite.guard_fulfillment(line, None)
