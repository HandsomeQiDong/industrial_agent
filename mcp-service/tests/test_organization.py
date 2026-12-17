"""Organization data and workflow authorizations on an isolated localhost *_test database."""
from uuid import uuid4
import pytest
import psycopg
from test_business_integrity import TODAY,read
from test_user_management import create as create_user,session
from test_inventory import stock,production,document,act as inventory_action
from test_production_execution import action as work_action


@pytest.fixture
def org_admin(client,service):
    user=create_user(service,'admin');session(client,service,user)
    return user


def create(client,resource,body):
    response=client.post('/api/organization/'+resource,json=body)
    assert response.status_code==201,response.text
    return response.json()


def update(client,resource,row,**changes):
    models=__import__('organization').RESOURCES
    model=models[resource][2]
    values={k:row[k] for k in model.model_fields if k in row}
    return client.put('/api/organization/'+resource,json={**values,**changes})


def units(client):
    root=create(client,'units',{'name':'公司-'+uuid4().hex,'kind':'公司'})
    dep=create(client,'units',{'name':'生产部','kind':'部门','parent_id':root['unit_id']})
    other=create(client,'units',{'name':'质量部','kind':'部门','parent_id':root['unit_id']})
    workshop=create(client,'units',{'name':'铸造车间','kind':'车间','parent_id':dep['unit_id']})
    team=create(client,'units',{'name':'熔炼班组','kind':'班组','parent_id':workshop['unit_id']})
    return root,dep,other,workshop,team


def test_template_preview_idempotency_and_no_implicit_grants(client,org_admin,service):
    preview=client.get('/api/organization/template');assert preview.status_code==200
    assert any(x[0]=='计划物控部' for x in preview.json()['departments'])
    prior=read('SELECT * FROM org_template_requests LIMIT 1')
    body={'request_id':str(prior[0]['request_id']) if prior else str(uuid4()),'company_name':prior[0]['company_name'] if prior else '离散制造模板测试公司'}
    result=client.post('/api/organization/template',json=body)
    assert result.status_code==200,result.text
    assert client.post('/api/organization/template',json=body).status_code==200
    assert client.post('/api/organization/template',json={**body,'request_id':str(uuid4())}).status_code==409
    assert all(not p['grants'] for p in read("SELECT grants FROM org_positions WHERE name='质量放行人'"))


def test_hierarchy_inactive_ancestors_and_cas(client,org_admin):
    root,dep,other,workshop,team=units(client)
    assert update(client,'units',dep,parent_id=team['unit_id']).status_code==409
    changed=update(client,'units',dep,name='生产制造部');assert changed.status_code==200
    assert update(client,'units',dep,name='过期修改').status_code==409
    assert update(client,'units',changed.json(),active=False).status_code==200
    assert client.post('/api/organization/employees',json={'name':'现场工人','unit_id':team['unit_id'],'joined_date':TODAY.isoformat()}).status_code==409
    history=client.get('/api/organization/history',params={'record_id':dep['unit_id']});assert history.status_code==200
    assert len(history.json())>=3


def test_employee_optional_login_and_dated_multiple_positions(client,org_admin):
    _,dep,other,_,team=units(client)
    employee=create(client,'employees',{'name':'无账号员工','unit_id':dep['unit_id'],'joined_date':TODAY.isoformat()})
    assert employee['user_id'] is None and employee['employee_code']
    position=create(client,'positions',{'name':'班组长-'+uuid4().hex,'grants':[]})
    member={'employee_id':employee['employee_id'],'unit_id':team['unit_id'],'position_id':position['position_id'],'starts_on':TODAY.isoformat()}
    first=create(client,'memberships',member)
    listing=client.get('/api/organization/memberships',params={'employee':employee['employee_id'],'selected':first['membership_id']})
    assert listing.status_code==200,listing.text
    assert listing.json()['selected']['employee_name']=='无账号员工'
    assert client.post('/api/organization/memberships',json=member).status_code==409
    create(client,'memberships',{**member,'unit_id':other['unit_id']})
    assert update(client,'employees',employee,employment='离职').status_code==409
    assert update(client,'memberships',first,active=False).status_code==200
    assert update(client,'employees',employee,employment='离职',left_date=TODAY.isoformat()).status_code==200


