"""Customer order documents over stable, backwards-compatible execution lines."""
from datetime import date
from decimal import Decimal
from typing import Annotated,Literal
from uuid import UUID
import csv
import io
import json
import psycopg
import sales_lite
from psycopg import sql
from pydantic import BaseModel,ConfigDict,Field,StrictBool,ValidationError,model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from user_management import audit_context

# Match the measurement groups in migration 018's immutable unit catalog.
MEASURED_UNITS={'毫米','厘米','米','平方米','立方米','升','克','千克','吨'}
OrderQuantity=Annotated[Decimal,Field(gt=0,le=2147483647,max_digits=16,decimal_places=6)]
def validate_order_quantity(quantity,unit):
    if unit not in MEASURED_UNITS and quantity!=quantity.to_integral_value():
        raise ValueError('件、套等计数或包装单位的数量须为整数；重量、长度、面积和体积单位支持最多6位小数')

class Line(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    line_id:str|None=Field(default=None,max_length=50)
    product_id:UUID|None=None
    product:str=Field(min_length=1,max_length=100)
    product_model:str|None=Field(default=None,max_length=100)
    quantity:OrderQuantity
    unit:str=Field(min_length=1,max_length=20)
    line_unit_price:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=4)
    discount_percent:Decimal=Field(default=Decimal(0),ge=0,le=100,max_digits=5,decimal_places=2)
    tax_percent:Decimal|None=Field(default=None,ge=0,le=100,max_digits=5,decimal_places=2)
    status:Literal['待生产','生产中','待发运','已交付','已取消','待排产','已排产','已发运','已签收']='待生产'
    due_date:date
    estimated_delivery_date:date|None=None
    actual_delivery_date:date|None=None
    priority:int=Field(default=3,ge=1,le=5)
    remark:str|None=Field(default=None,max_length=10000)
    @model_validator(mode='after')
    def dates(self):
        validate_order_quantity(self.quantity,self.unit)
        if (self.status in ('已交付','已签收'))!=(self.actual_delivery_date is not None):raise ValueError('已交付明细须填写实际交付日期，其他状态须清空实际日期')
        return self

class Document(BaseModel):
    price_reason:str=Field(default="",max_length=500)
    commitment_reason:str=Field(default="",max_length=500)
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    order_id:str|None=Field(default=None,max_length=50)
    version:str|None=Field(default=None,pattern=r'^\d+$')
    customer_id:UUID|None=None
    owner_name:str|None=Field(default=None,max_length=100)
    order_date:date
    payment_terms:str=Field(default='',max_length=10000)
    delivery_address:str=Field(default='',max_length=10000)
    shipping_fee:Decimal|None=Field(default=Decimal(0),ge=0,max_digits=16,decimal_places=2)
    remark:str=Field(default='',max_length=10000)
    items:list[Line]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def dates(self):
        identifiers=[line.line_id for line in self.items if line.line_id]
        if len(identifiers)!=len(set(identifiers)):raise ValueError('订单明细标识不可重复')
        for line in self.items:
            if any(value and value<self.order_date for value in (line.due_date,line.estimated_delivery_date,line.actual_delivery_date)):
                raise ValueError('交付日期不得早于下单日期')
        return self

class Key(BaseModel):
    model_config=ConfigDict(extra='forbid')
    order_id:str=Field(min_length=1,max_length=50)
    version:str=Field(pattern=r'^\d+$')
class Star(Key):is_key_order:StrictBool

