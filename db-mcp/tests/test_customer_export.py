"""Customer CSV export uses the same authorization and filters as the register."""
import csv
import io
from uuid import uuid4

import psycopg
from test_user_management import create, session


def rows(response):
    assert response.status_code == 200, response.text
    assert response.content.startswith(b'\xef\xbb\xbf')
    assert response.headers['content-type'].startswith('text/csv')
    assert response.headers['cache-control'] == 'no-store'
    return list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'), newline='')))


def test_export_all_filtered_rows_not_current_page(client, service):
    marker = '客户导出-' + uuid4().hex
    for index in range(55):
        service.insert_table_row('customers', {'customer_name': marker + str(index), 'status': '合作客户'})
    excluded = service.insert_table_row('customers', {'customer_name': marker, 'status': '暂停合作'})
    params = {'keyword': marker, 'category': '合作客户'}
    first = client.get('/api/customers', params=params).json()
    second = client.get('/api/customers', params={**params, 'page': 2}).json()
    assert len(first['items']) == 50 and len(second['items']) == 5
    response = client.get('/api/customers/export', params={**params, 'page': 2, 'selected': excluded['customer_id']})
    exported = rows(response)
    assert len(exported) == 55
    assert [row['客户编号'] for row in exported] == [row['customer_code'] for row in first['items'] + second['items']]
    assert all(row['客户阶段'] == '合作客户' for row in exported)
    assert 'filename*=UTF-8' in response.headers['content-disposition']
    assert 'customer_id' not in exported[0] and 'version' not in exported[0]


def test_empty_export_has_only_headers(client):
    response = client.get('/api/customers/export', params={'keyword': uuid4().hex})
    assert rows(response) == []
    header = next(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))
    assert '客户编号' in header and '更新时间（北京时间）' in header


def test_csv_unicode_quotes_newlines_decimals_and_formula_safety(client, service):
    name = '中文,"企业"-' + uuid4().hex
    service.insert_table_row('customers', {'customer_name': name, 'contact_name': ' =1+1',
        'remark': '首行,含逗号\r\n次行"引号"', 'phone': '0012345', 'credit_limit': '123.40'})
    record, = rows(client.get('/api/customers/export', params={'keyword': name}))
    assert record['客户全称'] == name
    assert record['联系人姓名'] == "'=1+1"
    assert service.csv_cell(" =1+1") == "' =1+1"
    assert record['备注'] == '首行,含逗号\r\n次行"引号"'
    assert record['联系电话'] == '0012345'
    assert record['信用额度（元）'] == '123.40'
    assert record['年营业收入（元）'] == ''
    for text in ['=1+1', '+SUM(1,1)', '-1+2', '@SUM(1)', '\t=1', '\r=1', '\n=1']:
        assert service.csv_cell(text) == "'" + text


def test_keyword_is_literal_and_filters_cannot_inject_sql(client, service):
    marker = uuid4().hex
    name = marker + "_%' OR 1=1 --"
    service.insert_table_row('customers', {'customer_name': name})
    service.insert_table_row('customers', {'customer_name': marker + '-other'})
    assert len(rows(client.get('/api/customers/export', params={'keyword': name}))) == 1
    assert rows(client.get('/api/customers/export', params={'keyword': marker, 'category': "' OR 1=1 --"})) == []


def test_export_uses_one_snapshot(client, service, monkeypatch):
    marker = '快照-' + uuid4().hex
    original = service.insert_table_row('customers', {'customer_name': marker, 'owner_name': '导出前负责人'})
    encode = service.csv_cell
    changed = False
    def concurrent_update(value):
        nonlocal changed
        if not changed:
            changed = True
            service.update_table_row('customers', {'customer_id': original['customer_id']}, {'owner_name': '并发修改负责人'})
            service.insert_table_row('customers', {'customer_name': marker + '-并发新增'})
        return encode(value)
    monkeypatch.setattr(service, 'csv_cell', concurrent_update)
    record, = rows(client.get('/api/customers/export', params={'keyword': marker}))
    assert record['销售负责人'] == '导出前负责人'


