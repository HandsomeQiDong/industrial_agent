"""Run against an isolated, migrated PostgreSQL database ending in `_test`.

TEST_DATABASE_URL must point to localhost; never load production credentials here.
"""
import importlib.util
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from starlette.testclient import TestClient

DSN = os.environ.get('TEST_DATABASE_URL')
if not DSN:
    pytest.skip('Set TEST_DATABASE_URL to an isolated migrated test database', allow_module_level=True)
config = psycopg.conninfo.conninfo_to_dict(DSN)
if config.get('host') not in ('localhost', '127.0.0.1') or not config.get('dbname', '').endswith('_test'):
    raise RuntimeError('Refusing to run write tests outside a localhost *_test database')
os.environ.setdefault('DB_PASSWORD', 'test-only')
spec = importlib.util.spec_from_file_location('business_server', Path(__file__).parents[1] / 'server.py')
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)
service.DB_CONFIG = {**config, 'row_factory': dict_row}
TODAY = datetime.now(service.BUSINESS_TZ).date()


def read(query, params=()):
    with service.get_connection() as conn:
        return conn.execute(query, params).fetchall()


@pytest.fixture
def customer():
    return service.insert_table_row('customers', {'customer_code': 'C-' + uuid4().hex,
        'customer_name': '原始客户-' + uuid4().hex[:8]})


@pytest.fixture(scope='session')
def http():
    with TestClient(service.create_app()) as client:
        yield client


@pytest.fixture
def client(http):
    token, csrf, name = uuid4().hex, uuid4().hex, 'user-' + uuid4().hex
    with service.get_connection() as conn:
        user = conn.execute('INSERT INTO auth.users(username,password_hash) VALUES(%s,%s) RETURNING user_id',
                            (name, service.password_hash('test-password'))).fetchone()
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",
                     (service.token_hash(token), user['user_id'], csrf))
    http.cookies.set('delivery_session', token)
    http.headers['X-CSRF-Token'] = csrf
    return http


def order_form(customer, **changes):
    return {'order_id': 'TEST-' + uuid4().hex, 'customer_id': customer['customer_id'],
            'product': '测试球阀', 'quantity': 3, 'unit_price': '12.3456',
            'order_date': TODAY.isoformat(), 'due_date': (TODAY + timedelta(days=30)).isoformat(), **changes}


def quote_form(customer, **changes):
    return {'title': '测试报价', 'customer_id': customer['customer_id'], 'seller_name': '测试企业',
            'owner_name': '测试销售', 'quote_date': TODAY.isoformat(),
            'valid_until': (TODAY + timedelta(days=30)).isoformat(),
            'delivery_date': (TODAY + timedelta(days=30)).isoformat(),
            'items': [{'product': '球阀', 'quantity': 3, 'unit_price': '12.3456', 'tax_percent': '13'},
                      {'product': '蝶阀', 'quantity': 2, 'unit_price': '20', 'discount_percent': '5'}], **changes}


def quote_version(identifier):
    return read('SELECT xmin::text AS version FROM public.quotations WHERE quotation_id=%s', (identifier,))[0]['version']


def create_quote(client, customer, **changes):
    result = client.post('/api/quotations', json=quote_form(customer, **changes))
    assert result.status_code == 201, result.text
    return result.json()['quotation_id']


def action(client, identifier, name, **fields):
    return client.patch('/api/quotations', json={'quotation_id': identifier, 'version': quote_version(identifier),
                                              'action': name, **fields})


@pytest.mark.parametrize('changes', [
    {'status': '任意状态'}, {'status': '已交付'}, {'actual_delivery_date': TODAY.isoformat()},
    {'due_date': (TODAY - timedelta(days=1)).isoformat()}, {'quantity': 1.5},
])
def test_http_and_mcp_reject_same_invalid_order(client, customer, changes):
    body = order_form(customer, **changes)
    assert client.post('/api/orders', json=body).status_code == 422
    with pytest.raises(ValueError):
        service.insert_table_row('orders', body)
    assert not read('SELECT 1 FROM public.orders WHERE order_id=%s', (body['order_id'],))