def test_responsibility_snapshot_and_confirmed_record_protection(client,production,org_admin):
    _,dep,_,workshop,team=units(client)
    person=create(client,'employees',{'name':'熔炼负责人','unit_id':team['unit_id'],'joined_date':TODAY.isoformat()})
    # A closed work order cannot be assigned retroactively.
    assert client.post('/api/organization/responsibilities',json={'kind':'工单','record_id':production['work'],'unit_id':dep['unit_id']}).status_code==409
    from test_production_execution import wo
    from test_production_plans import create as plan_create,act as plan_action
    from test_business_integrity import order_form
    from test_business_integrity import service
    original=read('SELECT * FROM production_work_orders WHERE work_order_id=%s',(production['work'],))[0]
    order=service.insert_table_row('orders',order_form({'customer_id':production['order']['customer_id']},quantity=6,product_id=production['product']['product_id'],product=production['product']['product_name'],product_model=production['product']['product_model'],unit=production['product']['unit']))
    plan={'order_id':order['order_id'],'bom_id':str(original['bom_id']),'owner_id':str(original['owner_id']),'quantity':6,'start_date':TODAY.isoformat(),'finish_date':TODAY.isoformat()}
    plan['plan_id']=plan_create(client,plan);assert plan_action(client,plan['plan_id'],'confirm').status_code==200
    work=wo(client,plan)
    assignment=create(client,'responsibilities',{'kind':'工单','record_id':work,'unit_id':dep['unit_id'],'workshop_id':workshop['unit_id'],'team_id':team['unit_id'],'owner_id':person['employee_id'],'participants':[person['employee_id']]})
    assert update(client,'employees',person,name='已改名员工').status_code==200
    frozen=client.get('/api/organization/responsibilities',params={'kind':'工单','record':work}).json()['items'][0]
    assert frozen['snapshot']['owner']=='熔炼负责人'
    assert work_action(client,work,'release').status_code==200
    assert update(client,'responsibilities',assignment,remark='事后修改').status_code==409


def test_position_scope_blocks_stock_posting_and_departure_revokes(client,production,stock,org_admin,service):
    _,dep,other,_,_=units(client)
    operator=create_user(service,'operator')
    person=create(client,'employees',{'name':'仓管员','unit_id':dep['unit_id'],'user_id':operator['user_id'],'joined_date':TODAY.isoformat()})
    position=create(client,'positions',{'name':'仓管-'+uuid4().hex,'grants':[{'capability':'inventory.post','scope':'本组织'}]})
    create(client,'memberships',{'employee_id':person['employee_id'],'unit_id':dep['unit_id'],'position_id':position['position_id'],'starts_on':TODAY.isoformat()})
    good=document(client,stock,'期初入库','2');wrong=document(client,stock,'期初入库','2')
    create(client,'responsibilities',{'kind':'库存单据','record_id':good['document_id'],'unit_id':dep['unit_id'],'owner_id':person['employee_id']})
    create(client,'responsibilities',{'kind':'库存单据','record_id':wrong['document_id'],'unit_id':other['unit_id']})
    policy=client.get('/api/organization/options').json()['policy']
    assert client.put('/api/organization/policy',json={'permissions_enabled':True,'version':policy['version'],'reason':'测试岗位权限'}).status_code==200
    try:
        session(client,service,operator)
        assert inventory_action(client,wrong).status_code==403
        assert inventory_action(client,good).status_code==200
        assert client.post('/api/organization/units',json={'name':'越权建部门','kind':'公司'}).status_code==403
        session(client,service,org_admin)
        assert update(client,'employees',person,employment='离职',left_date=TODAY.isoformat()).status_code==200
        next_doc=document(client,stock,'期初入库','1')
        create(client,'responsibilities',{'kind':'库存单据','record_id':next_doc['document_id'],'unit_id':dep['unit_id']})
        session(client,service,operator)
        assert inventory_action(client,next_doc).status_code==403
    finally:
        session(client,service,org_admin)
        policy=client.get('/api/organization/options').json()['policy']
        assert client.put('/api/organization/policy',json={'permissions_enabled':False,'version':policy['version'],'reason':'恢复测试环境'}).status_code==200


def test_organization_api_and_sql_block_non_admin(client,service):
    assert client.post('/api/organization/units',json={'name':'越权','kind':'公司'}).status_code==403
    assert client.get('/api/organization/employees').status_code==403
    assert client.get('/api/organization/options').status_code==200
    assert 'users' not in client.get('/api/organization/options').json()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with service.get_connection() as conn:conn.execute("INSERT INTO org_units(name,kind) VALUES('SQL越权','公司')")