def test_export_requires_login_and_allows_readonly_accounts(http, service):
    http.cookies.clear()
    assert http.get('/api/customers/export').status_code == 401
    viewer = create(service, role='viewer')
    session(http, service, viewer)
    rows(http.get('/api/customers/export', params={'keyword': uuid4().hex}))
    assert http.post('/api/customers', json={'customer_name': '只读账号禁止新增'}).status_code == 403


def test_export_db_failure_is_json_not_partial_csv(client, service, monkeypatch):
    def fail(_):
        raise psycopg.OperationalError('test-only')
    monkeypatch.setattr(service, 'customer_export', fail)
    response = client.get('/api/customers/export')
    assert response.status_code == 503
    assert '导出失败' in response.json()['error']
    assert 'content-disposition' not in response.headers


def test_column_filters_combine_across_pages_and_export(client, service):
    marker = '列筛选-' + uuid4().hex
    for index in range(52):
        service.insert_table_row('customers', {'customer_name': marker + str(index), 'status': '合作客户',
            'industry': '机械制造', 'contact_name': '李经理', 'phone': '13800001111', 'owner_name': 'Sales 张工'})
    for change in ({'industry': '食品行业'}, {'contact_name': '王经理', 'phone': '13900002222'},
                   {'owner_name': '其他负责人'}, {'status': '流失客户'}):
        service.insert_table_row('customers', {'customer_name': marker, 'status': '合作客户',
            'industry': '机械制造', 'contact_name': '李经理', 'phone': '13800001111', 'owner_name': 'Sales 张工', **change})
    params = {'keyword': marker, 'category': '合作客户', 'industry': '制造', 'contact': '李经理', 'owner': 'sales'}
    first = client.get('/api/customers', params=params).json()
    second = client.get('/api/customers', params={**params, 'page': 2}).json()
    assert first['total'] == 52 and len(first['items']) == 50 and len(second['items']) == 2
    exported = rows(client.get('/api/customers/export', params=params))
    assert [r['客户编号'] for r in exported] == [r['customer_code'] for r in first['items'] + second['items']]
    assert client.get('/api/customers', params={**params, 'contact': '1111'}).json()['total'] == 52


def test_column_empty_filters_and_single_column_clear(client, service):
    marker = '空列-' + uuid4().hex
    for value in (None, '  '):
        service.insert_table_row('customers', {'customer_name': marker, 'industry': value,
            'contact_name': value, 'phone': value, 'owner_name': value})
    service.insert_table_row('customers', {'customer_name': marker, 'contact_name': None, 'phone': '123', 'owner_name': '张工'})
    params = {'keyword': marker, 'industry_empty': '1', 'contact_empty': '1', 'owner_empty': '1'}
    assert client.get('/api/customers', params=params).json()['total'] == 2
    assert len(rows(client.get('/api/customers/export', params=params))) == 2
    assert client.get('/api/customers', params={'keyword': marker, 'industry_empty': '1'}).json()['total'] == 3
    assert client.get('/api/customers', params={'keyword': marker, 'contact': '123'}).json()['total'] == 1


def test_column_keywords_are_literal_and_bad_filters_match_export_errors(client, service):
    marker = uuid4().hex
    special = "_%' OR 1=1 --"
    service.insert_table_row('customers', {'customer_name': marker, 'industry': special,
        'contact_name': special, 'owner_name': special})
    service.insert_table_row('customers', {'customer_name': marker, 'industry': '普通行业', 'contact_name': '正常联系人', 'owner_name': '正常负责人'})
    for field in ('industry', 'contact', 'owner'):
        params = {'keyword': marker, field: special}
        assert client.get('/api/customers', params=params).json()['total'] == 1
        assert len(rows(client.get('/api/customers/export', params=params))) == 1
    for params in ({'industry_empty': 'bad'}, {'owner': '长' * 201}):
        result = client.get('/api/customers', params=params)
        exported = client.get('/api/customers/export', params=params)
        assert result.status_code == exported.status_code == 422
        assert result.json()['error'] == exported.json()['error']