def test_customer_link_required_and_snapshot_stays_historical(client, customer):
    body = order_form(customer)
    body.pop('customer_id')
    assert client.post('/api/orders', json=body).status_code == 409
    with pytest.raises(ValueError, match='客户档案'):
        service.insert_table_row('orders', body)
    body['customer_id'] = customer['customer_id']
    result = client.post('/api/orders', json=body)
    assert result.status_code == 201, result.text
    service.update_table_row('customers', {'customer_id': customer['customer_id']}, {'customer_name': '客户新名称'})
    order = service.query_table('orders', {'order_id': body['order_id']})['data'][0]
    assert order['customer'] == customer['customer_name']
    assert order['customer_snapshot']['customer_name'] == customer['customer_name']
    listing = client.get('/api/orders', params={'customer': customer['customer_id']}).json()
    assert any(row['order_id'] == body['order_id'] for row in listing['items'])
    summary = client.get('/api/orders/pending-summary').json()
    assert datetime.fromisoformat(summary['as_of']).utcoffset() == timedelta(hours=8)
    with pytest.raises(ValueError):
        service.update_table_row('orders', {'order_id': body['order_id']}, {'customer_id': None})


def test_delivery_reopen_and_database_guard(customer):
    body = order_form(customer, status='已交付', actual_delivery_date=TODAY.isoformat())
    service.insert_table_row('orders', body)
    with pytest.raises(ValueError, match='恢复为待生产'):
        service.update_table_row('orders', {'order_id': body['order_id']}, {'status': '生产中', 'actual_delivery_date': None})
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:
            conn.execute('UPDATE public.orders SET actual_delivery_date=NULL WHERE order_id=%s', (body['order_id'],))
    service.update_table_row('orders', {'order_id': body['order_id']}, {'status': '待生产', 'actual_delivery_date': None})
    service.update_table_row('orders', {'order_id': body['order_id']}, {'status': '生产中'})


def test_formal_quote_frozen_through_all_entries(client, customer):
    identifier = create_quote(client, customer)
    assert action(client, identifier, 'publish').status_code == 200
    item = read('SELECT item_id FROM public.quotation_items WHERE quotation_id=%s', (identifier,))[0]
    with pytest.raises(ValueError, match='冻结'):
        service.update_table_row('quotations', {'quotation_id': identifier}, {'title': '绕过冻结'})
    with pytest.raises(ValueError):
        service.update_table_row('quotations', {'quotation_id': identifier}, {'feedback': '绕过状态流程'})
    with pytest.raises(ValueError, match='冻结|原子转单'):
        service.update_table_row('quotation_items', {'item_id': str(item['item_id'])}, {'quantity': 100})
    with pytest.raises(ValueError):
        service.delete_table_row('quotations', {'quotation_id': identifier}, confirm=True)
    with pytest.raises(ValueError):
        service.delete_table_row('quotation_items', {'item_id': str(item['item_id'])}, confirm=True)
    body = {**quote_form(customer), 'quotation_id': identifier, 'version': quote_version(identifier)}
    assert client.put('/api/quotations', json=body).status_code == 409


def test_conversion_atomic_and_preserves_snapshot(client, customer):
    identifier = create_quote(client, customer)
    assert action(client, identifier, 'publish').status_code == 200
    assert action(client, identifier, 'accept').status_code == 200
    service.update_table_row('customers', {'customer_id': customer['customer_id']}, {'customer_name': '转单前已改名'})
    item = read('SELECT * FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number', (identifier,))[0]
    # A generic single-row call cannot forge a half-completed multi-row conversion.
    with pytest.raises(ValueError, match='同一事务'):
        service.insert_table_row('orders', order_form(customer, source_quotation_item_id=str(item['item_id'])))
    with pytest.raises(ValueError, match='同一事务'):
        service.update_table_row('quotations', {'quotation_id': identifier}, {'converted_at': '2030-01-01T00:00:00Z'})
    converted = action(client, identifier, 'convert')
    assert converted.status_code == 200, converted.text
    orders = read('SELECT * FROM public.orders WHERE source_quotation_item_id IN (SELECT item_id FROM public.quotation_items WHERE quotation_id=%s)', (identifier,))
    assert len(orders) == 2
    assert all(re.fullmatch(r'\d{8}-\d{6,}', row['order_id']) for row in orders)
    assert all(str(row['customer_id']) == customer['customer_id'] and row['customer'] == customer['customer_name'] for row in orders)
    assert all(row['owner_name'] == '测试销售' for row in orders)
    assert {str(row['amount']) for row in orders} == {'37.04', '38.00'}
    assert action(client, identifier, 'convert').status_code == 409
    assert len(read('SELECT 1 FROM public.orders WHERE source_quotation_item_id IN (SELECT item_id FROM public.quotation_items WHERE quotation_id=%s)', (identifier,))) == 2
    with pytest.raises(ValueError):
        service.update_table_row('orders', {'order_id': orders[0]['order_id']}, {'customer': '篡改历史名称'})


