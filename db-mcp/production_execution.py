"""Production batches and immutable reports. All quantity/state rules also live in SQL."""
from datetime import date
from typing import Literal
from uuid import UUID,uuid4
import psycopg
from psycopg import sql
from pydantic import BaseModel,ConfigDict,Field,ValidationError,model_validator,field_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

class WorkOrderForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    plan_id:UUID
    owner_id:UUID
    quantity:int=Field(gt=0,le=2147483647)
    start_date:date
    finish_date:date
    remark:str=Field(default='',max_length=10000)
    @field_validator('quantity',mode='before')
    @classmethod
    def integer(cls,value):
        if isinstance(value,bool):raise ValueError('工单数量须为正整数')
        return value
    @model_validator(mode='after')
    def dates(self):
        if self.finish_date<self.start_date:raise ValueError('工单完工日期不得早于开工日期')
        return self
class WorkOrderCreate(WorkOrderForm):
    work_order_id:UUID=Field(default_factory=uuid4)
class WorkOrderKey(BaseModel):
    model_config=ConfigDict(extra='forbid')
    work_order_id:UUID
    version:str=Field(pattern=r'^[0-9]+$')
class WorkOrderEdit(WorkOrderForm,WorkOrderKey):pass
class WorkOrderAction(WorkOrderKey):
    action:Literal['release','start','pause','resume','finish','cancel','reopen']
    reason:str=Field(default='',max_length=2000)
class ReportForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    work_order_id:UUID
    good_quantity:int=Field(default=0,ge=0,le=2147483647)
    scrap_quantity:int=Field(default=0,ge=0,le=2147483647)
    minutes:int=Field(default=0,ge=0,le=144000)
    reverses_id:UUID|None=None
    issue:str=Field(default='',max_length=2000)
    remark:str=Field(default='',max_length=10000)
    reason:str=Field(default='',max_length=2000)
    @field_validator('good_quantity','scrap_quantity','minutes',mode='before')
    @classmethod
    def integer(cls,value):
        if isinstance(value,bool):raise ValueError('报工数量及工时须为整数')
        return value
    @model_validator(mode='after')
    def quantities(self):
        if self.reverses_id:
            if not self.reason:raise ValueError('冲销须填写原因')
        elif self.good_quantity+self.scrap_quantity<=0:raise ValueError('合格和报废数量合计须大于0')
        return self
class ReportCreate(ReportForm):
    report_id:UUID=Field(default_factory=uuid4)

WO_COLUMNS='''w.*,w.xmin::text AS version,t.good_quantity,t.scrap_quantity,t.minutes,p.plan_number,p.status AS plan_status,
 least(ex.scrap_quantity,greatest(p.quantity-ex.good_quantity,0)) AS gap,
 ex.good_quantity AS plan_good,ex.scrap_quantity AS plan_scrap,
 p.quantity AS plan_quantity,p.owner_id AS plan_owner_id,p.finish_date AS plan_finish_date,(w.finish_date>p.finish_date) AS schedule_risk,o.customer,o.sales_order_id,o.line_number AS order_line_number,o.status AS order_status,b.bom_code,b.revision AS bom_revision,
 (w.status NOT IN ('已完工','已取消') AND w.finish_date<(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS overdue'''
SOURCE='''public.production_work_orders w JOIN public.work_order_totals t USING(work_order_id)
 JOIN public.production_plans p USING(plan_id) JOIN public.plan_execution ex ON ex.plan_id=p.plan_id JOIN public.orders o ON o.order_id=w.order_id
 JOIN public.product_boms b ON b.bom_id=w.bom_id'''

