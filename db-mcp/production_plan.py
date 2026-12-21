"""Order-driven production planning; execution/reporting remains a separate concern."""
from datetime import date
from typing import Literal
from uuid import UUID,uuid4
import psycopg
from psycopg import sql
from pydantic import BaseModel,ConfigDict,Field,ValidationError,model_validator,field_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from product_bom import expand_bom
from decimal import Decimal

class PlanForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    order_id:str=Field(min_length=1,max_length=50)
    bom_id:UUID|None=None
    owner_id:UUID
    quantity:int=Field(gt=0,le=2147483647)
    start_date:date
    finish_date:date
    priority:Literal['普通','紧急']='普通'
    delay_reason:str=Field(default='',max_length=2000)
    remark:str=Field(default='',max_length=10000)
    @field_validator('quantity',mode='before')
    @classmethod
    def integer_quantity(cls,value):
        if isinstance(value,bool):raise ValueError('计划数量须为正整数')
        return value
    @model_validator(mode='after')
    def dates(self):
        if self.finish_date<self.start_date:raise ValueError('计划完工日期不得早于开工日期')
        return self

class PlanCreate(PlanForm):
    plan_id:UUID=Field(default_factory=uuid4)
class PlanKey(BaseModel):
    model_config=ConfigDict(extra='forbid')
    plan_id:UUID
    version:str=Field(pattern=r'^[0-9]+$')
class PlanEdit(PlanForm,PlanKey):pass
class PlanAction(PlanKey):
    action:Literal['confirm','revoke','cancel','close','reopen']
    reason:str=Field(default='',max_length=2000)

RESERVED="(SELECT COALESCE(sum(q.quantity),0) FROM public.production_plans q WHERE q.order_id=o.order_id AND q.status IN ('已确认','已关闭'))"
COLUMNS="""p.plan_id,p.plan_number,p.order_id,p.bom_id,p.owner_id,p.owner_name,p.product,p.product_model,p.unit,
 p.quantity,p.start_date,p.finish_date,p.priority,p.status,p.delay_reason,p.remark,p.order_snapshot,p.created_by,p.updated_by,
 p.created_at,p.updated_at,p.confirmed_at,p.xmin::text AS version,o.customer,o.sales_order_id,o.line_number AS order_line_number,o.status AS order_status,o.due_date AS order_due_date,
 o.quantity AS order_quantity,b.bom_code,b.revision AS bom_revision,
 (p.finish_date>o.due_date) AS delivery_risk,
 (p.status='已确认' AND p.finish_date<(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS overdue"""
COLUMNS+=','+RESERVED+' AS reserved_quantity'
COLUMNS+=',ex.good_quantity,ex.scrap_quantity,ex.minutes,ex.pending_quantity,ex.work_order_count,ex.open_count,ex.completion_percent,ex.execution_status'
COLUMNS+=""", (p.status='已确认' AND ex.open_count=0 AND ex.good_quantity>=p.quantity) AS close_ready,
 least(ex.scrap_quantity,greatest(p.quantity-ex.good_quantity,0)) AS gap,
 (SELECT string_agg(w.work_order_number,'、' ORDER BY w.created_at) FROM production_work_orders w
 JOIN work_order_totals t USING(work_order_id) WHERE w.plan_id=p.plan_id AND t.scrap_quantity>0) AS originals,
 (SELECT allocated FROM auth.sales_lines WHERE line_id=p.order_id) AS allocated"""
SOURCE='public.production_plans p JOIN public.orders o ON o.order_id=p.order_id LEFT JOIN public.product_boms b ON b.bom_id=p.bom_id JOIN public.plan_execution ex ON ex.plan_id=p.plan_id'

