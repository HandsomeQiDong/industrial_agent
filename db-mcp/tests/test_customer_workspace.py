"""Customer list state and real linked-business counts, against isolated PostgreSQL."""
from uuid import uuid4
import pytest
from test_business_integrity import create_quote
from test_sales_order_documents import form

def test_customer_related_counts_are_per_customer(client,customer,service):
    other=service.insert_table_row('customers',{'customer_name':'另一客户-'+uuid4().hex[:8]})
    create_quote(client,customer);create_quote(client,other)
    response=client.post('/api/sales-orders',json=form(customer))
    assert response.status_code==201,response.text
    response=client.get('/api/customers',params={'selected':customer['customer_id']})
    assert response.status_code==200,response.text
    result=response.json()['selected']
    assert result['quotation_count']==1 and result['order_count']==1
    result=client.get('/api/customers',params={'selected':other['customer_id']}).json()['selected']
    assert result['quotation_count']==1 and result['order_count']==0

def test_customer_paging_and_sorting_are_stable(client,service):
    prefix='客户排序-'+uuid4().hex[:8]
    for index in range(23):service.insert_table_row('customers',{'customer_name':f'{prefix}-{index:02d}'})
    first=client.get('/api/customers',params={'keyword':prefix,'page_size':20,'sort':'name_asc'}).json()
    second=client.get('/api/customers',params={'keyword':prefix,'page_size':20,'sort':'name_asc','page':2}).json()
    assert first['total']==23 and len(first['items'])==20 and second['page']==2
    assert [row['customer_name'] for row in second['items']]==[f'{prefix}-{index:02d}' for index in range(20,23)]
    descending=client.get('/api/customers',params={'keyword':prefix,'page_size':20,'sort':'name_desc'}).json()
    assert descending['items'][0]['customer_name']==prefix+'-22'
    clamped=client.get('/api/customers',params={'keyword':prefix,'page_size':20,'page':99}).json()
    assert clamped['page']==2

@pytest.mark.parametrize('params',[{'sort':'c.customer_name; DROP TABLE customers'},{'page_size':50000},{'page_size':'bad'},{'page_size':0}])
def test_customer_list_options_are_validated(client,params):
    assert client.get('/api/customers',params=params).status_code==422


def test_customer_export_keeps_selected_name_sort(client,service):
    import csv,io
    prefix='排序导出-'+uuid4().hex[:8]
    for suffix in ('C','A','B'):
        service.insert_table_row('customers',{'customer_name':prefix+suffix})
    response=client.get('/api/customers/export',params={'keyword':prefix,'sort':'name_asc'})
    assert response.status_code==200,response.text
    rows=list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
    assert [row['客户全称'] for row in rows]==[prefix+suffix for suffix in ('A','B','C')]
