"""Equipment workflows against the isolated local PostgreSQL fixture."""
import csv
import io
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4, uuid5

import psycopg
import pytest
from test_business_integrity import read
from test_production_plans import planning
from test_production_execution import execution, wo, action as work_action


def write(client, action, payload, identifier=None, version=None, reason='设备管理回归测试'):
    return client.post('/api/equipment', json={'action': action, 'payload': payload, 'identifier': identifier, 'version': version, 'reason': reason})


@pytest.fixture
def equipment_config(client, service):
    with service.get_connection() as conn:
        user = conn.execute('SELECT user_id FROM auth.sessions WHERE csrf_token=%s', (client.headers['X-CSRF-Token'],)).fetchone()
        conn.execute("UPDATE auth.users SET role='admin' WHERE user_id=%s", (user['user_id'],))
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",(service.token_hash(client.cookies.get('delivery_session')),user['user_id'],client.headers['X-CSRF-Token']))
    category = write(client, 'category', {'name': '加工设备-'+uuid4().hex, 'is_active': True, 'attribute_schema': [{'key':'power','label':'额定功率','type':'number','unit':'kW','required':True}]})
    assert category.status_code == 200, category.text
    location = write(client, 'location', {'name': '工厂-'+uuid4().hex, 'kind': '工厂', 'parent_id': None, 'is_active': True})
    assert location.status_code == 200, location.text
    return category.json()['identifier'], location.json()['identifier'], user['user_id']


def form(config, **changes):
    return {'request_id': str(uuid4()), 'name':'设备-'+uuid4().hex, 'category_id':config[0], 'location_id':config[1], 'department':'制造部', 'criticality':'关键', 'attributes':{'power':'15.5'}, 'profile':{'model':'VMC850','accepted_on':'2026-12-01','commissioned_on':'2026-12-02'}, **changes}


def create(client, config, **changes):
    body = form(config, **changes)
    result = write(client, 'create', body)
    assert result.status_code == 201, result.text
    return result.json()['identifier'], body


def detail(client, identifier):
    response = client.get('/api/equipment', params={'selected':identifier})
    assert response.status_code == 200, response.text
    return response.json()['selected']


def action(client, identifier, name, payload):
    return write(client, name, payload, identifier, detail(client, identifier)['version'])


def test_create_identity_unknown_states_and_idempotency(client, equipment_config):
    identifier, body = create(client, equipment_config)
    row = detail(client, identifier)
    assert row['equipment_code'].startswith('EQ-')
    assert (row['management_status'],row['runtime_status'],row['health_status'],row['communication_status']) == ('草稿','未知','未评估','未接入')
    assert write(client,'create',body).json()['identifier'] == identifier
    assert write(client,'create',{**body,'name':'另一个设备'}).status_code == 409
    assert len(read('SELECT 1 FROM equipment_changes WHERE object_id=%s',(identifier,))) == 1


def test_lifecycle_requires_acceptance_parameters_and_freezes_scrap(client, equipment_config):
    identifier, body = create(client, equipment_config, attributes={}, profile={})
    assert action(client,identifier,'status',{'management_status':'在用'}).status_code == 409
    assert action(client,identifier,'status',{'management_status':'待验收'}).status_code == 200
    assert action(client,identifier,'status',{'management_status':'在用'}).status_code == 409
    payload = {**body,'attributes':{'power':'10'},'profile':{'accepted_on':'2026-12-01','commissioned_on':'2026-12-02'}}
    assert action(client,identifier,'edit',payload).status_code == 200
    for status in ['在用','封存','待报废','已报废']:
        response=action(client,identifier,'status',{'management_status':status})
        assert response.status_code == 200, response.text
        if status=='在用':
            assert action(client,identifier,'edit',{**payload,'profile':{}}).status_code==409
    assert action(client,identifier,'edit',payload).status_code == 409
    assert action(client,identifier,'transfer',{'location_id':equipment_config[1],'department':'另一部门'}).status_code == 409


def test_edit_cas_schema_snapshot_and_required_number(client, equipment_config):
    identifier, body=create(client,equipment_config)
    first=detail(client,identifier)
    assert action(client,identifier,'edit',{**body,'attributes':{'power':'不是数字'}}).status_code == 422
    result=action(client,identifier,'edit',{**body,'name':'修改设备'})
    assert result.status_code == 200,result.text
    assert write(client,'edit',body,identifier,first['version']).status_code == 409
    category=next(c for c in client.get('/api/equipment/options').json()['categories'] if c['category_id']==equipment_config[0])
    assert write(client,'category',{'name':category['name'],'is_active':True,'attribute_schema':[]},equipment_config[0],category['version']).status_code==200
    assert detail(client,identifier)['attribute_schema']==first['attribute_schema']