def register_plan_routes(mcp,get_connection,register_response):
    @mcp.custom_route('/api/production-plans',methods=['GET'])
    async def listing(request):
        if request.query_params.get('start_from') and request.query_params.get('start_to') and request.query_params['start_from']>request.query_params['start_to']:
            return JSONResponse({'error':'开工起日不得晚于止日'},status_code=422)
        return await register_response(request,query=COLUMNS,detail_query=COLUMNS+',p.history,p.change_reason',source=SOURCE,key='p.plan_id::text',sort='p.start_date DESC,p.created_at DESC,p.plan_id',
            search='p.plan_number,p.order_id,o.sales_order_id,p.product,p.product_model,o.customer,p.owner_name',equals={'category':'p.status','order':'p.order_id','owner':'p.owner_id::text'},choices={},
            date_ranges={'start_from':('p.start_date','>='),'start_to':('p.start_date','<=')})

    def options(order_id,bom_id,owner_id):
        with get_connection() as conn:
            order=conn.execute('SELECT o.*,'+RESERVED+' AS reserved_quantity FROM public.orders o WHERE order_id=%s',(order_id,)).fetchone() if order_id else None
            owners=conn.execute('SELECT user_id,username,is_active FROM auth.users WHERE is_active OR user_id::text=%s ORDER BY username LIMIT 200',(owner_id,)).fetchall()
            boms=[]
            if order:
                boms=conn.execute('''SELECT bom_id,bom_code,revision,status,product_code,valid_from,valid_to FROM public.product_boms
                  WHERE ((%s::uuid IS NULL AND product_id IS NULL AND product_name=%s) OR product_id=%s::uuid) AND product_model=%s AND unit=%s AND (customer_id IS NULL OR customer_id=%s)
                  AND (status='已启用' OR bom_id::text=%s) ORDER BY (bom_id::text=%s) DESC,bom_code,revision DESC LIMIT 100''',
                  (order['product_id'],order['product'],order['product_id'],order['product_model'] or '',order['unit'],order['customer_id'],bom_id,bom_id)).fetchall()
            return dict(order=order,owners=owners,boms=boms)
    @mcp.custom_route('/api/production-plans/options',methods=['GET'])
    async def get_options(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(options,request.query_params.get('order_id'),request.query_params.get('bom_id',''),request.query_params.get('owner_id',''))))
        except psycopg.Error:return JSONResponse({'error':'订单、BOM或负责账号读取失败，请重试'},status_code=503)

    def mutate(method,body,actor):
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
            # Same lock order as confirmation and order changes.
            order_id=body.order_id if method in ('POST','PUT') else conn.execute('SELECT order_id FROM public.production_plans WHERE plan_id=%s',(body.plan_id,)).fetchone()
            if not order_id:raise ValueError('生产计划不存在，请刷新')
            if isinstance(order_id,dict):order_id=order_id['order_id']
            conn.execute('SELECT order_id FROM public.orders WHERE order_id=%s FOR UPDATE',(order_id,))
            current=conn.execute('SELECT *,xmin::text AS version FROM public.production_plans WHERE plan_id=%s FOR UPDATE',(body.plan_id,)).fetchone()
            if method=='POST':
                fields=body.model_dump()
                if current:
                    if current['status']=='草稿' and all(current[k]==v for k,v in fields.items()):return str(body.plan_id)
                    raise ValueError('该新增请求已经保存，请刷新列表查看，勿重复创建')
                names=sql.SQL(',').join(map(sql.Identifier,fields))
                conn.execute(sql.SQL('INSERT INTO public.production_plans ({}) VALUES ({})').format(names,sql.SQL(',').join([sql.Placeholder()]*len(fields))),list(fields.values()))
            else:
                if not current or current['version']!=body.version:raise ValueError('计划已被修改或删除，请刷新后重试；当前输入仍可保留')
                if method=='DELETE':conn.execute('DELETE FROM public.production_plans WHERE plan_id=%s',(body.plan_id,))
                elif method=='PUT':
                    values=body.model_dump(exclude={'plan_id','version'})
                    assignments=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in values)
                    conn.execute(sql.SQL('UPDATE public.production_plans SET {} WHERE plan_id=%s').format(assignments),[*values.values(),body.plan_id])
                else:
                    status={'confirm':'已确认','revoke':'草稿','cancel':'已取消','close':'已关闭','reopen':'已确认'}[body.action]
                    if body.action=='reopen' and current['status']!='已关闭':raise ValueError('仅已关闭计划可重新打开')
                    if current['status']==status:raise ValueError('该操作已完成，请刷新')
                    conn.execute('UPDATE public.production_plans SET status=%s,change_reason=%s WHERE plan_id=%s',(status,body.reason,body.plan_id))
            return str(body.plan_id)

    @mcp.custom_route('/api/production-plans',methods=['POST','PUT','PATCH','DELETE'])
    async def write(request):
        try:
            model={'POST':PlanCreate,'PUT':PlanEdit,'PATCH':PlanAction,'DELETE':PlanKey}[request.method]
            body=model.model_validate_json(await request.body())
            identifier=await run_in_threadpool(mutate,request.method,body,request.state.user['username'])
            return JSONResponse({'plan_id':identifier},status_code=201 if request.method=='POST' else 200)
        except ValidationError as exc:
            issue=exc.errors()[0]
            message=str(issue['ctx']['error']) if issue['type']=='value_error' else '计划字段无效：'+'.'.join(map(str,issue['loc']))
            return JSONResponse({'error':message},status_code=422)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '请检查计划数量、日期及状态'},status_code=409)
        except psycopg.IntegrityError:return JSONResponse({'error':'订单、BOM或负责账号不存在，或计划仍被引用'},status_code=409)
        except (psycopg.errors.DeadlockDetected,psycopg.errors.SerializationFailure):return JSONResponse({'error':'相关订单正在被其他操作修改，请刷新后重试'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'计划保存失败，请检查连接及迁移012'},status_code=503)

    def materials(plan_id):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            row=conn.execute('SELECT p.quantity,p.status,b.* FROM public.production_plans p JOIN public.product_boms b ON b.bom_id=p.bom_id WHERE p.plan_id=%s',(plan_id,)).fetchone()
            if not row:raise ValueError('计划尚未关联BOM或已被删除')
            return {**expand_bom(row,Decimal(row['quantity'])),'quantity':row['quantity']}
    @mcp.custom_route('/api/production-plans/materials',methods=['GET'])
    async def get_materials(request):
        try:
            identifier=UUID(request.query_params.get('plan_id',''))
            return JSONResponse(to_jsonable_python(await run_in_threadpool(materials,identifier)))
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'理论用料读取失败，请重试'},status_code=503)
