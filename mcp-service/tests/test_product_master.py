"""Category templates, canonical material identity and cross-entry usage rules."""
from uuid import uuid4
import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_business_integrity import read,create_quote
from test_products import linked_item
from test_user_management import create,session


@pytest.fixture
def administrator(http,service):
    session(http,service,create(service,'admin'))
    return http


def category(client,**changes):
    body={'name':'机械件-'+uuid4().hex[:10],'model_required':False,'reason':'建立通用产品分类',
          'attribute_schema':[{'key':'length','label':'长度','type':'number','required':True,'identity':True,'searchable':True,'min':'0','max':'1000','precision':2},
                              {'key':'grade','label':'等级','type':'enum','options':['A','B'],'searchable':True},
                              {'key':'checked','label':'已检验','type':'boolean','required':True}],**changes}
    response=client.post('/api/products/categories',json=body)
    assert response.status_code==200,response.text
    identifier=response.json()['category_id']
    return next(c for c in client.get('/api/products/options').json()['category_records'] if c['category_id']==identifier)


def product(client,cat,**changes):
    body={'product_name':'通用零件-'+uuid4().hex[:8],'category_id':cat['category_id'],'unit':'件','attributes':{'length':'12.50','grade':'A','checked':False},**changes}
    response=client.post('/api/products',json=body)
    assert response.status_code==201,response.text
    return client.get('/api/products',params={'selected':response.json()['product_id']}).json()['selected']


