"""Inspection release and shipment receipts, using the inventory transaction lock."""
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4
import base64
import binascii
from urllib.parse import quote

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response


class Form(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Check(Form):
    name: str = Field(min_length=1, max_length=200)
    standard: str = Field(min_length=1, max_length=1000)
    actual: str = Field(min_length=1, max_length=1000)
    result: Literal['合格', '不合格']


class Inspection(Form):
    inspection_id: UUID = Field(default_factory=uuid4)
    version: int | None = Field(default=None, ge=1)
    work_order_id: UUID
    batch_id: UUID
    parent_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    accepted: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    checks: list[Check] = Field(min_length=1, max_length=100)
    disposition: str = Field(default='', max_length=2000)


class Shipment(Form):
    shipment_id: UUID = Field(default_factory=uuid4)
    version: int | None = Field(default=None, ge=1)
    document_id: UUID
    carrier: str = Field(default='', max_length=100)
    tracking_number: str = Field(default='', max_length=100)
    shipped_date: date
    signed_date: date | None = None
    signed_quantity: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    receiver: str = Field(default='', max_length=100)
    remark: str = Field(default='', max_length=2000)
    status: Literal['已发运', '已签收'] = '已发运'


class Action(Form):
    record_id: UUID
    version: int = Field(ge=1)
    action: Literal['confirm', 'void']
    reason: str = Field(default='', max_length=2000)


class Policy(Form):
    product_id: UUID
    required: StrictBool
    version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=2000)


class PurchaseLine(Form):
    item_id: UUID
    quantity: Decimal = Field(gt=0,max_digits=18,decimal_places=6)
    unit_price: Decimal = Field(ge=0,max_digits=13,decimal_places=4)


class Purchase(Form):
    purchase_id: UUID = Field(default_factory=uuid4)
    version: int | None = Field(default=None,ge=1)
    supplier: str = Field(min_length=1,max_length=200)
    due_date: date
    work_order_id: UUID | None = None
    lines: list[PurchaseLine] = Field(min_length=1,max_length=100)
    remark: str = Field(default='',max_length=2000)


class Technical(Form):
    document_id: UUID = Field(default_factory=uuid4)
    version: int | None = Field(default=None,ge=1)
    product_id: UUID
    kind: Literal['图纸','工艺路线','作业指导书']
    code: str = Field(min_length=1,max_length=100)
    revision: str = Field(min_length=1,max_length=40)
    title: str = Field(min_length=1,max_length=200)
    effective_from: date
    effective_to: date | None = None
    content: str = Field(default='',max_length=20000)
    file_name: str = Field(default='',max_length=200)
    file_content: str | None = Field(default=None,max_length=6990512)


class Rate(Form):
    item_id: UUID
    price: Decimal = Field(ge=0,max_digits=13,decimal_places=4)


class Cost(Form):
    cost_id: UUID = Field(default_factory=uuid4)
    version: int | None = Field(default=None,ge=1)
    work_order_id: UUID
    rates: list[Rate] = Field(default_factory=list,max_length=100)
    hourly_rate: Decimal = Field(ge=0,max_digits=16,decimal_places=4)
    outsourcing: Decimal = Field(ge=0,max_digits=18,decimal_places=4)
    overhead: Decimal = Field(ge=0,max_digits=18,decimal_places=4)
    basis: str = Field(min_length=1,max_length=2000)