def test_resource_center_and_protected_reference(client,stock,org_admin,service):
    _,dep,_,_,_=units(client)
    center=create(client,'centers',{'code':'CC-'+uuid4().hex,'name':'铸造成本中心','unit_id':dep['unit_id']})
    link=create(client,'resources',{'resource_kind':'货架','resource_id':stock['rack']['rack_id'],'unit_id':dep['unit_id'],'center_id':center['center_id']})
    assert link['snapshot']['center']=='铸造成本中心'
    assert update(client,'units',dep,name='改名生产部').status_code==200
    frozen=client.get('/api/organization/resources',params={'selected':link['link_id']}).json()['selected']
    assert frozen['snapshot']['unit']=='生产部'
    with pytest.raises((psycopg.errors.CheckViolation,psycopg.errors.InsufficientPrivilege)):
        with service.get_connection() as conn:conn.execute('DELETE FROM inventory_racks WHERE rack_id=%s',(stock['rack']['rack_id'],))


def test_tree_self_scopes_and_expired_memberships(client,org_admin,service):
    _,dep,other,_,team=units(client)
    operator=create_user(service,'operator')
    person=create(client,'employees',{'name':'岗位范围测试','unit_id':dep['unit_id'],'user_id':operator['user_id'],'joined_date':TODAY.isoformat()})
    position=create(client,'positions',{'name':'范围-'+uuid4().hex,'grants':[{'capability':'quality.release','scope':'本组织及下级'},{'capability':'cost.confirm','scope':'本人负责'}]})
    member=create(client,'memberships',{'employee_id':person['employee_id'],'unit_id':dep['unit_id'],'position_id':position['position_id'],'starts_on':TODAY.isoformat()})
    policy=client.get('/api/organization/options').json()['policy']
    assert client.put('/api/organization/policy',json={'permissions_enabled':True,'version':policy['version'],'reason':'范围测试'}).status_code==200
    def allowed(cap,unit,owner=None):
        with service.get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)",(operator['username'],))
            return conn.execute('SELECT org_actor_allowed(%s,%s,%s) AS ok',(cap,unit,owner)).fetchone()['ok']
    try:
        assert allowed('quality.release',team['unit_id'])
        assert not allowed('quality.release',other['unit_id'])
        assert allowed('cost.confirm',other['unit_id'],person['employee_id'])
        assert not allowed('cost.confirm',dep['unit_id'])
        assert update(client,'memberships',member,active=False).status_code==200
        assert not allowed('quality.release',team['unit_id'])
    finally:
        policy=client.get('/api/organization/options').json()['policy']
        assert client.put('/api/organization/policy',json={'permissions_enabled':False,'version':policy['version'],'reason':'恢复范围测试'}).status_code==200


def test_cost_center_aggregates_only_confirmed_costs(client,production,org_admin):
    _,dep,_,_,_=units(client)
    center=create(client,'centers',{'code':'COST-'+uuid4().hex,'name':'核算归集测试','unit_id':dep['unit_id']})
    response=client.post('/api/fulfillment/costs',json={'work_order_id':production['work'],'rates':[],'hourly_rate':'60','outsourcing':'10','overhead':'5','basis':'组织成本归集测试'})
    assert response.status_code==201,response.text
    cost=response.json()
    create(client,'responsibilities',{'kind':'成本核算','record_id':cost['cost_id'],'unit_id':dep['unit_id'],'center_id':center['center_id']})
    assert work_action(client,production['work'],'finish').status_code==200
    result=client.patch('/api/fulfillment/costs',json={'record_id':cost['cost_id'],'version':cost['version'],'action':'confirm'})
    assert result.status_code==200,result.text;cost=result.json()
    summary=client.get('/api/organization/center-costs',params={'center_id':center['center_id']})
    assert summary.status_code==200,summary.text
    assert float(summary.json()['totals']['total'])==15
    assert summary.json()['totals']['work_orders']==1
    assert client.patch('/api/fulfillment/costs',json={'record_id':cost['cost_id'],'version':cost['version'],'action':'void','reason':'撤销核算测试'}).status_code==200
    assert float(client.get('/api/organization/center-costs',params={'center_id':center['center_id']}).json()['totals']['total'])==0
