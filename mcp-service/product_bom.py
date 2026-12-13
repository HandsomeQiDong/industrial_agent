"""Product BOM documents, version lifecycle and material requirement expansion."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_CEILING, localcontext
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

Quantity = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=6)]
Nonnegative = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6)]


class BomLine(BaseModel):
    item_id: UUID | None = None
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    line_id: UUID = Field(default_factory=uuid4)
    parent_line_id: UUID | None = None
    material_code: str = Field(min_length=1, max_length=50)
    material_name: str = Field(min_length=1, max_length=100)
    model: str = Field(default='', max_length=100)
    kind: Literal['原材料', '外购件', '自制件'] = '外购件'
    quantity: Quantity = Decimal(1)
    unit: str = Field(default='件', min_length=1, max_length=20)
    loss_percent: Annotated[Decimal, Field(ge=0, le=100, decimal_places=4)] = Decimal(0)
    fixed_loss: Nonnegative = Decimal(0)
    remark: str = Field(default='', max_length=2000)


class BomForm(BaseModel):
    product_id: UUID | None = None
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    product_code: str = Field(min_length=1, max_length=50)
    product_name: str = Field(min_length=1, max_length=100)
    product_model: str = Field(default='', max_length=100)
    base_quantity: Quantity = Decimal(1)
    unit: str = Field(default='台', min_length=1, max_length=20)
    customer_id: UUID | None = None
    valid_from: date
    valid_to: date | None = None
    components: list[BomLine] = Field(default_factory=list, max_length=200)
    remark: str = Field(default='', max_length=10000)

    @model_validator(mode='after')
    def valid_structure(self):
        if self.valid_to and self.valid_to < self.valid_from:
            raise ValueError('失效日期不得早于生效日期')
        nodes = {line.line_id: line for line in self.components}
        if len(nodes) != len(self.components):
            raise ValueError('子项行标识重复')
        for line in self.components:
            if line.item_id is None and line.material_code.upper() == self.product_code.upper():
                raise ValueError('母件不能作为自身的子件')
            visited = {line.line_id}
            parent = line.parent_line_id
            while parent:
                if parent in visited or len(visited) >= 10:
                    raise ValueError('BOM存在循环引用或超过10层')
                ancestor = nodes.get(parent)
                if not ancestor or ancestor.kind != '自制件':
                    raise ValueError('上级子项不存在或不是自制件')
                if (line.item_id is not None and ancestor.item_id==line.item_id) or (line.item_id is None and ancestor.item_id is None and ancestor.material_code.upper()==line.material_code.upper()):
                    raise ValueError('同一物料不能出现在自身下级，请检查物料编码')
                visited.add(parent)
                parent = ancestor.parent_line_id
        return self


class BomKey(BaseModel):
    model_config = ConfigDict(extra='forbid')
    bom_id: UUID
    version: str = Field(pattern=r'^[0-9]+$')


class BomEdit(BomForm, BomKey):
    pass


class BomAction(BomKey):
    action: Literal['approve', 'activate', 'disable', 'revise', 'copy']
    change_reason: str = Field(default='', max_length=2000)


class OrderBomLink(BaseModel):
    model_config = ConfigDict(extra='forbid')
    order_id: str = Field(min_length=1, max_length=50)
    version: str = Field(pattern=r'^[0-9]+$')
    bom_id: UUID | None


class ExpansionQuery(BaseModel):
    bom_id: UUID
    quantity: Quantity = Decimal(1)
    orders_page: int = Field(default=1, ge=1)


def expand_bom(bom, quantity):
    """Quantities are per header base batch, and per one unit of each parent assembly.

    Percentage scrap scales with net quantity; fixed scrap is once per line/batch.
    Round up to six decimals before propagating assembly requirements to children.
    """
    lines = [BomLine.model_validate(line) for line in bom['components']]
    children = defaultdict(list)
    for line in lines:
        children[line.parent_line_id].append(line)
    rows, summary = [], {}
    def rounded(value):
        if value > Decimal('1e24'):
            raise ValueError('展开用量过大，请检查生产数量和子件标准用量')
        return value.quantize(Decimal('.000001'), rounding=ROUND_CEILING)
    def visit(parent, factor, prefix, level):
        for number, line in enumerate(children[parent], 1):
            path = f'{prefix}.{number}' if prefix else str(number)
            net = rounded(factor * line.quantity)
            gross = rounded(net * (1 + line.loss_percent / 100) + line.fixed_loss)
            row = line.model_dump(mode='json')
            row.update(path=path, level=level, net_quantity=str(net), required_quantity=str(gross),
                       has_children=bool(children[line.line_id]))
            rows.append(row)
            if children[line.line_id]:
                visit(line.line_id, gross, path, level+1)
            else:
                key = (line.material_code, line.material_name, line.model, line.unit, line.kind)
                if key not in summary:
                    summary[key] = dict(material_code=line.material_code, material_name=line.material_name,
                                        model=line.model, unit=line.unit, kind=line.kind,
                                        net_quantity=Decimal(0), required_quantity=Decimal(0))
                summary[key]['net_quantity'] += net
                summary[key]['required_quantity'] += gross
    with localcontext() as context:
        context.prec = 60
        visit(None, quantity / Decimal(str(bom['base_quantity'])), '', 1)
    return dict(rows=rows, materials=to_jsonable_python(list(summary.values())))


LIST_COLUMNS = """b.bom_id,b.bom_code,b.revision,b.product_id,b.product_snapshot,b.product_code,b.product_name,b.product_model,
    b.base_quantity::text AS base_quantity,b.unit,b.customer_id,c.customer_name,b.status,b.valid_from,b.valid_to,
    b.created_by,b.updated_by,b.updated_at,b.xmin::text AS version,jsonb_array_length(b.components) AS line_count,
    (b.valid_from<=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date AND
     (b.valid_to IS NULL OR b.valid_to>=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date)) AS in_effect"""
SOURCE = 'public.product_boms b LEFT JOIN public.customers c ON c.customer_id=b.customer_id'


def register_bom_routes(mcp, get_connection, register_response):
    @mcp.custom_route('/api/boms', methods=['GET'])
    async def boms(request):
        return await register_response(request, query=LIST_COLUMNS,
            detail_query=LIST_COLUMNS+',b.components,b.change_reason,b.remark,b.previous_version_id,b.approved_by,b.approved_at,b.created_at',
            source=SOURCE, key='b.bom_id::text', sort='b.updated_at DESC,b.bom_id',
            search='b.bom_code,b.product_code,b.product_name,b.product_model,c.customer_name',
            equals={'category':'b.status', 'customer':'b.customer_id::text', 'product':'b.product_id::text'}, choices={'categories':'b.status'})

    def insert(conn, fields, actor, **identity):
        values = {**fields, **identity, 'created_by':actor, 'updated_by':actor}
        values['components'] = Jsonb(to_jsonable_python(values['components']))
        names = sql.SQL(',').join(map(sql.Identifier, values))
        row = conn.execute(sql.SQL('INSERT INTO public.product_boms ({}) VALUES ({}) RETURNING bom_id').format(
            names,sql.SQL(',').join([sql.Placeholder()]*len(values))),list(values.values())).fetchone()
        return str(row['bom_id'])

    def mutate(method, body, actor):
        with get_connection() as conn:
            if method == 'POST':
                return insert(conn, body.model_dump(), actor)
            current = conn.execute('SELECT *,xmin::text AS version FROM public.product_boms WHERE bom_id=%s FOR UPDATE',
                                   (body.bom_id,)).fetchone()
            if not current or current['version'] != body.version:
                raise ValueError('BOM已被修改或删除，请刷新后重试')
            if method == 'DELETE':
                conn.execute('DELETE FROM public.product_boms WHERE bom_id=%s',(body.bom_id,))
            elif method == 'PUT':
                values = body.model_dump(exclude={'bom_id','version'})
                if 'product_id' not in body.model_fields_set: values.pop('product_id')
                values['components'] = Jsonb(to_jsonable_python(values['components']))
                values['updated_by'] = actor
                assignments = sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(key)) for key in values)
                conn.execute(sql.SQL('UPDATE public.product_boms SET {} WHERE bom_id=%s').format(assignments),
                             [*values.values(),body.bom_id])
            elif body.action in ('copy','revise'):
                fields = {key:current[key] for key in BomForm.model_fields}
                fields = BomForm.model_validate(fields).model_dump()
                identity = {} if body.action=='copy' else dict(bom_code=current['bom_code'],revision=current['revision']+1,
                    previous_version_id=body.bom_id,change_reason=body.change_reason)
                return insert(conn, fields, actor, **identity)
            else:
                status = {'approve':'已审核','activate':'已启用','disable':'已停用'}[body.action]
                conn.execute('UPDATE public.product_boms SET status=%s,updated_by=%s WHERE bom_id=%s',
                             (status,actor,body.bom_id))
            return str(body.bom_id)

    @mcp.custom_route('/api/boms', methods=['POST','PUT','PATCH','DELETE'])
    async def write_bom(request):
        try:
            model = {'POST':BomForm,'PUT':BomEdit,'PATCH':BomAction,'DELETE':BomKey}[request.method]
            body = model.model_validate_json(await request.body())
            identifier = await run_in_threadpool(mutate,request.method,body,request.state.user['username'])
            return JSONResponse({'bom_id':identifier},status_code=201 if request.method=='POST' else 200)
        except ValidationError as exc:
            issue = exc.errors()[0]
            message = str(issue['ctx']['error']) if issue['type']=='value_error' else 'BOM字段无效：'+'.'.join(map(str,issue['loc']))
            return JSONResponse({'error':message},status_code=422)
        except ValueError as exc:
            return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:
            return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '请检查BOM状态、数量和有效期'},status_code=409)
        except psycopg.errors.UniqueViolation as exc:
            message = '该产品、规格和客户已有启用版本，请先停用原版本' if exc.diag.constraint_name=='product_boms_one_active' else 'BOM编号或版本已存在，请刷新后重试'
            return JSONResponse({'error':message},status_code=409)
        except psycopg.IntegrityError:
            return JSONResponse({'error':'关联客户、产品档案或版本不存在，或BOM仍被其他记录引用'},status_code=409)
        except psycopg.Error:
            return JSONResponse({'error':'BOM操作失败，请检查连接及迁移010'},status_code=503)

    def workspace(query):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            bom = conn.execute('SELECT * FROM public.product_boms WHERE bom_id=%s',(query.bom_id,)).fetchone()
            if not bom:
                raise ValueError('BOM不存在')
            expanded = expand_bom(bom,query.quantity)
            versions = conn.execute('SELECT bom_id,revision,status,change_reason,created_by,created_at FROM public.product_boms WHERE bom_code=%s ORDER BY revision DESC LIMIT 100',
                                    (bom['bom_code'],)).fetchall()
            count = conn.execute('SELECT count(*) AS n FROM public.orders WHERE bom_id=%s',(query.bom_id,)).fetchone()['n']
            page = min(query.orders_page,max(1,(count+19)//20))
            orders = conn.execute('SELECT order_id,product,product_model,customer,quantity,unit,status,xmin::text AS version FROM public.orders WHERE bom_id=%s ORDER BY order_date DESC,order_id LIMIT 20 OFFSET %s',
                                  (query.bom_id,(page-1)*20)).fetchall()
            return {**expanded,'production_quantity':str(query.quantity),'versions':versions,'orders':orders,'orders_total':count,'orders_page':page,'orders_page_size':20}

    @mcp.custom_route('/api/boms/workspace', methods=['GET'])
    async def bom_workspace(request):
        try:
            query = ExpansionQuery.model_validate(dict(request.query_params))
            result = await run_in_threadpool(workspace,query)
            return JSONResponse(to_jsonable_python(result),headers={'Cache-Control':'no-store'})
        except ValidationError:
            return JSONResponse({'error':'请选择BOM，生产数量须大于0且最多6位小数，页码须为正整数'},status_code=422)
        except ValueError as exc:
            return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.Error:
            return JSONResponse({'error':'BOM展开暂不可用，请检查连接及迁移010'},status_code=503)

    def link_order(body):
        with get_connection() as conn:
            row = conn.execute('UPDATE public.orders SET bom_id=%s,updated_at=NOW() WHERE order_id=%s AND xmin::text=%s RETURNING order_id',
                               (body.bom_id,body.order_id,body.version)).fetchone()
            if not row:
                raise ValueError('订单已被修改或删除，请刷新后重试')

    @mcp.custom_route('/api/boms/orders', methods=['POST'])
    async def order_bom(request):
        try:
            body = OrderBomLink.model_validate_json(await request.body())
            await run_in_threadpool(link_order,body)
            return JSONResponse({'order_id':body.order_id})
        except ValidationError:
            return JSONResponse({'error':'订单或BOM关联参数无效'},status_code=422)
        except ValueError as exc:
            return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:
            return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.IntegrityError:
            return JSONResponse({'error':'订单或BOM不存在，请刷新后重试'},status_code=409)
        except psycopg.Error:
            return JSONResponse({'error':'订单关联失败，请检查连接及迁移010'},status_code=503)
