"""Taxonomy, combined schemas, pending history and atomic reclassification."""
from uuid import uuid4
import psycopg
import pytest
from test_product_master import administrator
from test_business_integrity import read,create_quote
from test_products import linked_item,linked_bom


def options(client):return client.get('/api/products/options').json()
def preset(client,key):return next(row for row in options(client)['category_records'] if row['system_key']==key)
def category(client,**values):
    response=client.post('/api/products/categories',json={'name':'分类验收-'+uuid4().hex[:8],'reason':'分类测试','model_required':False,**values})
    assert response.status_code==200,response.text
    return next(row for row in options(client)['category_records'] if row['category_id']==response.json()['category_id'])
def edit_category(client,row,**changes):
    fields=('category_id','version','name','parent_id','sort_order','is_active','model_required','is_selectable','description','template_ids','attribute_schema','applicable_scopes')
    return client.put('/api/products/categories',json={k:row[k] for k in fields}|{'reason':'修改分类测试',**changes})
def product(client,cat=None,**values):
    response=client.post('/api/products',json={'product_name':'分类产品-'+uuid4().hex[:8],'product_model':'SPEC-1','unit':'件','category_id':cat['category_id'] if cat else None,**values})
    assert response.status_code==201,response.text
    return current(client,response.json()['product_id'])
def current(client,identifier):return client.get('/api/products',params={'selected':identifier}).json()['selected']
def edit(client,p,**values):
    from products import ProductForm
    body={k:p[k] for k in ProductForm.model_fields if k in p}
    if p['classification_pending']:body['category']=''
    return client.put('/api/products',json={**body,'product_id':p['product_id'],'version':p['version'],'change_reason':'产品分类测试',**values})
def template(client,**values):
    response=client.post('/api/products/templates',json={'name':'专项模板-'+uuid4().hex[:8],'reason':'模板测试',**values})
    assert response.status_code==200,response.text
    return next(t for t in options(client)['templates'] if t['template_id']==response.json()['template_id'])


def test_reference_tree_is_database_data_and_old_catchalls_are_archival(administrator):
    data=options(administrator)
    assert len(data['category_records'])>=119
    assert {'流体设备及零部件','通用机械零部件','传动零部件','紧固件及连接件','密封件','模具及工装','结构件','机械设备及总成'}<=set(data['categories'])
    assert '其他' not in data['categories'] and '未分类物料' not in data['categories']
    body=preset(administrator,'fluid.valves.ball.2')
    assert body['path']=='流体设备及零部件 / 阀门 / 球阀 / 球阀阀体' and body['selectable']
    assert not preset(administrator,'fluid.valves.ball')['selectable']
    assert len([c for c in data['category_records'] if c['name']=='O 形圈'])==1


def test_unclassified_draft_is_visible_and_activation_requires_real_category(administrator):
    response=administrator.post('/api/products',json={'product_name':'不可直接启用','unit':'件'})
    assert response.status_code==409
    p=product(administrator,lifecycle_status='开发中',can_stock=True)
    assert p['classification_pending'] and p['category_id'] is None and p['lifecycle_status']=='开发中'
    assert p['inventory']['product_id']==p['product_id']
    assert administrator.get('/api/products',params={'category_id':'unclassified','keyword':p['product_code']}).json()['total']==1
    assert edit(administrator,p,lifecycle_status='启用').status_code==409
    target=preset(administrator,'mechanical.shaft')
    assert edit(administrator,p,category_id=target['category_id'],template_signature='latest',lifecycle_status='启用').status_code==200
    after=current(administrator,p['product_id'])
    assert after['inventory']['item_id']==p['inventory']['item_id'] and not after['classification_pending']


def test_parent_selection_requires_explicit_configuration(administrator):
    parent=category(administrator);child=category(administrator,parent_id=parent['category_id'])
    assert administrator.post('/api/products',json={'product_name':'目录不可选','unit':'件','category_id':parent['category_id']}).status_code==409
    assert edit_category(administrator,parent,is_selectable=True).status_code==200
    product(administrator,parent)
    assert edit_category(administrator,parent,parent_id=child['category_id']).status_code==409


def test_ancestor_disable_blocks_new_assignment_but_preserves_record_access(administrator):
    parent=category(administrator);child=category(administrator,parent_id=parent['category_id']);p=product(administrator,child)
    assert edit_category(administrator,parent,is_active=False).status_code==200
    assert current(administrator,p['product_id'])['product_id']==p['product_id']
    assert administrator.post('/api/products',json={'product_name':'停用上级','unit':'件','category_id':child['category_id']}).status_code==409
    assert edit(administrator,p,remark='保留历史维护').status_code==200
    assert administrator.get('/api/products',params={'keyword':p['product_code'],'active':'1','sell':'1'}).json()['total']==0


def test_inheritance_combines_common_category_and_both_manufacturing_templates(administrator):
    c=preset(administrator,'fluid.valves.ball.2')
    response=administrator.get('/api/products/template-preview',params={'category_id':c['category_id'],'processes':'casting,machining'})
    assert response.status_code==200,response.text
    data=response.json();keys=[f['key'] for f in data['attribute_schema']]
    assert {'material','dn','casting_method','surface_roughness','blank_weight','finished_weight'}<=set(keys)
    assert len(keys)==len(set(keys))
    assert {'common','category','inline','process'}=={s['kind'] for s in data['template_sources']}
    priorities=[s['priority'] for s in data['template_sources']]
    assert priorities==sorted(priorities)
    parent=category(administrator,attribute_schema=[{'key':'inherited_'+uuid4().hex[:8],'label':'父级参数','type':'text','required':True}])
    child=category(administrator,parent_id=parent['category_id'])
    assert administrator.post('/api/products',json={'product_name':'缺少父级必填','unit':'件','category_id':child['category_id']}).status_code==409