RESOURCES = {
    'technical':('technical_documents','document_id',Technical,'technical_documents q JOIN products p USING(product_id)',
        'q.document_id,q.product_id,q.kind,q.code,q.revision,q.title,q.effective_from,q.effective_to,q.content,q.file_name,q.file_type,q.status,q.reason,q.version,q.created_at,q.updated_at,q.created_by,q.updated_by,p.product_name',
        'q.code,q.title,p.product_name',{'kind':'q.kind','product':'q.product_id::text','status':'q.status'}),
    'costs':('work_order_costs','cost_id',Cost,'work_order_costs q JOIN production_work_orders w USING(work_order_id)',
        'q.*,w.work_order_number,w.product,w.unit','w.work_order_number,w.product',{'work_order':'q.work_order_id::text','status':'q.status'}),
    'purchases':('purchase_orders','purchase_id',Purchase,'purchase_orders q',
        "q.*,(SELECT jsonb_agg(x || jsonb_build_object('item_name',i.item_name,'model',i.model,'unit',i.unit,'received',(SELECT COALESCE(sum(g.quantity),0) FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.purchase_id=q.purchase_id AND g.item_id=i.item_id AND d.status='已过账' AND g.reverses_id IS NULL)) ORDER BY n) FROM jsonb_array_elements(q.lines) WITH ORDINALITY AS l(x,n) JOIN inventory_items i ON i.item_id=(x->>'item_id')::uuid) AS display_lines",'q.purchase_number,q.supplier' ,{'status':'q.status','work_order':'q.work_order_id::text'}),
    'inspections': ('quality_lots', 'inspection_id', Inspection,
        'quality_lots q JOIN production_work_orders w USING(work_order_id) JOIN inventory_batches b USING(batch_id)',
        'q.*,w.work_order_number,w.product,w.unit,b.batch_code',
        'w.work_order_number,w.product,b.batch_code', {'work_order': 'q.work_order_id::text', 'status': 'q.status'}),
    'shipments': ('delivery_shipments', 'shipment_id', Shipment,
        'delivery_shipments q JOIN inventory_documents d USING(document_id) JOIN orders o USING(order_id)',
        "q.*,d.document_number,d.order_id,o.customer,o.product,o.unit,(SELECT -sum(g.quantity) FROM inventory_ledger g WHERE g.document_id=q.document_id AND g.reverses_id IS NULL) AS shipped_quantity",
        'd.document_number,d.order_id,o.customer,o.product,q.tracking_number', {'order': 'd.order_id', 'status': 'q.status'}),
}