def test_transfer_and_pending_maintenance_guard_and_audit(client,equipment_config):
    identifier,_=create(client,equipment_config)
    response=action(client,identifier,'entry',{'kind':'维修','title':'主轴检修','details':'检查轴承','occurred_on':'2026-12-14','status':'待处理'})
    assert response.status_code==200,response.text
    transfer={'location_id':equipment_config[1],'department':'设备科'}
    assert action(client,identifier,'transfer',transfer).status_code==409
    assert action(client,identifier,'close-entry',{'entry_id':response.json()['identifier'],'status':'已完成'}).status_code==200
    assert action(client,identifier,'transfer',transfer).status_code==200
    entries=client.get('/api/equipment/workspace',params={'equipment_id':identifier,'kind':'changes'}).json()['items']
    assert entries[0]['before_data']['department']=='制造部'
    assert entries[0]['after_data']['department']=='设备科'
    assert entries[0]['actor']


def test_hierarchy_cycles_and_disabled_parent_location(client,equipment_config):
    first,first_body=create(client,equipment_config)
    second,_=create(client,equipment_config,parent_id=first)
    assert action(client,first,'edit',{**first_body,'parent_id':second}).status_code==409
    child=write(client,'location',{'name':'车间','kind':'车间','parent_id':equipment_config[1],'is_active':True}).json()['identifier']
    assert write(client,'location',{'name':'工厂','kind':'工厂','parent_id':child,'is_active':True},equipment_config[1],'1').status_code==409
    assert write(client,'location',{'name':'停用工厂-'+uuid4().hex,'kind':'工厂','parent_id':None,'is_active':False},equipment_config[1],'1').status_code==200
    assert write(client,'create',form(equipment_config,location_id=child)).status_code==409


def test_role_csrf_and_database_write_protection(client,service,equipment_config):
    identifier,_=create(client,equipment_config)
    with service.get_connection() as conn:
        conn.execute("UPDATE auth.users SET role='viewer' WHERE user_id=%s",(equipment_config[2],))
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",(service.token_hash(client.cookies.get('delivery_session')),equipment_config[2],client.headers['X-CSRF-Token']))
    assert client.get('/api/equipment').status_code==200
    assert client.get('/api/equipment/export').status_code==200
    assert action(client,identifier,'status',{'management_status':'待验收'}).status_code==403
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn: conn.execute("UPDATE equipment SET name='绕过审计' WHERE equipment_id=%s",(identifier,))
    with service.get_connection() as conn:
        conn.execute("UPDATE auth.users SET role='operator' WHERE user_id=%s",(equipment_config[2],))
        conn.execute("INSERT INTO auth.sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,NOW()+INTERVAL '1 hour')",(service.token_hash(client.cookies.get('delivery_session')),equipment_config[2],client.headers['X-CSRF-Token']))
    assert write(client,'category',{'name':'越权配置'}).status_code==403
    csrf=client.headers.pop('X-CSRF-Token')
    try: assert write(client,'create',form(equipment_config)).status_code==403
    finally: client.headers['X-CSRF-Token']=csrf


def test_import_preview_validation_atomic_commit_and_retry(client,equipment_config):
    from equipment_registry import CSV_FIELDS
    options=client.get('/api/equipment/options').json()
    category=next(c['name'] for c in options['categories'] if c['category_id']==equipment_config[0])
    location=next(l['path'] for l in options['locations'] if l['location_id']==equipment_config[1])
    output=io.StringIO();writer=csv.writer(output);writer.writerow(CSV_FIELDS)
    writer.writerow(['导入设备A',category,location,'设备科','','一般','M1','','SN1',''])
    writer.writerow(['导入设备B','不存在分类',location,'设备科','','一般','M2','','SN2',''])
    body={'csv':output.getvalue(),'request_id':str(uuid4()),'commit':False}
    preview=client.post('/api/equipment/import',json=body).json()
    assert preview['errors']==1
    assert not client.post('/api/equipment/import',json={**body,'commit':True}).json()['committed']
    assert not read("SELECT 1 FROM equipment WHERE name='导入设备A' AND category_id=%s",(equipment_config[0],))
    body['csv']=body['csv'].replace('不存在分类',category)
    assert client.post('/api/equipment/import',json=body).json()['errors']==0
    for _ in range(2):
        response=client.post('/api/equipment/import',json={**body,'commit':True})
        assert response.status_code==200,response.text
        assert response.json()['committed']
    assert len(read("SELECT 1 FROM equipment WHERE name IN ('导入设备A','导入设备B') AND category_id=%s",(equipment_config[0],)))==2


