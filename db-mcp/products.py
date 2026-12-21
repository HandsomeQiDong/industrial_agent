"""Product master and read-only cross-business workspace."""
import csv
import io
from typing import Literal
from uuid import UUID
from urllib.parse import quote
from datetime import datetime, timezone, timedelta
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

TYPES=('标准品','定制品')
class ProductForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    product_name:str=Field(min_length=1,max_length=100)
    product_model:str=Field(default='',max_length=100)
    category:str=Field(default='',max_length=100)
    category_id:UUID|None=None
    template_revision:int|None=Field(default=None,ge=1)
    attributes:dict=Field(default_factory=dict)
    retired_attributes:dict=Field(default_factory=dict)
    template_signature:str=Field(default='legacy',max_length=100)
    manufacturing_processes:list[str]=Field(default_factory=list,max_length=20)
    delivery_state:Literal['','毛坯','粗加工','精加工','装配成品']=''
    supply_mode:Literal['','自制','外购','委外','外购/自制','仅存量']=''
    lifecycle_status:Literal['开发中','启用','停用']|None=None
    can_sell:StrictBool=True
    can_purchase:StrictBool=False
    can_manufacture:StrictBool=True
    can_stock:StrictBool=False
    stock_category:Literal['原材料','半成品','成品']='成品'
    product_type:Literal['标准品','定制品']='标准品'
    unit:str=Field(min_length=1,max_length=20)
    dn:str=Field(default='',max_length=50)
    pressure:str=Field(default='',max_length=50)
    material:str=Field(default='',max_length=100)
    connection:str=Field(default='',max_length=100)
    actuator:str=Field(default='',max_length=100)
    technical_requirements:str=Field(default='',max_length=10000)
    remark:str=Field(default='',max_length=10000)
    is_active:StrictBool=True
    change_reason:str=Field(default='',max_length=2000)