def test_switching_processes_archives_and_restores_values(administrator):
    c=preset(administrator,'mechanical.shaft')
    p=product(administrator,c,manufacturing_processes=['casting','machining'],attributes={'material':'40Cr','shaft_diameter':'25.5','surface_roughness':'Ra1.6','casting_method':'砂型'})
    assert edit(administrator,p,manufacturing_processes=['casting']).status_code==200
    p=current(administrator,p['product_id'])
    assert 'surface_roughness' not in p['attributes'] and p['retired_attributes']['surface_roughness']['value']=='Ra1.6'
    assert edit(administrator,p,manufacturing_processes=['casting','machining']).status_code==200
    assert current(administrator,p['product_id'])['attributes']['surface_roughness']=='Ra1.6'


def test_reclassification_preserves_quotes_boms_inventory_and_old_critical_values(administrator,customer):
    p=product(administrator,preset(administrator,'fluid.valves.ball.2'),attributes={'dn':'DN50','pressure':'PN16','material':'WCB'},can_stock=True)
    quote=create_quote(administrator,customer,items=[linked_item(p)])
    bom=linked_bom(administrator,p)
    before=read('SELECT product_snapshot FROM quotation_items WHERE quotation_id=%s',(quote,))[0]['product_snapshot']
    assert edit(administrator,p,category_id=preset(administrator,'mechanical.shaft')['category_id'],template_signature='latest').status_code==200
    after=current(administrator,p['product_id'])
    assert after['retired_attributes']['dn']['value']=='DN50'
    assert after['inventory']['item_id']==p['inventory']['item_id']
    assert read('SELECT product_snapshot FROM quotation_items WHERE quotation_id=%s',(quote,))[0]['product_snapshot']==before
    assert str(read('SELECT product_id FROM product_boms WHERE bom_id=%s',(bom,))[0]['product_id'])==p['product_id']
    bad=after['retired_attributes']|{'dn':after['retired_attributes']['dn']|{'value':'DN99'}}
    assert edit(administrator,after,retired_attributes=bad).status_code==409


def test_bulk_reclassification_is_cas_atomic_and_admin_only(administrator,service):
    source=category(administrator);target=category(administrator)
    p1=product(administrator,source);p2=product(administrator,source)
    body={'records':[{'product_id':p['product_id'],'version':p['version']} for p in [p1,p2]],'category_id':target['category_id'],'reason':'批量核对分类'}
    assert edit(administrator,p2,remark='并发维护').status_code==200
    assert administrator.post('/api/products/reclassify',json=body).status_code==409
    assert current(administrator,p1['product_id'])['category_id']==source['category_id']
    body['records'][1]['version']=current(administrator,p2['product_id'])['version']
    response=administrator.post('/api/products/reclassify',json=body)
    assert response.status_code==200,response.text
    assert response.json()['updated']==2
    from test_user_management import create,session
    session(administrator,service,create(service,'operator'))
    assert administrator.post('/api/products/reclassify',json=body).status_code==403


def test_template_versions_freeze_and_conflicts_are_transactional(administrator):
    key='measured_'+uuid4().hex[:8]
    t=template(administrator,attribute_schema=[{'key':key,'label':'测量尺寸','type':'number','max':'100','precision':2}])
    c=category(administrator,template_ids=[t['template_id']]);p=product(administrator,c,attributes={key:'50'})
    fields=('template_id','version','name','kind','process_codes','attribute_schema','is_active','description')
    body={k:t[k] for k in fields}|{'reason':'收紧范围','attribute_schema':[{'key':key,'label':'测量尺寸','type':'number','max':'40','precision':2}]}
    assert administrator.put('/api/products/templates',json=body).status_code==200
    assert current(administrator,p['product_id'])['template_signature']==p['template_signature']
    assert edit(administrator,p,template_signature='latest').status_code==409
    assert current(administrator,p['product_id'])['attributes'][key]=='50'
    history=administrator.get('/api/products/category-history',params={'template_id':t['template_id']}).json()
    assert [r['revision'] for r in history]==[2,1]
    invalid=administrator.post('/api/products/templates',json={'name':'非法通用冲突','kind':'common','attribute_schema':[{'key':'material','label':'不同材料定义','type':'text'}],'reason':'冲突测试'})
    assert invalid.status_code==409,invalid.text
    assert not any(t['name']=='非法通用冲突' for t in options(administrator)['templates'])


def test_material_view_uses_same_taxonomy_and_descendant_filter(administrator):
    c=preset(administrator,'raw.steel.1');p=product(administrator,c,can_sell=False,can_stock=True,stock_category='原材料')
    root=preset(administrator,'raw')
    params={'product_category_id':root['category_id'],'keyword':p['product_code']}
    response=administrator.get('/api/inventory/items',params=params)
    assert response.status_code==200,response.text
    assert response.json()['total']==1 and response.json()['items'][0]['product_category_id']==c['category_id']
    assert p['product_code'] in administrator.get('/api/inventory/export',params={'resource':'items',**params}).content.decode('utf-8-sig')


def test_stable_parameter_type_and_configuration_privileges(administrator,service):
    assert administrator.post('/api/products/templates',json={'name':'非法材料类型','kind':'category','attribute_schema':[{'key':'material','label':'材料','type':'number'}],'reason':'类型冲突'}).status_code==409
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute("INSERT INTO product_attribute_templates(name,kind) VALUES('绕过管理员','category')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute("UPDATE product_attribute_template_versions SET reason='改写历史'")