def register_fulfillment_routes(mcp, get_connection, register_response):
    def failure(exc):
        if isinstance(exc,psycopg.errors.InsufficientPrivilege):return JSONResponse({'error':exc.diag.message_primary},status_code=403)
        if isinstance(exc, ValidationError):
            return JSONResponse({'error': '请核对字段格式和数量范围'}, status_code=422)
        if isinstance(exc, ValueError):
            return JSONResponse({'error': str(exc)}, status_code=409)
        if isinstance(exc, psycopg.errors.CheckViolation):
            return JSONResponse({'error': exc.diag.message_primary}, status_code=409)
        if isinstance(exc, psycopg.IntegrityError):
            return JSONResponse({'error': '来源记录不存在或已有记录，请刷新核对'}, status_code=409)
        return JSONResponse({'error': '业务服务暂不可用，请核查连接和迁移026'}, status_code=503)

    def mutate(resource, method, body, actor):
        table, key, *_ = RESOURCES[resource]
        fields = body.model_dump()
        if resource=='technical' and 'file_content' in fields:
            content=fields.pop('file_content')
            if content is None:
                fields.pop('file_name',None)
            else:
                try: blob=base64.b64decode(content,validate=True)
                except (ValueError,binascii.Error): raise ValueError('文件编码无效')
                mime='application/pdf' if blob.startswith(b'%PDF-') else 'image/png' if blob.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if blob.startswith(b'\xff\xd8\xff') else None
                if not mime or not 0<len(blob)<=5242880: raise ValueError('文件须为5MB以内的PDF、PNG或JPEG')
                fields.update(file_data=blob,file_type=mime,file_name=fields['file_name'].replace('\\','/').split('/')[-1].replace('\r','').replace('\n',''))
        identifier = fields.pop('record_id', None) or fields[key]
        version = fields.pop('version', None)
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)", (actor,))
            conn.execute('SELECT inventory_lock_for_write()')
            old = conn.execute(sql.SQL('SELECT * FROM {} WHERE {}=%s FOR UPDATE').format(sql.Identifier(table), sql.Identifier(key)), (identifier,)).fetchone()
            if resource=='shipments' and fields.get('status')=='已签收':
                if old and old['status']=='已签收' and all(old[k]==v for k,v in fields.items()):
                    return old
                progress=conn.execute("""SELECT p.* FROM inventory_documents d JOIN auth.sales_lines p ON p.line_id=d.order_id
                    WHERE d.document_id=%s""",(body.document_id,)).fetchone()
                if progress and progress['scrap'] and progress['good']<progress['planned']:
                    gap=min(progress['scrap'],progress['planned']-progress['good'])
                    if not body.remark.strip():raise ValueError(f"报废后尚缺 {gap} {progress['unit']} 合格品，请在备注说明补产或库存覆盖依据")
                    from sales_flow import event
                    event(conn,'line',progress['line_id'],'报废缺口签收复核',actor,gap=gap,
                          reason=body.remark,document=body.document_id,shipment=body.shipment_id)
            if method == 'POST' and old:
                if all(old[k]==v if isinstance(v,bytes) else to_jsonable_python(old[k])==to_jsonable_python(v) for k,v in fields.items()):
                    return old
                raise ValueError('新增请求已经保存，请刷新后查看')
            if method != 'POST' and (not old or old['version'] != version):
                raise ValueError('记录已改变，请刷新后重试')
            if method == 'PATCH':
                action = fields['action']
                if action == 'confirm' and (resource not in ('inspections','purchases','technical','costs') or old['status'] != '草稿'):
                    raise ValueError('只有草稿可以确认或发布')
                fields = {'status': ('已发布' if resource=='technical' else '已确认') if action == 'confirm' else ('已取消' if resource=='purchases' else '已停用' if resource=='technical' else '已作废'), 'reason': fields['reason']}
            if resource == 'inspections' and 'checks' in fields:
                fields['checks'] = Jsonb(fields['checks'])
            if resource == 'purchases' and 'lines' in fields:
                fields['lines'] = Jsonb(to_jsonable_python(fields['lines']))
            if resource=='costs' and 'rates' in fields:
                fields['rates']=Jsonb(to_jsonable_python(fields['rates']))
            if method == 'POST':
                query = sql.SQL('INSERT INTO {} ({}) VALUES ({}) RETURNING *').format(sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, fields)), sql.SQL(',').join(sql.Placeholder() for _ in fields))
                return conn.execute(query, list(fields.values())).fetchone()
            fields.pop(key, None)
            query = sql.SQL('UPDATE {} SET {} WHERE {}=%s RETURNING *').format(sql.Identifier(table), sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in fields), sql.Identifier(key))
            return conn.execute(query, [*fields.values(), identifier]).fetchone()

    def endpoint(resource):
        async def handler(request):
            table, key, model, source, query, search, equals = RESOURCES[resource]
            try:
                if request.method == 'GET':
                    return await register_response(request, query=query, detail_query=query, source=source,
                        key='q.'+key+'::text', sort='q.created_at DESC,q.'+key, search=search,
                        equals=equals, choices={},base_filters=("q.quantity>q.accepted",) if resource=='inspections' and request.query_params.get('defects')=='1' else ())
                body = (Action if request.method == 'PATCH' else model).model_validate_json(await request.body())
                row = await run_in_threadpool(mutate, resource, request.method, body, request.state.user['username'])
                row.pop('file_data',None)
                return JSONResponse(to_jsonable_python(row), status_code=201 if request.method == 'POST' else 200)
            except (ValueError, psycopg.Error) as exc:
                return failure(exc)
        return handler

    for resource in RESOURCES:
        mcp.custom_route('/api/fulfillment/'+resource, methods=['GET', 'POST', 'PUT', 'PATCH'])(endpoint(resource))

    @mcp.custom_route('/api/fulfillment/technical-file',methods=['GET'])
    async def technical_file(request):
        def read(identifier):
            with get_connection() as conn:return conn.execute('SELECT file_name,file_type,file_data FROM technical_documents WHERE document_id=%s',(identifier,)).fetchone()
        try:
            row=await run_in_threadpool(read,UUID(request.query_params.get('document_id','')))
            if not row or row['file_data'] is None:return JSONResponse({'error':'没有技术附件'},status_code=404)
            return Response(bytes(row['file_data']),media_type=row['file_type'],headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(row['file_name'],safe=''),'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    @mcp.custom_route('/api/fulfillment/work-documents',methods=['GET'])
    async def work_documents(request):
        def read(identifier):
            with get_connection() as conn:return conn.execute('SELECT d.document_id,d.kind,d.code,d.revision,d.title,b.bound_at FROM work_order_documents b JOIN technical_documents d USING(document_id) WHERE work_order_id=%s ORDER BY d.kind,d.code',(identifier,)).fetchall()
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(read,UUID(request.query_params.get('work_order_id','')))))
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    @mcp.custom_route('/api/fulfillment/cost-inputs',methods=['GET'])
    async def cost_inputs(request):
        def read(identifier):
            with get_connection() as conn:
                return conn.execute("SELECT i.item_id,i.item_name,i.unit,-sum(g.quantity) AS quantity FROM inventory_ledger g JOIN inventory_documents d USING(document_id) JOIN inventory_items i USING(item_id) WHERE d.work_order_id=%s AND d.kind IN ('生产领料','生产退料') AND d.status='已过账' AND g.reverses_id IS NULL GROUP BY i.item_id,i.item_name,i.unit ORDER BY i.item_name",(identifier,)).fetchall()
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(read,UUID(request.query_params.get('work_order_id','')))))
        except (ValueError,psycopg.Error) as exc:return failure(exc)

    def policy_read(identifier):
        with get_connection() as conn:
            return conn.execute('SELECT p.product_id,p.product_name,COALESCE(q.required,false) AS required,COALESCE(q.version,0) AS version,q.reason,q.updated_by,q.updated_at FROM products p LEFT JOIN product_quality_policies q USING(product_id) WHERE p.product_id=%s', (identifier,)).fetchone()

    def policy_save(body, actor):
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)", (actor,))
            conn.execute('SELECT inventory_lock_for_write()')
            current = conn.execute('SELECT * FROM product_quality_policies WHERE product_id=%s FOR UPDATE', (body.product_id,)).fetchone()
            if (current['version'] if current else 0) != body.version:
                raise ValueError('配置已改变，请刷新后重试')
            return conn.execute('INSERT INTO product_quality_policies(product_id,required,reason) VALUES(%s,%s,%s) ON CONFLICT(product_id) DO UPDATE SET required=excluded.required,reason=excluded.reason RETURNING *', (body.product_id,body.required,body.reason)).fetchone()

    @mcp.custom_route('/api/fulfillment/policy', methods=['GET','PUT'])
    async def policy(request):
        try:
            if request.method == 'GET':
                row = await run_in_threadpool(policy_read, UUID(request.query_params.get('product_id','')))
                if not row: raise ValueError('产品不存在')
            else:
                if request.state.user['role'] != 'admin':
                    return JSONResponse({'error':'仅管理员可调整检验放行规则'}, status_code=403)
                row = await run_in_threadpool(policy_save, Policy.model_validate_json(await request.body()), request.state.user['username'])
            return JSONResponse(to_jsonable_python(row))
        except (ValueError, psycopg.Error) as exc: return failure(exc)

    def progress(identifier):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            row = conn.execute('''SELECT w.work_order_id,o.product_id,w.unit,t.good_quantity,t.scrap_quantity,
              COALESCE(q.required,false) AS inspection_required,
              (SELECT COALESCE(sum(accepted),0) FROM quality_lots WHERE work_order_id=w.work_order_id AND status='已确认') AS released,
              (SELECT COALESCE(sum(g.quantity),0) FROM inventory_ledger g JOIN inventory_documents d USING(document_id) JOIN inventory_items i USING(item_id) WHERE d.work_order_id=w.work_order_id AND d.kind='生产入库' AND d.status='已过账' AND i.product_id=o.product_id AND g.reverses_id IS NULL) AS received
              FROM production_work_orders w JOIN orders o USING(order_id) JOIN work_order_totals t USING(work_order_id)
              LEFT JOIN product_quality_policies q ON q.product_id=o.product_id WHERE w.work_order_id=%s''', (identifier,)).fetchone()
            if not row: raise ValueError('工单不存在')
            row['pending_receipt'] = max(0,row['good_quantity']-row['received'])
            return row

    @mcp.custom_route('/api/fulfillment/progress', methods=['GET'])
    async def work_order_progress(request):
        try: return JSONResponse(to_jsonable_python(await run_in_threadpool(progress, UUID(request.query_params.get('work_order_id','')))))
        except (ValueError, psycopg.Error) as exc: return failure(exc)

    @mcp.custom_route('/api/fulfillment/history', methods=['GET'])
    async def history(request):
        def read(identifier):
            with get_connection() as conn:
                return conn.execute('SELECT actor,occurred_at,before_data,after_data FROM fulfillment_changes WHERE record_id=%s ORDER BY change_id DESC LIMIT 100',(str(identifier),)).fetchall()
        try: return JSONResponse(to_jsonable_python(await run_in_threadpool(read,UUID(request.query_params.get('record_id','')))))
        except (ValueError,psycopg.Error) as exc:return failure(exc)