def test_filters_export_all_pages_literal_keywords_and_selection(client,equipment_config):
    ids=[]
    for i in range(22):
        identifier,_=create(client,equipment_config,name=f'筛选_%设备{i}',owner_id=str(equipment_config[2]))
        ids.append(identifier)
    params={'keyword':'筛选_%','category':equipment_config[0],'location':equipment_config[1],'view':'mine','selected':ids[-1]}
    listing=client.get('/api/equipment',params=params).json()
    assert listing['total']==22 and len(listing['items'])==20
    assert listing['selected']['equipment_id']==ids[-1]
    exported=client.get('/api/equipment/export',params={**params,'page':2})
    assert len(list(csv.reader(io.StringIO(exported.content.decode('utf-8-sig')))))==23
    assert client.get('/api/equipment',params={'keyword':"' OR 1=1 --"}).json()['total']==0
    assert client.get('/api/equipment',params={'category':'invalid'}).status_code==422


def test_invalid_dates_unsafe_links_and_forbidden_fields(client,equipment_config):
    assert write(client,'create',form(equipment_config,profile={'accepted_on':'2026-12-14','commissioned_on':'2026-12-01'})).status_code==422
    assert write(client,'create',{**form(equipment_config),'equipment_code':'伪造编码'}).status_code==422
    identifier,_=create(client,equipment_config)
    assert action(client,identifier,'entry',{'kind':'文档','title':'危险链接','occurred_on':'2026-12-14','url':'javascript:alert(1)'}).status_code==422
    assert action(client,identifier,'entry',{'kind':'备件','title':'缺少物料','occurred_on':'2026-12-14'}).status_code==422


def test_concurrent_edit_only_one_version_succeeds(client,service,equipment_config):
    identifier,body=create(client,equipment_config)
    version=detail(client,identifier)['version']
    actor={'user_id':str(equipment_config[2]),'csrf_token':client.headers['X-CSRF-Token']}
    from equipment_registry import Equipment
    from psycopg.types.json import Jsonb
    def edit(name):
        try:
            with service.get_connection() as conn:
                conn.execute('SELECT equipment_write(%s,%s,%s,%s,%s,%s,%s)',('edit',Jsonb(Equipment.model_validate({**body,'name':name}).model_dump(mode='json')),identifier,int(version),actor['user_id'],actor['csrf_token'],'并发编辑'))
            return True
        except psycopg.errors.CheckViolation:return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(edit,['并发A','并发B']))==[False,True]


def test_real_production_work_order_link_blocks_sealing(client,equipment_config,execution):
    identifier,_=create(client,equipment_config)
    work_order=wo(client,execution)
    entry={'kind':'生产任务','title':'关联真实生产工单','occurred_on':'2026-12-14','work_order_id':work_order}
    assert action(client,identifier,'entry',entry).status_code==409
    for status in ['待验收','在用']:
        assert action(client,identifier,'status',{'management_status':status}).status_code==200
    assert action(client,identifier,'entry',entry).status_code==200
    assert action(client,identifier,'status',{'management_status':'封存'}).status_code==409
    assert work_action(client,work_order,'cancel','取消生产任务').status_code==200
    assert action(client,identifier,'status',{'management_status':'封存'}).status_code==200
    rows=client.get('/api/equipment/workspace',params={'equipment_id':identifier,'kind':'work-orders'}).json()['items']
    assert rows[0]['work_order_id']==work_order and rows[0]['work_order_status']=='已取消'


def test_import_database_conflict_rolls_back_earlier_rows(client,equipment_config):
    from equipment_registry import CSV_FIELDS
    batch=uuid4()
    _,existing=create(client,equipment_config,request_id=str(uuid5(batch,'2')),name='之前已保存的档案')
    options=client.get('/api/equipment/options').json()
    category=next(c['name'] for c in options['categories'] if c['category_id']==equipment_config[0])
    location=next(l['path'] for l in options['locations'] if l['location_id']==equipment_config[1])
    unique='原子导入-'+uuid4().hex
    output=io.StringIO();writer=csv.writer(output);writer.writerow(CSV_FIELDS)
    for name in [unique,'与之前请求不同的第二行']:
        writer.writerow([name,category,location,'设备科','','一般','','','',''])
    response=client.post('/api/equipment/import',json={'csv':output.getvalue(),'request_id':str(batch),'commit':True})
    assert response.status_code==409,response.text
    assert not read('SELECT 1 FROM equipment WHERE name=%s',(unique,))
