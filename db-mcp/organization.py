"""Discrete manufacturing organization, personnel and dated job assignments."""
from datetime import date
from typing import Literal
from uuid import UUID, uuid4
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel,ConfigDict,Field,StrictBool,ValidationError
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

CAPABILITIES={'production.release':'生产下达','quality.release':'检验放行','inventory.post':'库存过账','purchase.confirm':'采购确认','cost.confirm':'成本确认','responsibility.edit':'责任分配'}
TEMPLATE=[('总经理办公室',[]),('销售部',[]),('计划物控部',[]),('技术工艺部',[]),('采购部',[]),('生产制造部',[('铸造车间',['造型制芯班组','熔炼浇注班组','清理后处理班组']),('机加工车间',[]),('装配试验车间',[])]),('质量管理部',[]),('仓储物流部',[]),('设备与设施部',[]),('财务部',[]),('人力行政部',[])]
POSTS=['销售员','计划员','采购员','工艺工程师','车间主任','班组长','操作工','检验员','质量放行人','仓管员','设备管理员','成本核算员']

class Form(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    version:int|None=Field(default=None,ge=1)
    remark:str=Field(default='',max_length=2000)

class Unit(Form):
    unit_id:UUID=Field(default_factory=uuid4)
    parent_id:UUID|None=None
    name:str=Field(min_length=1,max_length=100)
    kind:Literal['公司','部门','车间','班组']
    leader_id:UUID|None=None
    active:StrictBool=True
    sort_order:int=Field(default=0,ge=0,le=100000)

class Employee(Form):
    employee_id:UUID=Field(default_factory=uuid4)
    name:str=Field(min_length=1,max_length=100)
    unit_id:UUID
    user_id:UUID|None=None
    employment:Literal['在职','离职']='在职'
    joined_date:date
    left_date:date|None=None
    phone:str=Field(default='',max_length=50)

class Grant(BaseModel):
    model_config=ConfigDict(extra='forbid')
    capability:Literal['production.release','quality.release','inventory.post','purchase.confirm','cost.confirm','responsibility.edit']
    scope:Literal['本组织','本组织及下级','本人负责','全公司']

class Position(Form):
    position_id:UUID=Field(default_factory=uuid4)
    name:str=Field(min_length=1,max_length=100)
    grants:list[Grant]=Field(default_factory=list,max_length=20)
    active:StrictBool=True

class Membership(Form):
    membership_id:UUID=Field(default_factory=uuid4)
    employee_id:UUID
    unit_id:UUID
    position_id:UUID
    starts_on:date
    ends_on:date|None=None
    active:StrictBool=True

class Center(Form):
    center_id:UUID=Field(default_factory=uuid4)
    code:str=Field(min_length=1,max_length=40)
    name:str=Field(min_length=1,max_length=100)
    unit_id:UUID
    active:StrictBool=True

class Resource(Form):
    link_id:UUID=Field(default_factory=uuid4)
    resource_kind:Literal['生产位置','货架','设备']
    resource_id:UUID
    unit_id:UUID
    center_id:UUID|None=None
    owner_id:UUID|None=None
    active:StrictBool=True

class Responsibility(Form):
    responsibility_id:UUID=Field(default_factory=uuid4)
    kind:Literal['工单','检验','库存单据','成本核算','采购订单']
    record_id:UUID
    unit_id:UUID
    workshop_id:UUID|None=None
    team_id:UUID|None=None
    owner_id:UUID|None=None
    participants:list[UUID]=Field(default_factory=list,max_length=100)
    center_id:UUID|None=None

class Template(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    request_id:UUID
    company_name:str=Field(min_length=1,max_length=100)

class Policy(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    permissions_enabled:StrictBool
    version:int=Field(ge=1)
    reason:str=Field(min_length=1,max_length=2000)

RESOURCES={
 'units':('org_units','unit_id',Unit,'q.*,e.name AS leader_name','org_units q LEFT JOIN org_employees e ON e.employee_id=q.leader_id','q.name',{'unit':'q.parent_id::text'}),
 'employees':('org_employees','employee_id',Employee,'q.*,u.name AS unit_name,a.username','org_employees q JOIN org_units u USING(unit_id) LEFT JOIN auth.users a USING(user_id)','q.name,q.employee_code',{'unit':'q.unit_id::text'}),
 'positions':('org_positions','position_id',Position,'q.*','org_positions q','q.name',{}),
 'memberships':('org_memberships','membership_id',Membership,'q.*,e.name AS employee_name,u.name AS unit_name,p.name AS position_name','org_memberships q JOIN org_employees e ON e.employee_id=q.employee_id JOIN org_units u ON u.unit_id=q.unit_id JOIN org_positions p ON p.position_id=q.position_id','e.name,u.name,p.name',{'unit':'q.unit_id::text','employee':'q.employee_id::text'}),
 'centers':('org_cost_centers','center_id',Center,'q.*,u.name AS unit_name','org_cost_centers q JOIN org_units u USING(unit_id)','q.code,q.name',{'unit':'q.unit_id::text'}),
 'resources':('org_resource_links','link_id',Resource,'q.*,u.name AS unit_name','org_resource_links q JOIN org_units u USING(unit_id)',"q.snapshot->>'resource_name',u.name",{'unit':'q.unit_id::text'}),
 'responsibilities':('org_responsibilities','responsibility_id',Responsibility,'q.*','org_responsibilities q',"q.snapshot->>'unit',q.snapshot->>'owner'",{'kind':'q.kind','record':'q.record_id::text'})}

def register_organization_routes(mcp,get_connection,register_response):
    def failure(exc):
        if isinstance(exc,ValidationError):return JSONResponse({'error':'请核对字段格式、日期和必填内容'},status_code=422)
        if isinstance(exc,ValueError):return JSONResponse({'error':str(exc)},status_code=409)
        if isinstance(exc,(psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected)):return JSONResponse({'error':'关联资料正在修改，请刷新后重试，输入已保留'},status_code=409)
        if isinstance(exc,psycopg.errors.InsufficientPrivilege):return JSONResponse({'error':exc.diag.message_primary},status_code=403)
        if isinstance(exc,psycopg.errors.CheckViolation):return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        if isinstance(exc,psycopg.IntegrityError):return JSONResponse({'error':'记录重复或关联档案不存在，请核对'},status_code=409)
        return JSONResponse({'error':'组织服务不可用，请检查迁移029及连接'},status_code=503)

    def actor(conn,user):
        conn.execute("SELECT set_config('app.actor',%s,true)",(user['username'],))
        conn.execute('SELECT inventory_lock_for_write()')

    def mutate(resource,method,body,user):
        table,key,*_=RESOURCES[resource]
        fields=body.model_dump();version=fields.pop('version');identifier=fields[key]
        if 'grants' in fields:fields['grants']=Jsonb(fields['grants'])
        with get_connection() as conn:
            actor(conn,user)
            old=conn.execute(sql.SQL('SELECT * FROM {} WHERE {}=%s FOR UPDATE').format(sql.Identifier(table),sql.Identifier(key)),(identifier,)).fetchone()
            if method=='POST' and old:
                comparable=body.model_dump(mode='json',exclude={'version'})
                if all(to_jsonable_python(old[k])==v for k,v in comparable.items()):return old
                raise ValueError('新增请求已保存，请刷新查看，不能覆盖原记录')
            if method=='PUT' and (not old or old['version']!=version):raise ValueError('记录已改变，请刷新后核对，输入已保留')
            if method=='POST':
                query=sql.SQL('INSERT INTO {} ({}) VALUES ({}) RETURNING *').format(sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,fields)),sql.SQL(',').join(sql.Placeholder() for _ in fields))
                return conn.execute(query,list(fields.values())).fetchone()
            fields.pop(key)
            query=sql.SQL('UPDATE {} SET {} WHERE {}=%s RETURNING *').format(sql.Identifier(table),sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in fields),sql.Identifier(key))
            return conn.execute(query,[*fields.values(),identifier]).fetchone()

    def endpoint(resource):
        async def handler(request):
            admin=request.state.user['role']=='admin'
            if resource!='responsibilities' and not admin:return JSONResponse({'error':'仅管理员可维护组织人事档案'},status_code=403)
            table,key,model,query,source,search,equals=RESOURCES[resource]
            try:
                if request.method=='GET':
                    return await register_response(request,query=query,detail_query=query,source=source,key='q.'+key+'::text',sort='q.created_at DESC,q.'+key,search=search,equals=equals,choices={})
                body=model.model_validate_json(await request.body())
                row=await run_in_threadpool(mutate,resource,request.method,body,request.state.user)
                return JSONResponse(to_jsonable_python(row),status_code=201 if request.method=='POST' else 200)
            except (ValueError,psycopg.Error) as exc:return failure(exc)
        return handler
    for resource in RESOURCES:mcp.custom_route('/api/organization/'+resource,methods=['GET','POST','PUT'])(endpoint(resource))

    def options(admin):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            result={
                'units':conn.execute('SELECT unit_id,parent_id,name,kind,active,sort_order,org_available(unit_id) AS available FROM org_units ORDER BY sort_order,name,unit_id').fetchall(),
                'employees':conn.execute("SELECT employee_id,employee_code,name,unit_id,employment,joined_date FROM org_employees ORDER BY name,employee_id").fetchall(),
                'positions':conn.execute('SELECT position_id,name,active FROM org_positions ORDER BY name').fetchall(),
                'centers':conn.execute('SELECT center_id,code,name,unit_id,active FROM org_cost_centers ORDER BY code').fetchall(),
                'capabilities':CAPABILITIES,
                'policy':conn.execute('SELECT * FROM org_control WHERE id=1').fetchone()}
            if admin:
                result['users']=conn.execute('SELECT user_id,username,display_name,is_active FROM auth.users ORDER BY username').fetchall()
                result['resource_options']=conn.execute("SELECT location_id AS id,name,'生产位置' AS kind FROM equipment_locations UNION ALL SELECT rack_id,rack_name,'货架' FROM inventory_racks UNION ALL SELECT equipment_id,name,'设备' FROM equipment ORDER BY kind,name").fetchall()
            return result
    @mcp.custom_route('/api/organization/options',methods=['GET'])
    async def read_options(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(options,request.state.user['role']=='admin')))
        except psycopg.Error as exc:return failure(exc)

    def template_save(body,user):
        with get_connection() as conn:
            actor(conn,user)
            prior=conn.execute('SELECT * FROM org_template_requests WHERE request_id=%s',(body.request_id,)).fetchone()
            if prior:
                if prior['company_name']!=body.company_name:raise ValueError('此模板请求已保存，请刷新查看')
                return prior
            if conn.execute('SELECT 1 FROM org_units LIMIT 1').fetchone():raise ValueError('已有组织档案，请直接维护，避免重复套用模板')
            def add(name,kind,parent=None,order=0):
                return conn.execute('INSERT INTO org_units(name,kind,parent_id,sort_order) VALUES(%s,%s,%s,%s) RETURNING unit_id',(name,kind,parent,order)).fetchone()['unit_id']
            root=add(body.company_name,'公司')
            for index,(name,workshops) in enumerate(TEMPLATE):
                department=add(name,'部门',root,index)
                for j,(name,teams) in enumerate(workshops):
                    workshop=add(name,'车间',department,j)
                    for k,team in enumerate(teams):add(team,'班组',workshop,k)
            for name in POSTS:conn.execute('INSERT INTO org_positions(name) VALUES(%s)',(name,))
            conn.execute('INSERT INTO org_template_requests(request_id,company_name,unit_id) VALUES(%s,%s,%s)',(body.request_id,body.company_name,root))
            return {'unit_id':root}
    @mcp.custom_route('/api/organization/template',methods=['GET','POST'])
    async def template(request):
        if request.state.user['role']!='admin':return JSONResponse({'error':'仅管理员可使用组织模板'},status_code=403)
        try:
            if request.method=='GET':return JSONResponse({'departments':TEMPLATE,'positions':POSTS})
            return JSONResponse(to_jsonable_python(await run_in_threadpool(template_save,Template.model_validate_json(await request.body()),request.state.user)))
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    @mcp.custom_route('/api/organization/policy',methods=['PUT'])
    async def policy(request):
        if request.state.user['role']!='admin':return JSONResponse({'error':'仅管理员可调整岗位授权'},status_code=403)
        def save(body,user):
            with get_connection() as conn:
                actor(conn,user)
                row=conn.execute('UPDATE org_control SET permissions_enabled=%s,reason=%s WHERE id=1 AND version=%s RETURNING *',(body.permissions_enabled,body.reason,body.version)).fetchone()
                if not row:raise ValueError('配置已改变，请刷新核对')
                return row
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(save,Policy.model_validate_json(await request.body()),request.state.user)))
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    @mcp.custom_route('/api/organization/history',methods=['GET'])
    async def history(request):
        if request.state.user['role']!='admin':return JSONResponse({'error':'仅管理员可查看组织变更'},status_code=403)
        def read(identifier):
            with get_connection() as conn:
                if identifier=='policy':return conn.execute("SELECT resource,actor,occurred_at,before_data,after_data FROM fulfillment_changes WHERE resource='org_control' AND record_id='1' ORDER BY change_id DESC LIMIT 100").fetchall()
                return conn.execute("SELECT resource,actor,occurred_at,before_data,after_data FROM fulfillment_changes WHERE resource LIKE 'org_%%' AND record_id=%s ORDER BY change_id DESC LIMIT 100",(str(identifier),)).fetchall()
        try:
            raw=request.query_params.get('record_id','')
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read,'policy' if raw=='policy' else UUID(raw))))
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    @mcp.custom_route('/api/organization/center-costs',methods=['GET'])
    async def center_costs(request):
        if request.state.user['role']!='admin':return JSONResponse({'error':'仅管理员可查看成本中心汇总'},status_code=403)
        def read(identifier):
            with get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                center=conn.execute('SELECT code,name FROM org_cost_centers WHERE center_id=%s',(identifier,)).fetchone()
                if not center:raise ValueError('成本中心不存在')
                source="work_order_costs c JOIN org_responsibilities r ON r.kind='成本核算' AND r.record_id=c.cost_id"
                totals=conn.execute("SELECT count(*) AS work_orders,COALESCE(sum((c.snapshot->>'material_amount')::numeric),0) AS materials,COALESCE(sum((c.snapshot->>'labor_amount')::numeric),0) AS labor,COALESCE(sum((c.snapshot->>'outsourcing')::numeric),0) AS outsourcing,COALESCE(sum((c.snapshot->>'overhead')::numeric),0) AS overhead,COALESCE(sum((c.snapshot->>'total')::numeric),0) AS total FROM "+source+" WHERE r.center_id=%s AND c.status='已确认'",(identifier,)).fetchone()
                items=conn.execute("SELECT c.cost_id,w.work_order_number,c.snapshot->>'total' AS total,c.updated_at FROM "+source+" JOIN production_work_orders w ON w.work_order_id=c.work_order_id WHERE r.center_id=%s AND c.status='已确认' ORDER BY c.updated_at DESC,c.cost_id LIMIT 100",(identifier,)).fetchall()
                return {'center':center,'totals':totals,'items':items}
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(read,UUID(request.query_params.get('center_id','')))))
        except (ValueError,psycopg.Error) as exc:return failure(exc)
