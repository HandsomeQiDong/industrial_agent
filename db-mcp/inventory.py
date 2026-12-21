"""Inventory documents share PostgreSQL posting rules with MCP table operations."""
import base64
import binascii
import csv
import io
from datetime import date,datetime,timezone,timedelta
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID, uuid4
from product_bom import expand_bom
from products import classification_filter

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

KINDS=('期初入库','采购入库','生产入库','其他入库','生产领料','生产退料','销售出库','其他出库','货架移位','盘点调整')
Quantity=Annotated[Decimal,Field(ge=0,max_digits=18,decimal_places=6)]
class Form(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class RackForm(Form):
    rack_name:str=Field(min_length=1,max_length=100)
    is_active:StrictBool=True
    remark:str=Field(default='',max_length=2000)
class ItemForm(Form):
    product_id:UUID|None=None
    item_name:str=Field(min_length=1,max_length=100)
    model:str=Field(default='',max_length=100)
    category:Literal['原材料','半成品','成品']
    sourcing:Literal['外购','自制','外购/自制','仅存量']='外购'
    unit:str=Field(min_length=1,max_length=20)
    quantity_precision:int=Field(default=0,ge=0,le=6,strict=True)
    batch_tracked:StrictBool=True
    default_rack_id:UUID|None=None
    is_active:StrictBool=True
    remark:str=Field(default='',max_length=2000)
class BatchForm(Form):
    item_id:UUID
    supplier_name:str=Field(default='',max_length=100)
    supplier_batch:str=Field(default='',max_length=100)
    furnace_number:str=Field(default='',max_length=100)
    received_date:date=Field(default_factory=lambda:datetime.now(timezone(timedelta(hours=8))).date())
    remark:str=Field(default='',max_length=2000)
class InputAllocation(Form):
    issue_ledger_id:UUID
    quantity:Quantity
class InventoryLine(Form):
    line_id:UUID=Field(default_factory=uuid4)
    item_id:UUID
    rack_id:UUID
    batch_id:UUID|None=None
    to_rack_id:UUID|None=None
    quantity:Quantity
    expected_quantity:Quantity|None=None
    expected_version:str|None=Field(default=None,pattern=r'^\d+$')
    source_ledger_id:UUID|None=None
    inputs:list[InputAllocation]=Field(default_factory=list,max_length=100)
    remark:str=Field(default='',max_length=500)
class DocumentForm(Form):
    purchase_id:UUID|None=None
    kind:Literal['期初入库','采购入库','生产入库','其他入库','生产领料','生产退料','销售出库','其他出库','货架移位','盘点调整']
    business_date:date
    order_id:str|None=Field(default=None,max_length=50)
    work_order_id:UUID|None=None
    remark:str=Field(default='',max_length=2000)
    lines:list[InventoryLine]=Field(min_length=1,max_length=100)
class DocumentAction(Form):
    document_id:UUID
    version:str=Field(pattern=r'^\d+$')
    action:Literal['post','reverse','delete']
    reason:str=Field(default='',max_length=2000)
class AttachmentForm(Form):
    batch_id:UUID
    file_name:str=Field(min_length=1,max_length=200)
    content:str=Field(max_length=6990512)

MODELS={'items':ItemForm,'racks':RackForm,'batches':BatchForm,'documents':DocumentForm}
KEYS={'items':'item_id','racks':'rack_id','batches':'batch_id','documents':'document_id'}
SOURCES={
 'items':("inventory_items i JOIN products p USING(product_id) LEFT JOIN inventory_racks r ON r.rack_id=i.default_rack_id", "i.*,p.category_id AS product_category_id,COALESCE(public.product_category_path(p.category_id),'未分类') AS product_category_path,i.is_active AS stock_is_active,(i.is_active AND p.is_active AND p.can_stock) AS is_active,i.version::text AS version,r.rack_name,public.inventory_item_used(i.item_id) AS used",'i.item_id','i.item_code,i.item_name,i.model',{'category':'i.category','active':"CASE WHEN i.is_active AND p.is_active AND p.can_stock THEN '1' ELSE '0' END",'tracked':"CASE WHEN i.batch_tracked THEN '1' ELSE '0' END"}),
 'racks':('inventory_racks r','r.*,r.version::text AS version','r.rack_id','r.rack_code,r.rack_name',{'active':"CASE WHEN r.is_active THEN '1' ELSE '0' END"}),
 'batches':('inventory_batches b JOIN inventory_items i USING(item_id)','b.*,b.version::text AS version,i.item_name,i.model,i.unit,EXISTS(SELECT 1 FROM inventory_ledger g WHERE g.batch_id=b.batch_id) AS used','b.batch_id','b.batch_code,i.item_code,i.item_name,i.model,b.supplier_batch,b.furnace_number,b.supplier_name',{'item':'b.item_id::text'}),
 'documents':('inventory_documents d LEFT JOIN production_work_orders w USING(work_order_id)',"d.*,d.version::text AS version,w.work_order_number",'d.document_id','d.document_number,d.remark,d.order_id,w.work_order_number',{'kind':'d.kind','status':'d.status','work_order':'d.work_order_id::text','purchase':'d.purchase_id::text','order':'d.order_id'}),
 'balances':('inventory_balances b JOIN inventory_items i USING(item_id) JOIN inventory_racks r USING(rack_id) LEFT JOIN inventory_batches t USING(batch_id)',"b.*,b.version::text AS version,i.item_code,i.item_name,i.model,i.unit,i.category,i.batch_tracked,r.rack_name,t.batch_code,t.supplier_batch,t.furnace_number",'b.balance_id','i.item_code,i.item_name,i.model,r.rack_name,t.batch_code,t.supplier_batch,t.furnace_number',{'category':'i.category','rack':'b.rack_id::text','item':'b.item_id::text','batch':'b.batch_id::text'}),
 'ledger':('inventory_ledger g JOIN inventory_items i USING(item_id) JOIN inventory_racks r USING(rack_id) LEFT JOIN inventory_batches b USING(batch_id) JOIN inventory_documents d USING(document_id)',"g.*,g.item_snapshot->>'item_code' AS item_code,g.item_snapshot->>'item_name' AS item_name,g.item_snapshot->>'model' AS model,g.item_snapshot->>'unit' AS unit,r.rack_name,b.batch_code,d.document_number,d.kind,d.business_date,d.status,d.work_order_id,d.order_id",'g.ledger_id','d.document_number,i.item_code,i.item_name,i.model,r.rack_name,b.batch_code',{'item':'g.item_id::text','batch':'g.batch_id::text','work_order':'d.work_order_id::text','kind':'d.kind'})
}

def save_inventory(conn,resource,method,payload,actor):
    if resource not in MODELS:raise ValueError('不支持的库存资料')
    data=dict(payload);key=KEYS[resource];identifier=data.pop(key,None);version=data.pop('version',None)
    body=MODELS[resource].model_validate(data)
    conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
    # Same ordering for HTTP and dedicated MCP writes; SQL triggers also acquire this lock.
    conn.execute('SELECT public.inventory_lock_for_write()')
    if method=='PUT':
        row=conn.execute(sql.SQL('SELECT version FROM public.inventory_{} WHERE {}=%s FOR UPDATE').format(sql.SQL(resource),sql.Identifier(key)),(identifier,)).fetchone()
        if not row or str(row['version'])!=str(version):raise ValueError('资料已被修改或删除，请刷新后重试；输入已保留')
    values=body.model_dump();values={k:Jsonb(to_jsonable_python(v)) if k=='lines' else v for k,v in values.items()}
    if method=='POST':
        # Caller-supplied IDs are only accepted through the document idempotency key.
        if resource=='documents' and identifier:
            existing=conn.execute('SELECT *,version::text AS version FROM public.inventory_documents WHERE document_id=%s',(UUID(str(identifier)),)).fetchone()
            if existing:
                expected=body.model_dump(mode='json')
                if all(to_jsonable_python(existing[k])==v for k,v in expected.items()) and existing['status']!='已冲销':return existing
                raise ValueError('该请求编号已被使用，请刷新列表，不能用重试覆盖其他内容')
            values[key]=UUID(str(identifier))
        statement=sql.SQL('INSERT INTO public.inventory_{} ({}) VALUES ({}) RETURNING *,version::text AS version').format(sql.SQL(resource),sql.SQL(',').join(map(sql.Identifier,values)),sql.SQL(',').join([sql.Placeholder()]*len(values)))
        params=list(values.values())
    else:
        assignments=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in values)
        statement=sql.SQL('UPDATE public.inventory_{} SET {} WHERE {}=%s RETURNING *,version::text AS version').format(sql.SQL(resource),assignments,sql.Identifier(key));params=[*values.values(),identifier]
    return conn.execute(statement,params).fetchone()