def test_draft_item_edit_invalidates_header_version(client, customer):
    identifier = create_quote(client, customer)
    version = quote_version(identifier)
    item = read('SELECT item_id FROM public.quotation_items WHERE quotation_id=%s', (identifier,))[0]
    service.update_table_row('quotation_items', {'item_id': str(item['item_id'])}, {'quantity': 9})
    assert quote_version(identifier) != version
    body = {**quote_form(customer), 'quotation_id': identifier, 'version': version}
    assert client.put('/api/quotations', json=body).status_code == 409


def test_revision_and_illegal_lifecycle(client, customer):
    identifier = create_quote(client, customer)
    with pytest.raises(ValueError):
        service.update_table_row('quotations', {'quotation_id': identifier}, {'status': '已接受'})
    assert action(client, identifier, 'publish').status_code == 200
    with pytest.raises(ValueError):
        service.update_table_row('quotations', {'quotation_id': identifier}, {'status': '已修订'})
    result = action(client, identifier, 'revise', revision_reason='客户调整规格')
    assert result.status_code == 200, result.text
    revised = result.json()['quotation_id']
    assert read('SELECT status FROM public.quotations WHERE quotation_id=%s', (identifier,))[0]['status'] == '已修订'
    assert read('SELECT status,revision FROM public.quotations WHERE quotation_id=%s', (revised,))[0] == {'status': '草稿', 'revision': 2}
    assert len(read('SELECT 1 FROM public.quotation_items WHERE quotation_id=%s', (revised,))) == 2


def test_empty_and_expired_quotes_cannot_publish(client, customer):
    old = (TODAY - timedelta(days=3)).isoformat()
    identifier = create_quote(client, customer, quote_date=old, valid_until=(TODAY-timedelta(days=1)).isoformat())
    assert action(client, identifier, 'publish').status_code == 409
    empty = {key: value for key, value in quote_form(customer).items() if key != 'items'}
    empty.update(quotation_number='EMPTY-'+uuid4().hex, quotation_id=str(uuid4()))
    service.insert_table_row('quotations', empty)
    with pytest.raises(ValueError):
        service.update_table_row('quotations', {'quotation_id': empty['quotation_id']}, {'status': '已报价'})


def test_http_keeps_auth_and_csrf(client, customer):
    body = order_form(customer)
    del client.headers['X-CSRF-Token']
    assert client.post('/api/orders', json=body).status_code == 403
    client.cookies.clear()
    assert client.get('/api/orders').status_code == 401


def test_item_limit_shared_with_mcp(client, customer):
    body = quote_form(customer)
    body['items'] = [body['items'][0]] * 101
    assert client.post('/api/quotations', json=body).status_code == 422
    identifier = create_quote(client, customer)
    with service.get_connection() as conn:
        conn.execute("INSERT INTO public.quotation_items(quotation_id,line_number,product,quantity,unit_price) SELECT %s,n,'产品',1,1 FROM generate_series(3,100) n", (identifier,))
    with pytest.raises(ValueError, match='100'):
        service.insert_table_row('quotation_items', {'quotation_id': identifier, 'line_number': 101,
                                                    'product': '产品', 'quantity': 1, 'unit_price': '1'})


def test_auto_number_http_mcp_and_edit(client, customer):
    body = order_form(customer)
    body.pop('order_id')
    result = client.post('/api/orders', json=body)
    assert result.status_code == 201, result.text
    identifier = result.json()['order_id']
    prefix = TODAY.strftime('%Y%m%d') + '-'
    assert re.fullmatch(re.escape(prefix) + r'\d{6,}', identifier)
    first = service.query_table('orders', {'order_id': identifier})['data'][0]
    edited = client.put('/api/orders', json={**body, 'customer': first['customer'], 'order_id': identifier,
        'version': read('SELECT xmin::text AS version FROM public.orders WHERE order_id=%s', (identifier,))[0]['version'], 'quantity': 4})
    assert edited.status_code == 200, edited.text
    assert edited.json()['order_id'] == identifier
    generated = [service.insert_table_row('orders', body)['order_id'] for _ in range(10)]
    assert len(set([identifier, *generated])) == 11
    assert all(re.fullmatch(re.escape(prefix) + r'\d{6,}', value) for value in generated)
    assert first['customer_id'] == customer['customer_id']