class ProductKey(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    product_id:UUID
    version:str=Field(pattern=r'^[0-9]+$')
class ProductEdit(ProductForm,ProductKey):pass
class ProductAction(ProductKey):
    action:Literal['enable','disable']
    reason:str=Field(min_length=1,max_length=2000)

REF_COUNT="((SELECT count(*) FROM public.quotation_items i WHERE i.product_id=p.product_id)+(SELECT count(*) FROM public.orders o WHERE o.product_id=p.product_id)+(SELECT count(*) FROM public.product_boms b WHERE b.product_id=p.product_id)+(SELECT count(*) FROM public.inventory_items m WHERE m.product_id=p.product_id AND public.inventory_item_used(m.item_id)))"
UNIT_ENABLED="EXISTS(SELECT 1 FROM auth.base_data d WHERE d.category='unit' AND d.code=p.unit AND d.is_active)"
SOURCE='public.products p LEFT JOIN public.product_categories c ON c.category_id=p.category_id'
COLUMNS="p.*,COALESCE(c.name,'未分类') AS category,COALESCE(public.product_category_path(p.category_id),'未分类') AS category_path,p.category_id IS NULL AS classification_pending,p.version::text AS version,(SELECT model_required FROM public.product_category_versions v WHERE v.category_id=p.category_id AND v.revision=p.template_revision) AS model_required,"+REF_COUNT+" AS reference_count,(SELECT count(*) FROM public.product_boms b WHERE b.product_id=p.product_id AND b.status='已启用') AS active_bom_count,EXISTS(SELECT FROM technical_documents t WHERE t.product_id=p.product_id AND t.kind='工艺路线' AND t.status='已发布' AND (now() AT TIME ZONE 'Asia/Shanghai')::date BETWEEN t.effective_from AND coalesce(t.effective_to,'infinity')) AS process_ready,"+UNIT_ENABLED+" AS unit_enabled,(SELECT to_jsonb(i)||jsonb_build_object('version',i.version::text,'used',public.inventory_item_used(i.item_id)) FROM inventory_items i WHERE i.product_id=p.product_id) AS inventory"
EQUALS={'category':'c.name','kind':'p.product_type','delivery_state':'p.delivery_state','material':"p.attributes->>'material'",'lifecycle_status':'p.lifecycle_status','active':"CASE WHEN p.is_active THEN '1' ELSE '0' END",**{name:"CASE WHEN p.can_"+name+" THEN '1' ELSE '0' END" for name in ('sell','purchase','manufacture','stock')}}
SEARCH="p.product_code,p.product_name,p.product_model,(SELECT string_agg(p.attributes->> (f->>'key'),' ') FROM jsonb_array_elements(p.attribute_schema) f WHERE COALESCE((f->>'searchable')::boolean,FALSE))"

class BulkEdit(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    records:list[ProductKey]=Field(min_length=1,max_length=200)
    reason:str=Field(min_length=1,max_length=2000)
    delivery_state:Literal['','毛坯','粗加工','精加工','装配成品']|None=None
    supply_mode:Literal['','自制','外购','委外','外购/自制','仅存量']|None=None
    remark:str|None=Field(default=None,max_length=10000)

class ImportSheet(BaseModel):
    model_config=ConfigDict(extra='forbid')
    content:str=Field(min_length=1,max_length=1000000)
    commit:StrictBool=False

IMPORT_COLUMNS={'产品名称':'product_name','规格型号':'product_model','基本单位':'unit','产品类型':'product_type',
                '交付状态':'delivery_state','供应方式':'supply_mode','备注':'remark','标准技术说明':'technical_requirements'}

def import_rows(content):
    reader=csv.DictReader(io.StringIO(content.lstrip('\ufeff'),newline=''),strict=True)
    headers=reader.fieldnames or []
    if not {'产品名称','基本单位'}.issubset(headers) or len(headers)!=len(set(headers)):
        raise ValueError('请使用模板，表头须包含产品名称和基本单位，列名不能重复')
    for label in headers:
        if label not in IMPORT_COLUMNS and label not in ('产品分类路径','制造工艺') and not (label.startswith('参数:') and label[3:]):
            raise ValueError('无法识别列：'+label)
    rows=[]
    for line,row in enumerate(reader,2):
        if None in row or None in row.values():raise ValueError(f'第 {line} 行列数与表头不一致')
        if not any(v.strip() for v in row.values()):continue
        if len(rows)>=200:raise ValueError('每次最多导入 200 项产品')
        values={IMPORT_COLUMNS[k]:v.strip() for k,v in row.items() if k in IMPORT_COLUMNS and v.strip()}
        values['attributes']={k[3:]:v.strip() for k,v in row.items() if k.startswith('参数:') and v.strip()}
        values['manufacturing_processes']=[v.strip() for v in row.get('制造工艺','').split('、') if v.strip()]
        rows.append((line,row.get('产品分类路径','').strip(),values))
    if not rows:raise ValueError('文件没有产品数据')
    return rows

def check_duplicate(conn,body,*,from_csv=False):
    schema=None
    if isinstance(body,ProductEdit) and body.template_signature!='latest':
        row=conn.execute('SELECT attribute_schema FROM products WHERE product_id=%s AND version::text=%s',
                         (body.product_id,body.version)).fetchone()
        if not row:raise ValueError('产品版本已变化，请刷新后重试')
        schema=row['attribute_schema']
    if schema is None:
        schema=conn.execute("SELECT public.compose_product_schema(%s,%s::text[])->'attribute_schema' AS fields",
                            (body.category_id,body.manufacturing_processes)).fetchone()['fields']
    if from_csv:
        for field in schema:
            key=field['key']
            if field['type']=='boolean' and key in body.attributes:
                value=body.attributes[key]
                if value not in ('是','否'):raise ValueError(field['label']+'请填写是或否')
                body.attributes[key]=value=='是'
    if body.lifecycle_status!='启用' or not body.category_id:
        schema=[{**{k:v for k,v in f.items() if k!='required_when'},'required':False} for f in schema]
    attrs=conn.execute('SELECT public.normalize_product_attributes(%s,%s) AS attrs',
                       (Jsonb(schema),Jsonb(body.attributes))).fetchone()['attrs']
    duplicate=conn.execute("""SELECT product_code FROM public.products
        WHERE product_id IS DISTINCT FROM %s::uuid AND product_name=%s AND product_model=%s AND unit=%s
        AND category_id IS NOT DISTINCT FROM %s::uuid AND attributes=%s LIMIT 1""",
        (getattr(body,'product_id',None),body.product_name,body.product_model,body.unit,body.category_id,Jsonb(attrs))).fetchone()
    return attrs,duplicate['product_code'] if duplicate else None

class CategoryForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    category_id:UUID|None=None
    version:str|None=Field(default=None,pattern=r'^[0-9]+$')
    parent_id:UUID|None=None
    name:str=Field(min_length=1,max_length=100)
    is_active:StrictBool=True
    model_required:StrictBool=True
    sort_order:int=Field(default=0,ge=0,le=99999)
    attribute_schema:list[dict]=Field(default_factory=list,max_length=40)
    description:str=Field(default='',max_length=2000)
    is_selectable:StrictBool|None=None
    applicable_scopes:list[Literal['product','raw','auxiliary','tool','packaging','spares']]=Field(default_factory=lambda:['product'],min_length=1,max_length=6)
    template_ids:list[UUID]=Field(default_factory=list,max_length=20)
    reason:str=Field(min_length=1,max_length=2000)

def save_category(conn, body, actor):
    payload=body.model_dump(mode='json',exclude={'category_id','version','reason'})
    return conn.execute('SELECT public.save_product_category(%s,%s,%s,%s,%s,%s) AS category_id',(Jsonb(payload),body.category_id,int(body.version) if body.version else None,actor['user_id'],actor['csrf_token'],body.reason)).fetchone()

class TemplateForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    template_id:UUID|None=None
    version:str|None=Field(default=None,pattern=r'^[0-9]+$')
    name:str=Field(min_length=1,max_length=100)
    kind:Literal['common','category','process']='category'
    process_codes:list[str]=Field(default_factory=list,max_length=20)
    attribute_schema:list[dict]=Field(default_factory=list,max_length=40)
    is_active:StrictBool=True
    description:str=Field(default='',max_length=2000)
    reason:str=Field(min_length=1,max_length=2000)

class Reclassification(BaseModel):
    model_config=ConfigDict(extra='forbid')
    records:list[ProductKey]=Field(min_length=1,max_length=200)
    category_id:UUID
    reason:str=Field(min_length=1,max_length=2000)

def classification_filter(value,column='p.category_id'):
    if value=='unclassified':return column+' IS NULL',[]
    try:identifier=UUID(value)
    except ValueError:raise ValueError('请选择有效的产品分类')
    return column+' IN (WITH RECURSIVE descendants AS (SELECT category_id FROM public.product_categories WHERE category_id=%s UNION ALL SELECT c.category_id FROM public.product_categories c JOIN descendants d ON c.parent_id=d.category_id) SELECT category_id FROM descendants)',[identifier]

def register_product_routes(mcp,get_connection,register_response,register_filters,csv_cell):
    def product_filters(params):
        filters,values=register_filters(params,SEARCH,EQUALS,())
        if params.get('unit'):
            filters.append('p.unit=%s');values.append(params['unit'])
        if model:=params.get('model','').strip():
            filters.append("strpos(lower(p.product_model),lower(%s))>0");values.append(model)
        if params.get('category_id'):
            expression,bound=classification_filter(params['category_id']);filters.append(expression);values.extend(bound)
        if params.get('process'):
            filters.append('%s=ANY(p.manufacturing_processes)');values.append(params['process'])
        if params.get('scope'):
            filters.append('%s=ANY(c.applicable_scopes)');values.append(params['scope'])
        if any(params.get(key)=='1' for key in ('sell','manufacture')):filters.append('p.category_id IS NOT NULL AND public.product_category_available(p.category_id,FALSE)')
        return filters,values
    @mcp.custom_route('/api/products/options',methods=['GET'])
    async def options(request):
        def read():
            with get_connection() as conn:
                rows=conn.execute('''SELECT c.*,c.version::text AS version,public.product_category_path(c.category_id) AS path,
                 public.product_category_available(c.category_id,TRUE) AS selectable,public.product_category_available(c.category_id,FALSE) AS effective_active,
                 (SELECT count(*) FROM products p WHERE p.category_id=c.category_id) AS product_count,
                 (SELECT count(*) FROM products p JOIN inventory_items i USING(product_id) WHERE p.category_id=c.category_id) AS inventory_count
                 FROM public.product_categories c ORDER BY c.sort_order,c.name,c.category_id''').fetchall()
                templates=conn.execute('SELECT *,version::text AS version FROM product_attribute_templates ORDER BY kind,name,template_id').fetchall()
                processes=conn.execute('SELECT * FROM product_manufacturing_processes ORDER BY sort_order,code').fetchall()
                return {'categories':[r['name'] for r in rows if not r['is_legacy']],'types':TYPES,'category_records':rows,'templates':templates,'processes':processes,'scopes':{'product':'产品及零部件','raw':'原材料','auxiliary':'辅助材料','tool':'工具及工装','packaging':'包装材料','spares':'维修备件'}}
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(read)),headers={'Cache-Control':'no-store'})
        except psycopg.Error:return JSONResponse({'error':'分类配置读取失败，请检查迁移022'},status_code=503)

    @mcp.custom_route('/api/products/template-preview',methods=['GET'])
    async def preview(request):
        try:
            identifier=UUID(request.query_params['category_id']) if request.query_params.get('category_id') else None
            processes=[value for value in request.query_params.get('processes','').split(',') if value]
            def read():
                with get_connection() as conn:return conn.execute('SELECT public.compose_product_schema(%s,%s) AS result',(identifier,processes)).fetchone()['result']
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)),headers={'Cache-Control':'no-store'})
        except ValueError:return JSONResponse({'error':'产品分类标识无效'},status_code=422)
        except psycopg.IntegrityError as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'参数模板加载失败，请检查迁移022'},status_code=503)

    @mcp.custom_route('/api/products/templates',methods=['POST','PUT'])
    async def template_write(request):
        try:
            body=TemplateForm.model_validate_json(await request.body())
            if (request.method=='PUT')!=(body.template_id is not None and body.version is not None):raise ValueError('模板标识或版本无效')
            def save():
                actor=request.state.user
                with get_connection() as conn:return conn.execute('SELECT public.save_product_template(%s,%s,%s,%s,%s,%s) AS template_id',(Jsonb(body.model_dump(mode='json',exclude={'template_id','version','reason'})),body.template_id,int(body.version) if body.version else None,actor['user_id'],actor['csrf_token'],body.reason)).fetchone()
            return JSONResponse(to_jsonable_python(await run_in_threadpool(save)))
        except (ValidationError,ValueError):return JSONResponse({'error':'请检查模板名称、类型、参数和修改原因'},status_code=422)
        except psycopg.errors.InsufficientPrivilege:return JSONResponse({'error':'仅系统管理员可维护参数模板'},status_code=403)
        except psycopg.IntegrityError as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.DataError:return JSONResponse({'error':'模板字段类型或范围无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'模板保存失败，请检查迁移022'},status_code=503)

    @mcp.custom_route('/api/products/reclassify',methods=['POST'])
    async def reclassify(request):
        try:
            body=Reclassification.model_validate_json(await request.body())
            if len({r.product_id for r in body.records})!=len(body.records):raise ValueError('产品不可重复选择')
            def save():
                actor=request.state.user
                with get_connection() as conn:return conn.execute('SELECT public.reclassify_products(%s,%s,%s,%s,%s) AS updated',(Jsonb([r.model_dump(mode='json') for r in body.records]),body.category_id,actor['user_id'],actor['csrf_token'],body.reason)).fetchone()
            return JSONResponse(await run_in_threadpool(save))
        except (ValidationError,ValueError):return JSONResponse({'error':'请选择有效产品、目标分类并填写原因'},status_code=422)
        except psycopg.errors.InsufficientPrivilege:return JSONResponse({'error':'仅系统管理员可批量调整产品分类'},status_code=403)
        except psycopg.IntegrityError as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'批量分类失败，未修改任何产品，请重试'},status_code=503)

    @mcp.custom_route('/api/products/categories',methods=['POST','PUT'])
    async def category_write(request):
        def save(body,actor):
            with get_connection() as conn:
                return save_category(conn, body, actor)
        try:
            body=CategoryForm.model_validate_json(await request.body())
            if (request.method=='PUT') != (body.category_id is not None and body.version is not None):raise ValueError('分类标识或版本无效')
            return JSONResponse(to_jsonable_python(await run_in_threadpool(save,body,request.state.user)))
        except ValidationError:return JSONResponse({'error':'请检查分类字段、模板和修改原因'},status_code=422)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=422)
        except psycopg.errors.InsufficientPrivilege:return JSONResponse({'error':'仅系统管理员可维护分类和属性模板'},status_code=403)
        except psycopg.errors.UniqueViolation:return JSONResponse({'error':'同一父分类下的分类名称不可重复'},status_code=409)
        except psycopg.IntegrityError as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.DataError:return JSONResponse({'error':'分类属性的字段类型或范围无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'分类配置保存失败，请检查迁移022'},status_code=503)

    @mcp.custom_route('/api/products/category-history',methods=['GET'])
    async def category_history(request):
        try:
            template=bool(request.query_params.get('template_id'))
            identifier=UUID(request.query_params.get('template_id' if template else 'category_id',''))
            def read():
                with get_connection() as conn:return conn.execute('SELECT * FROM '+('product_attribute_template_versions WHERE template_id' if template else 'product_category_versions WHERE category_id')+'=%s ORDER BY revision DESC LIMIT 100',(identifier,)).fetchall()
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except ValueError:return JSONResponse({'error':'分类标识无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'模板历史读取失败'},status_code=503)

    @mcp.custom_route('/api/products',methods=['GET'])
    async def listing(request):
        return await register_response(request,query=COLUMNS,source=SOURCE,key='p.product_id::text',sort='p.updated_at DESC,p.product_id',search=SEARCH,equals=EQUALS,choices={},filter_builder=product_filters)

    def insert_product(conn,values):
        for key in ('attributes','retired_attributes'):
            values[key]=Jsonb(values[key])
        return conn.execute(sql.SQL('INSERT INTO public.products ({}) VALUES ({}) RETURNING *').format(
            sql.SQL(',').join(map(sql.Identifier,values)),sql.SQL(',').join([sql.Placeholder()]*len(values))),list(values.values())).fetchone()

    def mutate(method,body,actor):
        with get_connection() as conn:
            conn.execute('SELECT public.inventory_lock_for_write()')
            conn.execute("SELECT set_config('app.actor',%s,true)",(actor,))
            reason=body.change_reason if method in ('POST','PUT') else body.reason if method=='PATCH' else '删除未引用产品'
            conn.execute("SELECT set_config('app.product_reason',%s,true)",(reason,))
            if method!='POST':
                row=conn.execute('SELECT * FROM public.products WHERE product_id=%s FOR UPDATE',(body.product_id,)).fetchone()
                if not row or str(row['version'])!=body.version:raise ValueError('产品已被修改或删除，请刷新后重试')
            if method in ('POST','PUT'):
                values=body.model_dump(exclude={'product_id','version'},exclude_unset=method=='PUT')
                if method=='POST':
                    result=insert_product(conn,values)
                else:
                    if not body.change_reason.strip():raise ValueError('请填写产品修改原因')
                    for field in ('attributes','retired_attributes'):
                        if field in values:values[field]=Jsonb(values[field])
                    assignments=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in values)
                    result=conn.execute(sql.SQL('UPDATE public.products SET {} WHERE product_id=%s RETURNING *').format(assignments),[*values.values(),body.product_id]).fetchone()
            elif method=='PATCH':
                result=conn.execute('UPDATE public.products SET is_active=%s,change_reason=%s WHERE product_id=%s RETURNING *',(body.action=='enable',body.reason,body.product_id)).fetchone()
            else:
                conn.execute('DELETE FROM public.products WHERE product_id=%s',(body.product_id,));return {'product_id':str(body.product_id)}
            duplicates=conn.execute('SELECT count(*) AS n FROM public.products WHERE product_id<>%s AND product_name=%s AND product_model=%s AND unit=%s AND category_id=%s AND attributes=%s',(*tuple(result[k] for k in ('product_id','product_name','product_model','unit','category_id')),Jsonb(result['attributes']))).fetchone()['n']
            return {'product_id':str(result['product_id']),'duplicate_count':duplicates}

    @mcp.custom_route('/api/products',methods=['POST','PUT','PATCH','DELETE'])
    async def write(request):
        try:
            model={'POST':ProductForm,'PUT':ProductEdit,'PATCH':ProductAction,'DELETE':ProductKey}[request.method]
            body=model.model_validate_json(await request.body())
            return JSONResponse(await run_in_threadpool(mutate,request.method,body,request.state.user['username']),status_code=201 if request.method=='POST' else 200)
        except ValidationError as exc:
            issue=exc.errors()[0]
            message=str(issue['ctx']['error']) if issue['type']=='value_error' else '产品字段无效：'+'.'.join(map(str,issue['loc']))
            return JSONResponse({'error':message},status_code=422)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '请检查产品分类、型号、基本单位和必填资料'},status_code=409)
        except psycopg.IntegrityError:return JSONResponse({'error':'产品仍被业务引用或资料冲突，请刷新后重试'},status_code=409)
        except psycopg.DataError:return JSONResponse({'error':'产品字段类型或长度无效，请核对输入'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'产品操作失败，请检查连接及迁移022'},status_code=503)

    def batch(method,body,actor):
        with get_connection() as conn:
            if method=='check':
                return {'duplicate':check_duplicate(conn,body)[1]}
            if method=='edit' or body.commit:
                conn.execute('SELECT public.inventory_lock_for_write()')
                conn.execute("SELECT set_config('app.actor',%s,true),set_config('app.product_reason',%s,true)",
                             (actor,body.reason if method=='edit' else '批量导入产品'))
            if method=='edit':
                fields=body.model_dump(exclude={'records','reason'},exclude_none=True)
                if not fields:raise ValueError('请选择需要修改的字段')
                if len({r.product_id for r in body.records})!=len(body.records):raise ValueError('请勿重复选择同一产品')
                assignments=sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in fields)
                statement=sql.SQL('UPDATE public.products SET {},change_reason=%s WHERE product_id=%s AND version::text=%s').format(assignments)
                for record in sorted(body.records,key=lambda r:r.product_id):
                    if conn.execute(statement,[*fields.values(),body.reason,record.product_id,record.version]).rowcount!=1:
                        raise ValueError('产品已修改或删除，整批未保存，请刷新后重新选择')
                return {'count':len(body.records)}
            parsed=import_rows(body.content)
            units={r['code'] for r in conn.execute("SELECT code FROM auth.base_data WHERE category='unit' AND is_active")}
            processes={r['name']:r['code'] for r in conn.execute('SELECT name,code FROM product_manufacturing_processes WHERE is_active')}
            categories={}
            for row in conn.execute('SELECT category_id,public.product_category_path(category_id) AS path FROM product_categories WHERE public.product_category_available(category_id,TRUE)'):
                categories.setdefault(row['path'],[]).append(row['category_id'])
            preview=[];seen=set()
            for line,path,values in parsed:
                try:
                    if path and len(categories.get(path,[]))!=1:raise ValueError('分类路径无效或不唯一')
                    if values.get('unit') not in units:raise ValueError('请使用已启用的基本单位编码')
                    category=categories[path][0] if path else None
                    codes=[processes.get(p,p) for p in values['manufacturing_processes']]
                    if any(c not in processes.values() for c in codes):raise ValueError('制造工艺无效')
                    values['manufacturing_processes']=codes
                    item=ProductForm(**values,category_id=category,lifecycle_status='开发中',is_active=False,change_reason='批量导入产品')
                    attrs,code=check_duplicate(conn,item,from_csv=True)
                    identity=(item.product_name,item.product_model,item.unit,category,tuple(sorted(attrs.items())))
                    if code:raise ValueError('与产品 '+code+' 重复')
                    if identity in seen:raise ValueError('文件内存在重复产品')
                    seen.add(identity)
                    if body.commit:insert_product(conn,item.model_dump())
                    preview.append({'line':line,'name':item.product_name,'model':item.product_model,'unit':item.unit,'category':path,'attributes':attrs,'processes':values['manufacturing_processes'],'supply_mode':item.supply_mode,'delivery_state':item.delivery_state,'product_type':item.product_type,'remark':item.remark,'technical_requirements':item.technical_requirements})
                except ValidationError as exc:raise ValueError(f'第 {line} 行字段无效：'+str(exc.errors()[0]['loc'][0])) from exc
                except psycopg.errors.CheckViolation as exc:raise ValueError(f'第 {line} 行：'+exc.diag.message_primary) from exc
                except ValueError as exc:raise ValueError(f'第 {line} 行：{exc}') from exc
            return {'rows':preview,'count':len(preview)}

    @mcp.custom_route('/api/products/batch',methods=['POST'])
    async def product_batch(request):
        try:
            method=request.query_params.get('action')
            if method not in ('edit','import','check'):raise ValueError('未知产品操作')
            data=await request.json()
            if not isinstance(data,dict):raise ValueError('产品参数无效')
            model={'edit':BulkEdit,'import':ImportSheet,'check':ProductEdit if 'product_id' in data else ProductForm}[method]
            body=model.model_validate(data)
            return JSONResponse(await run_in_threadpool(batch,method,body,request.state.user['username']))
        except ValidationError as exc:return JSONResponse({'error':'请检查字段：'+'.'.join(map(str,exc.errors()[0]['loc']))},status_code=422)
        except (ValueError,csv.Error) as exc:return JSONResponse({'error':str(exc)},status_code=422)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.IntegrityError:return JSONResponse({'error':'数据冲突，整批未保存，请刷新核对'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'产品校验或批量操作失败，请刷新后核对'},status_code=503)

    def workspace(params):
        identifier=UUID(params.get('product_id',''))
        pages={name:max(1,int(params.get(name+'_page','1'))) for name in ('boms','quotes','orders','changes')}
        sources={
         'boms':('public.product_boms b LEFT JOIN public.customers c ON c.customer_id=b.customer_id','b.bom_id,b.bom_code,b.revision,b.product_name,b.product_model,b.status,b.customer_id,c.customer_name,b.valid_from,b.valid_to','b.updated_at DESC,b.bom_id'),
         'quotes':('public.quotation_items i JOIN public.quotations q USING(quotation_id)','q.quotation_id,q.quotation_number,q.revision,q.title,q.status,q.currency,q.customer_snapshot,i.line_number,i.product,i.product_model,i.quantity,i.unit','q.updated_at DESC,q.quotation_id,i.line_number'),
         'orders':('public.orders','order_id,product,product_model,customer,quantity,unit,status,due_date','updated_at DESC,order_id'),
         'changes':('public.product_changes','change_id,action,actor,reason,before_data,after_data,created_at','created_at DESC,change_id')}
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            if not conn.execute('SELECT 1 FROM public.products WHERE product_id=%s',(identifier,)).fetchone():raise ValueError('产品不存在或已删除')
            result={}
            section=params.get('section','')
            if section and section not in sources:raise ValueError('关联资料类型无效')
            for name,(source,columns,sort) in sources.items():
                if section and name!=section:continue
                field='i.product_id' if name=='quotes' else 'b.product_id' if name=='boms' else 'product_id'
                total=conn.execute(f'SELECT count(*) AS n FROM {source} WHERE {field}=%s',(identifier,)).fetchone()['n']
                page=min(pages[name],max(1,(total+19)//20))
                result[name]=conn.execute(f'SELECT {columns} FROM {source} WHERE {field}=%s ORDER BY {sort} LIMIT 20 OFFSET %s',(identifier,(page-1)*20)).fetchall()
                result[name+'_total']=total;result[name+'_page']=page
            return result

    @mcp.custom_route('/api/products/workspace',methods=['GET'])
    async def details(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(workspace,request.query_params)),headers={'Cache-Control':'no-store'})
        except (ValueError,OverflowError):return JSONResponse({'error':'请选择有效产品和页码'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'产品关联资料读取失败，请重试'},status_code=503)

    def export(params):
        filters,values=product_filters(params)
        columns=[('product_code','产品编号'),('product_name','产品名称'),('product_model','规格型号'),('category_path','产品分类路径'),('legacy_category_name','原始分类'),('product_type','产品类型'),('process_text','制造工艺'),('delivery_state','交付状态'),('supply_mode','供应方式'),('lifecycle_status','生命周期状态'),('unit','基本单位'),('can_sell','可销售'),('can_purchase','可采购'),('can_manufacture','可制造'),('can_stock','可库存'),('stock_category','库存类别'),('template_revision','模板版本'),('attribute_text','品类属性'),('technical_requirements','标准技术说明'),('remark','备注')]
        output=io.StringIO(newline='');writer=csv.writer(output,quoting=csv.QUOTE_ALL);writer.writerow([label for _,label in columns])
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            process_names={r['code']:r['name'] for r in conn.execute('SELECT code,name FROM product_manufacturing_processes').fetchall()}
            with conn.cursor(name='product_export') as cursor:
                cursor.execute("SELECT p.*,COALESCE(public.product_category_path(p.category_id),'未分类') AS category_path FROM "+SOURCE+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY p.product_code',values)
                for row in cursor:
                    row['process_text']='、'.join(process_names.get(code,code) for code in row['manufacturing_processes'])
                    row['legacy_category_name']=(row.get('legacy_classification') or {}).get('name','')
                    row['attribute_text']='；'.join(f"{f['label']}："+('是' if row['attributes'].get(f['key']) is True else '否' if row['attributes'].get(f['key']) is False else str(row['attributes'].get(f['key'],''))) for f in row['attribute_schema'])
                    for key in ('can_sell','can_purchase','can_manufacture','can_stock'):row[key]='是' if row[key] else '否'
                    row['is_active']='启用' if row['is_active'] else '停用'
                    writer.writerow([csv_cell(row[key]) for key,_ in columns])
        return ('\ufeff'+output.getvalue()).encode('utf-8')

    @mcp.custom_route('/api/products/export',methods=['GET'])
    async def download(request):
        try:content=await run_in_threadpool(export,request.query_params)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'产品导出失败，请重试'},status_code=503)
        filename='产品资料-'+datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')+'.csv'
        return Response(content,media_type='text/csv',headers={'Content-Disposition':"attachment; filename=products.csv; filename*=UTF-8''"+quote(filename),'Cache-Control':'no-store'})