def register_execution_routes(mcp,get_connection,register_response):
    @mcp.custom_route('/api/work-orders',methods=['GET'])
    async def listing(request):
        filters=()
        if request.query_params.get('mine')=='1':
            filters=(f"w.owner_id='{UUID(request.state.user['user_id'])}'::uuid",)
        if request.query_params.get('todo')=='1':
            filters+=("w.status NOT IN ('已完工','已取消')",)
        return await register_response(request,query=WO_COLUMNS.replace('w.*,','w.work_order_id,w.work_order_number,w.plan_id,w.order_id,w.bom_id,w.product,w.product_model,w.unit,w.owner_id,w.owner_name,w.quantity,w.start_date,w.finish_date,w.status,w.correction_only,w.reason,w.remark,w.started_at,w.finished_at,w.created_by,w.updated_by,w.created_at,w.updated_at,'),
            detail_query=WO_COLUMNS,source=SOURCE,key='w.work_order_id::text',sort='w.created_at DESC,w.work_order_id',
            search='w.work_order_number,p.plan_number,w.order_id,w.product,w.product_model,w.owner_name,o.customer',
            equals={'category':'w.status','plan':'w.plan_id::text','order':'w.order_id','owner':'w.owner_id::text'},choices={},base_filters=filters,
            date_ranges={'start_from':('w.start_date','>='),'start_to':('w.start_date','<=')})

    def lock(conn,identifier):
        source=conn.execute('SELECT plan_id FROM public.production_work_orders WHERE work_order_id=%s',(identifier,)).fetchone()
        if not source:raise ValueError('工单不存在，请刷新')
        conn.execute('SELECT public.lock_execution_plan(%s)',(source['plan_id'],))
        return conn.execute('SELECT *,xmin::text AS version FROM public.production_work_orders WHERE work_order_id=%s FOR UPDATE',(identifier,)).fetchone()
    def mutate(method,body,actor):
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
            if method=='POST':
                conn.execute('SELECT public.lock_execution_plan(%s)',(body.plan_id,))
                current=conn.execute('SELECT * FROM public.production_work_orders WHERE work_order_id=%s',(body.work_order_id,)).fetchone()
                fields=body.model_dump()
                if current:
                    if all(current[k]==v for k,v in fields.items()):return str(body.work_order_id)
                    raise ValueError('此新增请求已保存，请刷新列表，勿重复创建')
                gap=conn.execute("""SELECT least(ex.scrap_quantity,greatest(p.quantity-ex.good_quantity-ex.pending_quantity,0)) qty
                  FROM production_plans p JOIN plan_execution ex USING(plan_id) WHERE p.plan_id=%s""",(body.plan_id,)).fetchone()
                if gap and gap['qty']>0:
                    if not (body.remark or '').strip():raise ValueError('请填写补产原因')
                    from sales_flow import event
                    originals=conn.execute("""SELECT w.work_order_number FROM production_work_orders w JOIN work_order_totals t USING(work_order_id)
                      WHERE w.plan_id=%s AND t.scrap_quantity>0""",(body.plan_id,)).fetchall()
                    event(conn,'plan',body.plan_id,'新建补产工单',actor,reason=body.remark,gap=gap['qty'],
                          work_order=body.work_order_id,originals=[r['work_order_number'] for r in originals])
                conn.execute(sql.SQL('INSERT INTO public.production_work_orders ({}) VALUES ({})').format(sql.SQL(',').join(map(sql.Identifier,fields)),sql.SQL(',').join([sql.Placeholder()]*len(fields))),list(fields.values()))
            else:
                current=lock(conn,body.work_order_id)
                if current['version']!=body.version:raise ValueError('工单已被修改，请刷新后重试，表单输入已保留')
                if method=='DELETE':conn.execute('DELETE FROM public.production_work_orders WHERE work_order_id=%s',(body.work_order_id,))
                elif method=='PUT':
                    fields=body.model_dump(exclude={'work_order_id','version'})
                    conn.execute(sql.SQL('UPDATE public.production_work_orders SET {} WHERE work_order_id=%s').format(sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in fields)),[*fields.values(),body.work_order_id])
                else:
                    status={'release':'已下达','start':'生产中','pause':'已暂停','resume':'生产中','finish':'已完工','cancel':'已取消','reopen':'已暂停'}[body.action]
                    allowed={'release':('草稿',),'start':('已下达',),'pause':('生产中',),'resume':('已暂停',),'finish':('生产中','已暂停'),'cancel':('草稿','已下达','生产中','已暂停'),'reopen':('已完工','已取消')}
                    if current['status'] not in allowed[body.action]:raise ValueError('该操作与当前工单状态不匹配，请刷新')
                    conn.execute('UPDATE public.production_work_orders SET status=%s,reason=%s WHERE work_order_id=%s',(status,body.reason,body.work_order_id))
            return str(body.work_order_id)

    def failure(exc):
        if isinstance(exc,psycopg.errors.InsufficientPrivilege):return JSONResponse({'error':exc.diag.message_primary},status_code=403)
        if isinstance(exc,ValidationError):
            issue=exc.errors()[0];message=str(issue['ctx']['error']) if issue['type']=='value_error' else '字段无效：'+'.'.join(map(str,issue['loc']))
            return JSONResponse({'error':message},status_code=422)
        if isinstance(exc,ValueError):return JSONResponse({'error':str(exc)},status_code=409)
        if isinstance(exc,psycopg.errors.CheckViolation):return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '请检查数量、日期和状态约束'},status_code=409)
        if isinstance(exc,(psycopg.errors.DeadlockDetected,psycopg.errors.SerializationFailure)):return JSONResponse({'error':'关联数据正在修改，请刷新重试'},status_code=409)
        if isinstance(exc,psycopg.IntegrityError):return JSONResponse({'error':'记录重复、已冲销或关联记录不存在，请刷新核查'},status_code=409)
        return JSONResponse({'error':'生产执行服务暂不可用，请检查连接及迁移013'},status_code=503)
    @mcp.custom_route('/api/work-orders',methods=['POST','PUT','PATCH','DELETE'])
    async def write(request):
        try:
            model={'POST':WorkOrderCreate,'PUT':WorkOrderEdit,'PATCH':WorkOrderAction,'DELETE':WorkOrderKey}[request.method]
            body=model.model_validate_json(await request.body())
            identifier=await run_in_threadpool(mutate,request.method,body,request.state.user['username'])
            return JSONResponse({'work_order_id':identifier},status_code=201 if request.method=='POST' else 200)
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    def reports(identifier,page):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            total=conn.execute('SELECT count(*) AS n FROM public.production_reports WHERE work_order_id=%s',(identifier,)).fetchone()['n']
            page=min(page,max(1,(total+19)//20))
            items=conn.execute('''SELECT r.*,EXISTS(SELECT 1 FROM public.production_reports x WHERE x.reverses_id=r.report_id) AS reversed
              FROM public.production_reports r WHERE work_order_id=%s ORDER BY reported_at DESC,report_id DESC LIMIT 20 OFFSET %s''',(identifier,(page-1)*20)).fetchall()
            events=conn.execute("SELECT event_id,occurred_at,payload->>'title' AS title FROM public.production_events WHERE source='production-execution' AND work_order_id=%s ORDER BY occurred_at DESC LIMIT 20",(str(identifier),)).fetchall()
            return dict(items=items,total=total,page=page,page_size=20,events=events)
    @mcp.custom_route('/api/work-orders/reports',methods=['GET','POST'])
    async def report_endpoint(request):
        try:
            if request.method=='GET':
                identifier=UUID(request.query_params.get('work_order_id',''));page=int(request.query_params.get('page','1'))
                if page<1:raise ValueError('报工页码须为正整数')
                return JSONResponse(to_jsonable_python(await run_in_threadpool(reports,identifier,page)))
            body=ReportCreate.model_validate_json(await request.body())
            await run_in_threadpool(save_report,body,request.state.user['username'])
            return JSONResponse({'report_id':str(body.report_id)},status_code=201)
        except (ValueError,psycopg.Error) as exc:return failure(exc)
    def save_report(body,actor):
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
            # Stock receipts and output corrections use the same lock order.
            conn.execute('SELECT public.inventory_lock_for_write()')
            lock(conn,body.work_order_id)
            old=conn.execute('SELECT * FROM public.production_reports WHERE report_id=%s',(body.report_id,)).fetchone()
            fields=body.model_dump()
            if old:
                keys=('work_order_id','reverses_id','reason') if body.reverses_id else tuple(fields)
                if all(old[k]==fields[k] for k in keys):return
                raise ValueError('此报工请求已保存，不能用相同编号覆盖')
            conn.execute(sql.SQL('INSERT INTO public.production_reports ({}) VALUES ({})').format(sql.SQL(',').join(map(sql.Identifier,fields)),sql.SQL(',').join([sql.Placeholder()]*len(fields))),list(fields.values()))