def test_category_authorization_history_cas_and_cycle(administrator,service):
    client=administrator;c=category(client)
    body={k:c[k] for k in ('category_id','version','parent_id','name','is_active','model_required','sort_order','attribute_schema')}
    assert client.put('/api/products/categories',json=body|{'parent_id':c['category_id'],'reason':'循环'}).status_code==409
    response=client.put('/api/products/categories',json=body|{'name':c['name']+'改','reason':'更名'})
    assert response.status_code==200,response.text
    assert client.put('/api/products/categories',json=body|{'reason':'旧版本'}).status_code==409
    history=client.get('/api/products/category-history',params={'category_id':c['category_id']}).json()
    assert [v['revision'] for v in history]==[2,1]
    session(client,service,create(service,'operator'))
    assert client.post('/api/products/categories',json={'name':'非法','reason':'无权限'}).status_code==403
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute("INSERT INTO product_categories(name) VALUES('绕过管理员')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute('UPDATE product_category_versions SET reason=%s WHERE category_id=%s',('改写历史',c['category_id']))


@pytest.mark.parametrize('attributes',[{}, {'length':'-1','checked':False},{'length':'12.123','checked':False},{'length':'12','checked':'false'},{'length':'12','checked':False,'grade':'Z'},{'length':'12','checked':False,'unknown':'x'}])
def test_typed_attributes_same_rules_http_mcp_sql(administrator,service,attributes):
    c=category(administrator)
    body={'product_name':'非法属性','category_id':c['category_id'],'unit':'件','attributes':attributes}
    assert administrator.post('/api/products',json=body).status_code==409
    with pytest.raises(ValueError):service.insert_table_row('products',body)
    with pytest.raises(psycopg.errors.CheckViolation):
        with service.get_connection() as conn:conn.execute('INSERT INTO products(product_name,category_id,unit,attributes) VALUES(%s,%s,%s,%s)',('非法SQL',c['category_id'],'件',Jsonb(attributes)))


def test_template_freeze_explicit_upgrade_and_snapshot(administrator,service,customer):
    c=category(administrator);p=product(administrator,c)
    assert p['attributes']['length']=='12.5' and p['attributes']['checked'] is False
    quote=create_quote(administrator,customer,items=[linked_item(p)])
    body={k:c[k] for k in ('category_id','version','parent_id','name','is_active','model_required','sort_order','attribute_schema')}
    body['attribute_schema']=[*body['attribute_schema'],{'key':'coating','label':'涂层','type':'text','required':True}]
    assert administrator.put('/api/products/categories',json=body|{'reason':'增加涂层'}).status_code==200
    current=administrator.get('/api/products',params={'selected':p['product_id']}).json()['selected']
    assert current['template_revision']==1 and 'coating' not in {field['key'] for field in current['attribute_schema']}
    service.update_table_row('products',{'product_id':p['product_id']},{'remark':'不强制升级','change_reason':'补充备注'})
    with pytest.raises(ValueError,match='涂层'):service.update_table_row('products',{'product_id':p['product_id']},{'template_revision':2,'change_reason':'应用新模板'})
    service.update_table_row('products',{'product_id':p['product_id']},{'template_revision':2,'attributes':p['attributes']|{'coating':'喷涂'},'change_reason':'应用新模板'})
    snapshot=read('SELECT product_snapshot FROM quotation_items WHERE quotation_id=%s',(quote,))[0]['product_snapshot']
    assert snapshot['template_revision']==1 and 'coating' not in snapshot['attributes']
    with pytest.raises(ValueError,match='关键规格'):service.update_table_row('products',{'product_id':p['product_id']},{'attributes':p['attributes']|{'length':'99','coating':'喷涂'},'change_reason':'改规格'})


def test_stock_extension_identity_purposes_and_effective_status(administrator,service):
    c=category(administrator);p=product(administrator,c,can_sell=False,can_purchase=True,can_manufacture=False,can_stock=True,stock_category='原材料')
    item=p['inventory'];assert item['product_id']==p['product_id'] and item['item_code']==p['product_code']
    assert read('SELECT count(*) AS n FROM inventory_ledger WHERE item_id=%s',(item['item_id'],))[0]['n']==0
    service.update_table_row('products',{'product_id':p['product_id']},{'product_name':'材料主档更名','change_reason':'统一名称'})
    assert read('SELECT item_name FROM inventory_items WHERE item_id=%s',(item['item_id'],))[0]['item_name']=='材料主档更名'
    service.update_table_row('products',{'product_id':p['product_id']},{'is_active':False,'change_reason':'停用'})
    assert administrator.get('/api/inventory/items',params={'selected':item['item_id']}).json()['selected']['is_active'] is False
    service.update_table_row('products',{'product_id':p['product_id']},{'is_active':True,'change_reason':'启用'})
    service.delete_table_row('products',{'product_id':p['product_id']},confirm=True)
    assert not read('SELECT 1 FROM inventory_items WHERE item_id=%s',(item['item_id'],))


def test_legacy_inventory_creates_canonical_product(administrator):
    response=administrator.post('/api/inventory/items',json={'item_name':'铸件-'+uuid4().hex,'category':'原材料','unit':'件'})
    assert response.status_code==201,response.text
    row=response.json();p=administrator.get('/api/products',params={'selected':row['product_id']}).json()['selected']
    assert p['can_stock'] and p['can_purchase'] and not p['can_sell'] and p['inventory']['item_id']==row['item_id']


def test_usage_blocks_new_quote_and_bom(administrator,service,customer):
    from test_product_bom import form as bom_form
    c=category(administrator);p=product(administrator,c,can_sell=False,can_manufacture=False)
    from test_business_integrity import quote_form
    assert administrator.post('/api/quotations',json=quote_form(customer,items=[linked_item(p)])).status_code==409
    response=administrator.post('/api/boms',json=bom_form(product_id=p['product_id'],product_code=p['product_code'],product_name=p['product_name'],product_model=p['product_model'],unit=p['unit']))
    assert response.status_code==409,response.text
    with pytest.raises(ValueError,match='销售用途'):
        service.insert_table_row('quotation_items',{'quotation_id':str(uuid4()),**linked_item(p),'line_number':1})


def test_attribute_search_export_and_non_valve_fields(administrator):
    c=category(administrator);p=product(administrator,c,attributes={'length':'765.43','checked':False,'grade':'B'})
    data=administrator.get('/api/products',params={'keyword':'765.43','category_id':c['category_id']}).json()
    assert p['product_id'] in [r['product_id'] for r in data['items']]
    response=administrator.get('/api/products/export',params={'keyword':p['product_code']})
    assert response.status_code==200 and '长度：765.43' in response.content.decode('utf-8-sig')


def test_hierarchy_filter_matches_export_and_rejects_bad_identifier(administrator):
    parent=category(administrator,attribute_schema=[])
    child=category(administrator,parent_id=parent['category_id'])
    p=product(administrator,child)
    params={'category_id':parent['category_id'],'keyword':p['product_code']}
    result=administrator.get('/api/products',params=params)
    assert result.status_code==200,result.text
    assert result.json()['total']==1
    assert p['product_code'] in administrator.get('/api/products/export',params=params).content.decode('utf-8-sig')
    assert administrator.get('/api/products',params={'category_id':"' OR 1=1 --"}).status_code==422
    assert administrator.get('/api/products/export',params={'category_id':'invalid'}).status_code==422


def test_dates_conditional_required_and_legacy_conflicts(administrator,service):
    c=category(administrator,attribute_schema=[{'key':'certified','label':'认证','type':'boolean'},
        {'key':'cert_date','label':'认证日期','type':'date','required_when':{'key':'certified','equals':True}},
        {'key':'note','label':'短说明','type':'text','max_length':5}])
    for attrs in ({'certified':True},{'cert_date':'2026-02-30'},{'note':'123456'}):
        assert administrator.post('/api/products',json={'product_name':'属性校验','category_id':c['category_id'],'unit':'件','attributes':attrs}).status_code==409
    product(administrator,c,attributes={'certified':True,'cert_date':'2026-12-13','note':'已认证'})
    from test_products import form
    with pytest.raises(ValueError,match='不一致'):service.insert_table_row('products',form(dn='DN50',attributes={'dn':'DN80'}))


def test_numeric_conditions_compare_decimal_values(administrator,service):
    c=category(administrator,attribute_schema=[{'key':'length','label':'长度','type':'number'},
        {'key':'note','label':'说明','type':'text','required_when':{'key':'length','equals':'12.500'}}])
    for value in ('12.5','12.50',12.5):
        assert administrator.post('/api/products',json={'product_name':'条件属性','category_id':c['category_id'],'unit':'件','attributes':{'length':value}}).status_code==409
    p=product(administrator,c,attributes={'length':'12.500','note':'需填写'})
    with pytest.raises(ValueError,match='说明'):service.update_table_row('products',{'product_id':p['product_id']},{'attributes':{'length':p['attributes']['length']},'change_reason':'移除条件必填'})