ITEMS="""(SELECT jsonb_agg(to_jsonb(o)||jsonb_build_object('line_id',o.order_id,'registered_status',o.status,'registered_date',o.actual_delivery_date,
 'status',f.fulfillment_status,'actual_delivery_date',f.actual_delivery_date,'updated_at',f.changed,
 'shipped',f.shipped,'signed',f.signed,'allocated',f.allocated,'version',o.xmin::text,
 'source_technical_snapshot',(SELECT jsonb_build_object('dn',i.dn,'pressure',i.pressure,'material',i.material,'connection',i.connection,'actuator',i.actuator,'technical_requirements',i.technical_requirements) FROM public.quotation_items i WHERE i.item_id=o.source_quotation_item_id),
 'plan_count',(SELECT count(*) FROM production_plans p WHERE p.order_id=o.order_id),
 'planned_quantity',(SELECT COALESCE(sum(p.quantity),0) FROM production_plans p WHERE p.order_id=o.order_id AND p.status IN ('已确认','已关闭')),
 'work_order_count',(SELECT count(*) FROM production_work_orders w WHERE w.order_id=o.order_id),
 'report_count',(SELECT count(*) FROM production_reports r JOIN production_work_orders w USING(work_order_id) WHERE w.order_id=o.order_id),
 'good_quantity',(SELECT COALESCE(sum(t.good_quantity),0) FROM production_work_orders w JOIN work_order_totals t USING(work_order_id) WHERE w.order_id=o.order_id))
 ORDER BY o.line_number) FROM public.orders o JOIN auth.sales_lines f ON f.line_id=o.order_id WHERE o.sales_order_id=d.order_id) AS items"""

