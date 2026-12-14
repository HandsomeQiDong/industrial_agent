"""Product column filters share parameterized predicates with CSV export."""
import csv
import io
from uuid import uuid4
import pytest
from test_products import form

@pytest.fixture
def catalog(service):
    prefix='列筛选-'+uuid4().hex
    rows=[]
    for model,unit in [('DN50','台'),('DN80','件'),('AB%_50','件'),('dn50-X','台')]:
        rows.append(service.insert_table_row('products',form(product_name=prefix,product_model=model,unit=unit)))
    return prefix,rows

@pytest.mark.parametrize('filters,indexes',[
    ({'model':'DN50'},[0,3]),({'model':' dn50 '},[0,3]),({'unit':'件'},[1,2]),
    ({'model':'50','unit':'件'},[2]),({'model':'%_'},[2]),({'model':"' OR 1=1 --"},[]),
    ({'unit':"件' OR 1=1 --"},[]),({'model':'  '},[0,1,2,3]),({'model':'不存在'},[])])
def test_list_and_export_use_same_column_filters(client,catalog,filters,indexes):
    prefix,rows=catalog;params={'keyword':prefix,**filters}
    response=client.get('/api/products',params=params)
    assert response.status_code==200,response.text
    expected={str(rows[i]['product_id']) for i in indexes}
    assert response.json()['total']==len(expected)
    assert {r['product_id'] for r in response.json()['items']}==expected
    exported=client.get('/api/products/export',params={**params,'page':2})
    assert exported.status_code==200,exported.text
    result=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    assert {r['产品编号'] for r in result}=={rows[i]['product_code'] for i in indexes}

def test_combination_preserves_existing_conditions_and_selected_detail(client,catalog):
    prefix,rows=catalog
    params={'keyword':prefix,'model':'DN','unit':'台','kind':'标准品','active':'1','selected':str(rows[1]['product_id'])}
    response=client.get('/api/products',params=params)
    assert response.status_code==200,response.text
    assert {r['product_id'] for r in response.json()['items']}=={str(rows[i]['product_id']) for i in [0,3]}
    assert response.json()['selected']['product_id']==str(rows[1]['product_id'])

def test_export_includes_all_matching_rows_beyond_first_page(client,service):
    prefix='跨页列筛选-'+uuid4().hex
    expected=set()
    for _ in range(55):
        expected.add(service.insert_table_row('products',form(product_name=prefix,product_model='DN50',unit='件'))['product_code'])
    params={'keyword':prefix,'model':'dn50','unit':'件'}
    response=client.get('/api/products',params=params)
    assert response.status_code==200 and response.json()['total']==55
    assert len(response.json()['items'])==50
    exported=client.get('/api/products/export',params={**params,'page':2})
    assert exported.status_code==200
    rows=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    assert {r['产品编号'] for r in rows}==expected