def act_inventory(conn,body,actor):
    conn.execute("SELECT set_config('app.actor',%s,true)",(actor,));conn.execute('SELECT public.inventory_lock_for_write()')
    row=conn.execute('SELECT * FROM public.inventory_documents WHERE document_id=%s FOR UPDATE',(body.document_id,)).fetchone()
    if not row or str(row['version'])!=body.version:raise ValueError('单据已被修改，请刷新后重试，不能重复过账')
    if body.action=='delete':
        conn.execute('DELETE FROM public.inventory_documents WHERE document_id=%s',(body.document_id,));return {'document_id':str(body.document_id)}
    return conn.execute('UPDATE public.inventory_documents SET status=%s,reason=%s WHERE document_id=%s RETURNING *,version::text AS version',('已过账' if body.action=='post' else '已冲销',body.reason,body.document_id)).fetchone()

def register_inventory_routes(mcp,get_connection,register_response,register_filters,csv_cell):
    def inventory_filters(name,params):
        _,_,_,search,equals=SOURCES[name]
        filters,values=register_filters(params,search,equals,('b.quantity>0',) if name=='balances' and params.get('zeros')!='1' else ())
        if name=='items' and params.get('product_category_id'):
            expression,bound=classification_filter(params['product_category_id']);filters.append(expression);values.extend(bound)
        return filters,values
    def error(exc):
        if isinstance(exc,psycopg.errors.InsufficientPrivilege):return JSONResponse({'error':exc.diag.message_primary},status_code=403)
        if isinstance(exc,ValidationError):return JSONResponse({'error':'库存字段无效：'+'.'.join(map(str,exc.errors()[0]['loc']))},status_code=422)
        if isinstance(exc,(ValueError,binascii.Error)):return JSONResponse({'error':str(exc)},status_code=409)
        if isinstance(exc,psycopg.errors.CheckViolation):return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '数量、精度或必填资料不符合库存规则'},status_code=409)
        if isinstance(exc,(psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected)):return JSONResponse({'error':'库存同时发生变更，请刷新后重试；本次操作未记账'},status_code=409)
        if isinstance(exc,psycopg.IntegrityError):return JSONResponse({'error':'资料重复、来源不存在或已被业务引用，请核对后重试'},status_code=409)
        if isinstance(exc,psycopg.DataError):return JSONResponse({'error':'数量或标识格式无效，请检查数值范围和小数位'},status_code=422)
        return JSONResponse({'error':'库存操作失败，请检查连接和迁移021'},status_code=503)
    def mutation(resource,method,payload,actor):
        with get_connection() as conn:return save_inventory(conn,resource,method,payload,actor)
    def action(payload,actor):
        body=DocumentAction.model_validate(payload)
        with get_connection() as conn:return act_inventory(conn,body,actor)

    @mcp.custom_route('/api/inventory/options',methods=['GET'])
    async def options(request):return JSONResponse({'kinds':KINDS,'categories':['原材料','半成品','成品'],'sourcing':['外购','自制','外购/自制'],'warehouse_name':'主仓库'})

    def requirements(identifier):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            work=conn.execute('SELECT * FROM production_work_orders WHERE work_order_id=%s',(UUID(identifier),)).fetchone()
            if not work:raise ValueError('工单不存在')
            bom=conn.execute('SELECT * FROM product_boms WHERE bom_id=%s',(work['bom_id'],)).fetchone()
            if not bom:raise ValueError('工单未关联BOM')
            # Issue direct children. Exploding both stocked assemblies and their children would double count.
            rows=[r for r in expand_bom(bom,Decimal(work['quantity']))['rows'] if r['level']==1]
            unlinked=[r['material_name'] for r in rows if not r.get('item_id')]
            grouped={}
            for row in rows:
                if row.get('item_id'):grouped[row['item_id']]=grouped.get(row['item_id'],Decimal(0))+Decimal(row['required_quantity'])
            result=[]
            for identifier,required in grouped.items():
                item=conn.execute('SELECT * FROM inventory_items WHERE item_id=%s',(identifier,)).fetchone()
                issued=conn.execute("SELECT COALESCE(-sum(g.quantity),0) AS n FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.work_order_id=%s AND g.item_id=%s AND d.status='已过账' AND g.reverses_id IS NULL AND d.kind IN ('生产领料','生产退料')",(work['work_order_id'],identifier)).fetchone()['n']
                from decimal import ROUND_CEILING
                suggested=max(Decimal(0),required-issued).quantize(Decimal(1).scaleb(-item['quantity_precision']),rounding=ROUND_CEILING)
                available=conn.execute('SELECT COALESCE(sum(quantity),0) AS n FROM inventory_balances WHERE item_id=%s',(identifier,)).fetchone()['n']
                incoming=conn.execute('''SELECT COALESCE(sum(GREATEST(0,(l->>'quantity')::numeric-(SELECT COALESCE(sum(g.quantity),0) FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.purchase_id=p.purchase_id AND g.item_id=%s AND d.status='已过账' AND g.reverses_id IS NULL))),0) AS n FROM purchase_orders p CROSS JOIN LATERAL jsonb_array_elements(p.lines) l WHERE p.status='已确认' AND (l->>'item_id')::uuid=%s''',(identifier,identifier)).fetchone()['n']
                result.append({'item':item,'required':required,'net_issued':issued,'suggested':suggested,'on_hand':available,'shortage':max(Decimal(0),suggested-available),'in_transit':incoming,'net_shortage':max(Decimal(0),suggested-available-incoming)})
            return {'items':result,'unlinked':unlinked,'basis':'工单BOM顶层子件；理论数量扣除本工单已领未退数量，不自动扣库存'}
    def finished_goods(params):
        inbound=params['kind']=='生产入库'
        source=UUID(params['work_order_id']) if inbound else params['order_id']
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            match='work_order_id=%s' if inbound else 'order_id=%s'
            draft=conn.execute(f"""SELECT *,version::text AS version FROM inventory_documents
                WHERE kind=%s AND {match} AND status='草稿' ORDER BY created_at LIMIT 1""",(params['kind'],source)).fetchone()
            if draft:return dict(draft=draft)
            if inbound:
                row=conn.execute("""SELECT o.product_id,w.product,w.unit,o.customer,o.order_id,
                    t.good_quantity-coalesce((SELECT sum(l.quantity) FROM inventory_documents d
                    JOIN inventory_ledger l USING(document_id) JOIN inventory_items i ON i.item_id=l.item_id
                    WHERE d.work_order_id=w.work_order_id AND d.kind='生产入库' AND d.status='已过账'
                    AND l.reverses_id IS NULL AND i.category='成品'),0) remaining
                    FROM production_work_orders w JOIN work_order_totals t USING(work_order_id)
                    JOIN orders o ON o.order_id=w.order_id WHERE w.work_order_id=%s AND w.status<>'已取消'""",(source,)).fetchone()
            else:
                row=conn.execute("""SELECT product_id,product,unit,customer,line_id AS order_id,quantity-shipped remaining
                    FROM auth.sales_lines WHERE line_id=%s AND stage<5""",(source,)).fetchone()
            if not row or row['remaining']<=0:raise ValueError('来源无剩余可办理数量，请核对已过账单据')
            item=conn.execute("""SELECT * FROM inventory_items WHERE product_id=%s AND unit=%s
               AND category='成品' AND is_active""",(row['product_id'],row['unit'])).fetchone()
            return dict(**row,item=item)

    @mcp.custom_route('/api/inventory/requirements',methods=['GET'])
    async def material_requirements(request):
        try:
            params=request.query_params
            if params.get('kind') in ('生产入库','销售出库'):
                result=await run_in_threadpool(finished_goods,params)
            else:result=await run_in_threadpool(requirements,params.get('work_order_id',''))
            return JSONResponse(to_jsonable_python(result))
        except KeyError:return error(ValueError('请选择来源订单或工单'))
        except (psycopg.Error,ValueError) as exc:return error(exc)

    for resource in SOURCES:
        def make_list(name):
            async def listing(request):
                source,columns,key,search,equals=SOURCES[name]
                base=("b.quantity>0",) if name=='balances' and request.query_params.get('zeros')!='1' else ()
                sort={'items':'i.updated_at DESC,i.item_id','racks':'r.rack_name,r.rack_id','batches':'b.created_at DESC,b.batch_id','documents':'d.business_date DESC,d.created_at DESC,d.document_id','balances':'i.item_name,i.model,r.rack_name,t.batch_code,b.balance_id','ledger':'g.created_at DESC,g.ledger_id DESC'}[name]
                return await register_response(request,query=columns,source='public.'+source,key=key+'::text',sort=sort,search=search,equals=equals,base_filters=base,choices={},filter_builder=lambda params:inventory_filters(name,params))
            return listing
        mcp.custom_route('/api/inventory/'+resource,methods=['GET'])(make_list(resource))
    for resource in MODELS:
        def make_write(name):
            async def write(request):
                try:
                    payload=await request.json()
                    if not isinstance(payload,dict):raise ValueError('请提交有效表单')
                    result=await run_in_threadpool(mutation,name,request.method,payload,request.state.user['username'])
                    return JSONResponse(to_jsonable_python(result),status_code=201 if request.method=='POST' else 200)
                except (psycopg.Error,ValueError) as exc:return error(exc)
            return write
        mcp.custom_route('/api/inventory/'+resource,methods=['POST','PUT'])(make_write(resource))

    @mcp.custom_route('/api/inventory/documents',methods=['PATCH'])
    async def document_action(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(action,await request.json(),request.state.user['username'])))
        except (psycopg.Error,ValueError) as exc:return error(exc)

    def export(resource,params):
        if resource not in SOURCES:raise ValueError('导出对象无效')
        source,columns,key,search,equals=SOURCES[resource]
        filters,values=inventory_filters(resource,params)
        headings={
         'items':[('item_code','物料编号'),('item_name','物料名称'),('model','型号'),('product_category_path','产品分类'),('category','库存属性'),('unit','单位'),('quantity_precision','数量精度'),('batch_tracked','批次管理'),('is_active','启用'),('remark','备注')],
         'racks':[('rack_code','货架编号'),('rack_name','货架名称'),('is_active','启用'),('remark','备注')],
         'batches':[('batch_code','批次号'),('item_name','物料'),('model','型号'),('supplier_name','来源单位'),('supplier_batch','供应商批号'),('furnace_number','炉号'),('received_date','收货日期'),('remark','备注')],
         'documents':[('document_number','单据编号'),('kind','业务类型'),('business_date','业务日期'),('status','状态'),('work_order_number','工单'),('order_id','订单'),('created_by','制单人'),('posted_at','过账时间'),('reason','冲销原因'),('remark','备注')],
         'balances':[('item_code','物料编号'),('item_name','物料'),('model','型号'),('category','类别'),('rack_name','货架'),('batch_code','批次号'),('quantity','现存数量'),('unit','单位'),('supplier_batch','供应商批号'),('furnace_number','炉号')],
         'ledger':[('document_number','单据编号'),('business_date','业务日期'),('kind','类型'),('status','单据状态'),('item_code','物料编号'),('item_name','物料'),('rack_name','货架'),('batch_code','批次'),('quantity','变动数量'),('balance_after','变动后数量'),('unit','单位'),('created_by','操作人'),('created_at','实际记账时间')]
        }[resource]
        output=io.StringIO(newline='');writer=csv.writer(output,quoting=csv.QUOTE_ALL);writer.writerow([label for _,label in headings])
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            with conn.cursor(name='inventory_export') as cursor:
                cursor.execute(f'SELECT {columns} FROM public.{source}'+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY '+key,values)
                for row in cursor:writer.writerow([csv_cell(row[k]) for k,_ in headings])
        return ('\ufeff'+output.getvalue()).encode('utf-8')
    @mcp.custom_route('/api/inventory/export',methods=['GET'])
    async def download(request):
        try:content=await run_in_threadpool(export,request.query_params.get('resource','balances'),request.query_params)
        except (psycopg.Error,ValueError) as exc:return error(exc)
        return Response(content,media_type='text/csv',headers={'Content-Disposition':"attachment; filename=inventory.csv; filename*=UTF-8''"+quote('库存资料.csv'),'Cache-Control':'no-store'})

    def workspace(params):
        batch=UUID(params['batch_id']) if params.get('batch_id') else None
        doc=UUID(params['document_id']) if params.get('document_id') else None
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            if doc:
                record=conn.execute('SELECT d.*,d.version::text AS version,w.work_order_number FROM inventory_documents d LEFT JOIN production_work_orders w USING(work_order_id) WHERE document_id=%s',(doc,)).fetchone()
                if not record:raise ValueError('单据不存在')
                changes=conn.execute("SELECT action,actor,before_data->>'status' AS before_status,after_data->>'status' AS after_status,after_data->>'reason' AS reason,created_at FROM inventory_changes WHERE entity='inventory_documents' AND record_id=%s ORDER BY change_id DESC LIMIT 100",(doc,)).fetchall()
                # These lookups are scoped to the <=100 document lines, never a global capped catalog.
                ids=[str(x['item_id']) for x in record['lines']]
                items=conn.execute('SELECT * FROM inventory_items WHERE item_id=ANY(%s::uuid[])',(ids,)).fetchall()
                racks=conn.execute("SELECT * FROM inventory_racks WHERE rack_id=ANY(%s::uuid[])",([v for x in record['lines'] for v in (x.get('rack_id'),x.get('to_rack_id')) if v],)).fetchall()
                batches=conn.execute('SELECT * FROM inventory_batches WHERE batch_id=ANY(%s::uuid[])',([x['batch_id'] for x in record['lines'] if x.get('batch_id')],)).fetchall()
                return {'document':record,'changes':changes,'items':items,'racks':racks,'batches':batches}
            if not batch:raise ValueError('请选择批次')
            record=conn.execute('SELECT b.*,i.item_name,i.item_code,i.model,i.unit FROM inventory_batches b JOIN inventory_items i USING(item_id) WHERE batch_id=%s',(batch,)).fetchone()
            if not record:raise ValueError('批次不存在')
            # Both directions, across multiple production stages. UNION deduplicates cycles.
            def lineage(direction):
                own='a' if direction=='up' else 'z';other='z' if direction=='up' else 'a'
                return conn.execute(f'''WITH RECURSIVE edges AS (
                  SELECT a.batch_id AS input_batch,z.batch_id AS output_batch,t.quantity,a.item_snapshot->>'unit' AS input_unit,a.item_snapshot->>'item_name' AS input_name,
                         di.document_number AS issue_number,di.document_id AS issue_document_id,do_.document_number AS receipt_number,do_.document_id AS receipt_document_id,do_.work_order_id
                  FROM inventory_trace_links t JOIN inventory_ledger a ON a.ledger_id=t.input_ledger_id JOIN inventory_ledger z ON z.ledger_id=t.output_ledger_id
                  JOIN inventory_documents di ON di.document_id=a.document_id JOIN inventory_documents do_ ON do_.document_id=z.document_id WHERE di.status='已过账' AND do_.status='已过账'
                 ), walk(batch_id) AS (SELECT %s::uuid UNION SELECT e.{'input_batch' if direction=='up' else 'output_batch'} FROM edges e JOIN walk w ON e.{'output_batch' if direction=='up' else 'input_batch'}=w.batch_id WHERE e.{'input_batch' if direction=='up' else 'output_batch'} IS NOT NULL)
                 SELECT e.*,ib.batch_code AS input_batch_code,ob.batch_code AS output_batch_code,w.work_order_number FROM edges e LEFT JOIN inventory_batches ib ON ib.batch_id=e.input_batch LEFT JOIN inventory_batches ob ON ob.batch_id=e.output_batch LEFT JOIN production_work_orders w USING(work_order_id)
                 WHERE e.{'output_batch' if direction=='up' else 'input_batch'} IN(SELECT batch_id FROM walk) ORDER BY receipt_number,input_batch_code LIMIT 201''',(batch,)).fetchall()
            upstream=lineage('up');downstream=lineage('down')
            family={str(batch)}|{str(e[k]) for e in upstream+downstream for k in ('input_batch','output_batch') if e[k]}
            ledger=conn.execute('''SELECT g.*,b.batch_code,d.document_number,d.business_date,d.kind,d.status,d.order_id,o.customer,w.work_order_number,r.rack_name FROM inventory_ledger g JOIN inventory_documents d USING(document_id) LEFT JOIN inventory_batches b USING(batch_id) LEFT JOIN orders o ON o.order_id=d.order_id LEFT JOIN production_work_orders w USING(work_order_id) JOIN inventory_racks r USING(rack_id) WHERE g.batch_id=ANY(%s::uuid[]) ORDER BY g.created_at DESC,g.ledger_id LIMIT 201''',(list(family),)).fetchall()
            attachments=conn.execute('SELECT attachment_id,file_name,file_type,octet_length(content) AS size,created_by,created_at FROM inventory_attachments WHERE batch_id=%s ORDER BY created_at DESC',(batch,)).fetchall()
            # A missing production input allocation is visible, never asserted to be a complete genealogy.
            incomplete=conn.execute("SELECT count(*) AS n FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE g.batch_id=%s AND d.kind='生产入库' AND d.status='已过账' AND NOT EXISTS(SELECT 1 FROM inventory_trace_links t WHERE t.output_ledger_id=g.ledger_id)",(batch,)).fetchone()['n']
            return {'batch':record,'upstream':upstream,'downstream':downstream,'ledger':ledger,'attachments':attachments,'unallocated_receipts':incomplete,'limit':200}
    @mcp.custom_route('/api/inventory/workspace',methods=['GET'])
    async def details(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(workspace,request.query_params)),headers={'Cache-Control':'no-store'})
        except (psycopg.Error,ValueError,KeyError) as exc:return error(exc)

    def upload(body,actor):
        content=base64.b64decode(body.content,validate=True)
        if not 0<len(content)<=5242880:raise ValueError('附件须为5MB以内的PDF、PNG或JPEG')
        kind='application/pdf' if content.startswith(b'%PDF-') else 'image/png' if content.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if content.startswith(b'\xff\xd8\xff') else None
        if not kind:raise ValueError('附件格式须为PDF、PNG或JPEG')
        name=body.file_name.replace('\\','/').split('/')[-1].replace('\r','').replace('\n','')
        with get_connection() as conn:
            conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
            return conn.execute('SELECT public.inventory_attach(%s,%s,%s,%s) AS attachment_id',(body.batch_id,name,kind,content)).fetchone()
    @mcp.custom_route('/api/inventory/attachments',methods=['POST','GET'])
    async def attachment(request):
        try:
            if request.method=='POST':return JSONResponse(to_jsonable_python(await run_in_threadpool(upload,AttachmentForm.model_validate_json(await request.body()),request.state.user['username'])),status_code=201)
            def read():
                with get_connection() as conn:return conn.execute('SELECT file_name,file_type,content FROM inventory_attachments WHERE attachment_id=%s',(UUID(request.query_params.get('attachment_id','')),)).fetchone()
            row=await run_in_threadpool(read)
            if not row:return JSONResponse({'error':'附件不存在'},status_code=404)
            return Response(bytes(row['content']),media_type=row['file_type'],headers={'Content-Disposition':"attachment; filename=attachment; filename*=UTF-8''"+quote(row['file_name']),'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
        except (psycopg.Error,ValueError) as exc:return error(exc)
