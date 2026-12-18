"""Automatic, immutable document numbers across HTTP, MCP and SQL clients."""
from concurrent.futures import ThreadPoolExecutor
import re
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from test_business_integrity import service, read, order_form, create_quote, action, TODAY
from test_product_bom import create as create_bom, current as bom_current, enable
from test_production_plans import planning, create as create_plan, current as plan_current
from test_production_execution import execution, wo, current as work_current


def test_customer_http_edit_and_reject_manual_number(client):
    response = client.post('/api/customers', json={'customer_name': '自动编号客户'})
    assert response.status_code == 201, response.text
    identifier = response.json()['customer_id']
    row = service.query_table('customers', {'customer_id': identifier})['data'][0]
    assert re.fullmatch(TODAY.strftime('%Y%m%d') + r'-\d{6,}', row['customer_code'])
    version = read('SELECT xmin::text AS v FROM customers WHERE customer_id=%s', (identifier,))[0]['v']
    saved = client.put('/api/customers', json={'customer_id': identifier, 'version': version,
                                              'customer_name': '改名后客户'})
    assert saved.status_code == 200, saved.text
    assert service.query_table('customers', {'customer_id': identifier})['data'][0]['customer_code'] == row['customer_code']
    assert client.post('/api/customers', json={'customer_code': 'MANUAL', 'customer_name': '禁止手填'}).status_code == 422
    version = read('SELECT xmin::text AS v FROM customers WHERE customer_id=%s', (identifier,))[0]['v']
    rejected = client.put('/api/customers', json={'customer_id': identifier, 'version': version,
        'customer_code': 'MANUAL', 'customer_name': '改名后客户'})
    assert rejected.status_code == 409 and '不可修改' in rejected.json()['error']


def test_customer_parallel_allocations_and_tax_id_stays_editable():
    def create(_):
        return service.insert_table_row('customers', {'customer_name': '并发客户-' + uuid4().hex})
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(create, range(24)))
    assert len({row['customer_code'] for row in rows}) == 24
    first = rows[0]
    service.update_table_row('customers', {'customer_id': first['customer_id']}, {'tax_id': uuid4().hex})
    assert service.query_table('customers', {'customer_id': first['customer_id']})['data'][0]['customer_code'] == first['customer_code']


def test_order_rejects_manual_new_number(client, customer):
    response = client.post('/api/orders', json=order_form(customer, order_id='MANUAL'))
    assert response.status_code == 422
    with pytest.raises(ValueError):
        service.insert_table_row('orders', order_form(customer, order_id='MANUAL'))


def test_all_six_numbers_are_generated_and_immutable(client, customer, execution):
    quote_id = create_quote(client, customer)
    bom_id = create_bom(client)
    work_id = wo(client, execution)
    rows = [
        ('customers', 'customer_id', customer, 'customer_code', r'\d{8}-\d{6,}'),
        ('orders', 'order_id', service.query_table('orders', {'order_id': execution['order_id']})['data'][0], 'order_id', r'\d{8}-\d{6,}'),
        ('quotations', 'quotation_id', service.query_table('quotations', {'quotation_id': quote_id})['data'][0], 'quotation_number', r'QUO-[A-F0-9]{16}'),
        ('product_boms', 'bom_id', bom_current(bom_id), 'bom_code', r'BOM-\d+'),
        ('production_plans', 'plan_id', plan_current(execution['plan_id']), 'plan_number', r'PP-\d{8}-\d{6,}'),
        ('production_work_orders', 'work_order_id', work_current(work_id), 'work_order_number', r'WO-\d{8}-\d{6,}'),
    ]
    for table, key, row, field, pattern in rows:
        assert re.fullmatch(pattern, row[field]), (table, row[field])
        locator = {key: str(row[key])}
        metadata = next(c for c in service.describe_table(table)['columns'] if c['name'] == field)
        assert metadata['system_generated'] and metadata['readonly_after_create']
        with pytest.raises(ValueError, match='自动生成'):
            service.insert_table_row(table, {field: 'MANUAL'})
        with pytest.raises(ValueError, match='不可修改'):
            service.update_table_row(table, locator, {field: 'MANUAL'})
        with pytest.raises(psycopg.errors.CheckViolation, match='不可修改'):
            with service.get_connection() as conn:
                conn.execute(sql.SQL('UPDATE {} SET {}=%s WHERE {}=%s').format(
                    sql.Identifier(table), sql.Identifier(field), sql.Identifier(key)), ('MANUAL', str(row[key])))
        # The allocation trigger must run before NOT NULL and other business checks.
        with pytest.raises(psycopg.errors.CheckViolation, match='自动生成'):
            with service.get_connection() as conn:
                conn.execute(sql.SQL('INSERT INTO {} ({}) VALUES (%s)').format(
                    sql.Identifier(table), sql.Identifier(field)), ('MANUAL',))
        assert service.query_table(table, locator)['data'][0][field] == row[field]


def test_quote_revision_retains_number(client, customer):
    identifier = create_quote(client, customer)
    original = service.query_table('quotations', {'quotation_id': identifier})['data'][0]
    assert action(client, identifier, 'publish').status_code == 200
    revision = action(client, identifier, 'revise', revision_reason='修订不重新编号')
    assert revision.status_code == 200, revision.text
    current = service.query_table('quotations', {'quotation_id': revision.json()['quotation_id']})['data'][0]
    assert current['quotation_number'] == original['quotation_number'] and current['revision'] == 2