def register_document_routes(mcp,get_connection,register_response,register_filters,csv_cell):
    search="d.order_id,d.customer,d.product,d.product_model,(SELECT string_agg(concat_ws(' ',o.product,o.product_model,o.order_id),' ') FROM public.orders o WHERE o.sales_order_id=d.order_id)"
    equals={'category':'d.status','customer':'d.customer_id::text'}

    def export(params,team):
        conditions,args=register_filters(params,search,equals)
        if team is not None:
            conditions.append('d.customer_id IN (SELECT customer_id FROM customers WHERE owner_name=ANY(%s::text[]))')
            args.append(team)
        where=' WHERE '+' AND '.join(conditions) if conditions else ''
        out=io.StringIO()
        writer=csv.writer(out)
        writer.writerow(['订单编号','客户','履约阶段','已发运','已签收','承诺交付','实际交付','最近更新','含税总额','来源报价'])
        with get_connection() as conn:
            for row in conn.execute("""SELECT d.order_id,d.customer,d.status,d.shipped,d.signed,d.due_date,
                    d.actual_delivery_date,d.updated_at,d.grand_total,q.quotation_number
                    FROM auth.sales_documents d LEFT JOIN quotations q ON q.quotation_id=d.source_quotation_id"""
                    +where+' ORDER BY d.order_date DESC,d.order_id',args):
                writer.writerow([csv_cell(v) for v in row.values()])
        return out.getvalue().encode('utf-8-sig')

    @mcp.custom_route('/api/sales-orders',methods=['GET'])
    async def listing(request):
        if request.query_params.get('export')=='1':
            content=await run_in_threadpool(export,request.query_params,request.state.user.get('sales_owners'))
            return Response(content,media_type='text/csv',headers={'Content-Disposition':'attachment; filename="sales-orders.csv"','Cache-Control':'no-store'})
        return await register_response(request,query='d.*',detail_query='d.*,'+ITEMS,source='auth.sales_documents d',key='d.order_id',
            selected_value='public.resolve_sales_order(%s)',sort='d.order_date DESC,d.order_id',
            search=search,equals=equals,choices={'categories':'d.status'})

    def mutate(method,body,user,light=False):
        if light and method not in ('POST','PUT'):
            raise ValueError('请在完整 ERP 中维护订单标记或取消订单')
        with get_connection() as conn:
            sales_lite.configure(conn,light)
            audit_context(conn,user,'维护销售订单','订单表头及产品明细维护')
            from sales_access import check
            if method!='POST':check(conn,user,'order',body.order_id)
            if method in ('POST','PUT'):check(conn,user,'customer',body.customer_id)
            conn.execute('SELECT public.inventory_lock_for_write()')
            header=None
            if method!='POST':
                header=conn.execute('SELECT * FROM public.sales_order_headers WHERE order_id=%s FOR UPDATE',(body.order_id,)).fetchone()
                if not header or str(header['version'])!=body.version:raise ValueError('订单已被修改或删除，请刷新后重试，输入已保留')
            if method=='DELETE':
                if header['source_quotation_id']:raise ValueError('报价来源订单须保留追溯，请通过明细状态维护')
                conn.execute('DELETE FROM public.orders WHERE sales_order_id=%s',(body.order_id,))
                return body.order_id
            if method=='PATCH':
                conn.execute('UPDATE public.orders SET is_key_order=%s WHERE sales_order_id=%s',(body.is_key_order,body.order_id))
                return body.order_id
            if method=='POST' and (body.order_id or body.version or any(line.line_id for line in body.items)):raise ValueError('订单及明细编号由系统生成')
            if method=='POST' and body.customer_id is None:raise ValueError('新增订单须选择客户档案')
            previous={}
            if header:
                rows=conn.execute('SELECT * FROM public.orders WHERE sales_order_id=%s ORDER BY line_number FOR UPDATE',
                                  (body.order_id,)).fetchall()
                previous={r['order_id']:r for r in rows}
                if light:
                    status=conn.execute('SELECT status FROM auth.sales_documents WHERE order_id=%s',
                                        (body.order_id,)).fetchone()['status']
                    sales_lite.guard_edit(body,header,previous,status)
                    for row in conn.execute('SELECT line_id,fulfillment_status,actual_delivery_date AS fulfilled_on '
                                            'FROM auth.sales_lines WHERE sales_order_id=%s',(body.order_id,)):
                        previous[row['line_id']].update(row)
            identifiers={line.line_id for line in body.items if line.line_id}
            if not identifiers<=previous.keys():raise ValueError('订单明细不存在或不属于当前单据')
            mode=header['pricing_mode'] if header else 'standard'
            from sales_flow import event, price_info
            rules=conn.execute("SELECT discount_limit,require_bom FROM auth.sales_config").fetchone()
            changes=[]
            identifier=body.order_id
            # New and changed lines first; delete removed lines after so the document remains nonempty.
            for line in body.items:
                values=line.model_dump(exclude={'line_id','line_unit_price','discount_percent','tax_percent'})
                values.update(customer_id=body.customer_id,owner_name=body.owner_name,order_date=body.order_date)
                if mode=='standard':values.update(line_unit_price=line.line_unit_price,discount_percent=line.discount_percent,tax_percent=line.tax_percent)
                else:values['unit_price']=line.line_unit_price
                prior=previous.get(line.line_id)
                if light:
                    sales_lite.guard_fulfillment(line,prior)
                    if prior:
                        values.update(status=prior['status'],actual_delivery_date=prior['actual_delivery_date'])
                elif line.status in ('待排产','已排产','已发运','已签收'):
                    if not prior:raise ValueError('履约阶段由来源单据更新')
                    values.update(status=prior['status'],actual_delivery_date=prior['actual_delivery_date'])
                if mode=='standard' and not (header and header['source_quotation_id']):
                    if line.line_unit_price is None or line.tax_percent is None:raise ValueError('请填写未税原价与税率，免税请明确填 0')
                    if not prior or any(prior[k]!=values[k] for k in ('customer_id','product_id','line_unit_price','discount_percent','tax_percent')):
                        limit=rules['discount_limit']
                        if not line.product_id and (rules['require_bom'] or limit is not None):raise ValueError('请选择产品档案')
                        if light and rules['require_bom']:
                            sales_lite.check_bom(conn,line,body.customer_id)
                        price=price_info(conn,line.product_id,body.customer_id,'CNY')
                        net=line.line_unit_price*(100-line.discount_percent)
                        if not light and ((limit is not None and line.discount_percent>limit) or
                            (price['floor'] is not None and net<100*price['floor'])):
                            raise ValueError('低于底价或折扣超限，请从产品报价申请特价审批后转单')
                        base=prior['line_unit_price'] if prior else price['price']
                        if base is not None and base!=line.line_unit_price:
                            if not body.price_reason:raise ValueError('修改单价请填写调价原因')
                            changes.append(dict(product=line.product,before=base,after=line.line_unit_price))
                if line.line_id:
                    if prior['due_date']!=line.due_date:
                        if not body.commitment_reason.strip():raise ValueError('修改承诺交期请填写原因')
                        event(conn,'line',line.line_id,'人工承诺',user['username'],before=prior['due_date'],after=line.due_date,reason=body.commitment_reason)
                    assignment=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in values)
                    conn.execute(sql.SQL('UPDATE public.orders SET {} WHERE order_id=%s').format(assignment),[*values.values(),line.line_id])
                else:
                    if header and header['source_quotation_id']:raise ValueError('报价转单保留原产品行，不可新增或移除成交明细')
                    if mode=='legacy':raise ValueError('历史单产品订单保持原计价口径；多产品业务请新建销售订单')
                    values.update(sales_order_id=identifier,pricing_mode=mode)
                    names=sql.SQL(',').join(map(sql.Identifier,values))
                    row=conn.execute(sql.SQL('INSERT INTO public.orders({}) VALUES({}) RETURNING order_id').format(names,sql.SQL(',').join(sql.Placeholder() for _ in values)),list(values.values())).fetchone()
                    identifier=identifier or row['order_id']
            removed=previous.keys()-identifiers
            if removed and header and header['source_quotation_id']:raise ValueError('报价转单保留原产品行，不可移除成交明细')
            for removed_id in removed:conn.execute('DELETE FROM public.orders WHERE order_id=%s',(removed_id,))
            conn.execute('UPDATE public.sales_order_headers SET payment_terms=%s,delivery_address=%s,shipping_fee=%s,remark=%s WHERE order_id=%s',
                (body.payment_terms,body.delivery_address,body.shipping_fee,body.remark,identifier))
            if changes:event(conn,'order',identifier,'手工调价',user['username'],changes=changes,reason=body.price_reason)
            if method=='POST':
                from sales_flow import auto_plans
                auto_plans(conn,identifier,user)
            return identifier

    @mcp.custom_route('/api/sales-orders',methods=['POST','PUT','PATCH','DELETE'])
    async def write(request):
        try:
            body={'POST':Document,'PUT':Document,'PATCH':Star,'DELETE':Key}[request.method].model_validate_json(await request.body())
            if request.method=='PUT' and (not body.order_id or not body.version):raise ValueError('修改订单须提供编号及版本')
            result=await run_in_threadpool(mutate,request.method,body,request.state.user,sales_lite.enabled(request))
            return JSONResponse({'order_id':result},status_code=201 if request.method=='POST' else 200)
        except ValidationError as exc:
            issue=exc.errors()[0];return JSONResponse({'error':str(issue.get('ctx',{}).get('error') or '订单字段无效：'+'.'.join(map(str,issue['loc'])))},status_code=422)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:
            from sales_flow import record_credit_block,rejection
            await run_in_threadpool(record_credit_block,get_connection,request.state.user['username'],
                                    body.order_id or getattr(body,'customer_id',None),exc.diag.message_primary)
            return JSONResponse(rejection(exc.diag.message_primary),status_code=409)
        except psycopg.IntegrityError:return JSONResponse({'error':'客户或产品关联无效，或明细已有报价、计划、工单及库存引用，无法移除'},status_code=409)
        except (psycopg.errors.DeadlockDetected,psycopg.errors.SerializationFailure):return JSONResponse({'error':'订单正在被修改，请刷新后重试，输入已保留'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'订单保存失败，请检查业务服务及迁移031，输入已保留'},status_code=503)

def legacy_commercial(remark):
    """Recognize only the historic conversion envelope; keep ordinary remarks intact."""
    try:
        value=json.loads(remark or '')
        if isinstance(value,dict) and isinstance(value.get('报价单'),str) and '版本' in value and '报价单运费' in value:
            return {k:value[k] for k in ('报价单','版本','税率','付款条件','交货地点','报价单运费','技术要求','DN','压力','材质','连接','驱动') if k in value}
    except (ValueError,TypeError):pass
    return None
