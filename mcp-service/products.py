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
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

TYPES=('标准品','定制品')
class ProductForm(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    product_name:str=Field(min_length=1,max_length=100)
    product_model:str=Field(default='',max_length=100)
    category:str=Field(default='其他',max_length=100)
    category_id:UUID|None=None
    template_revision:int|None=Field(default=None,ge=1)
    attributes:dict=Field(default_factory=dict)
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
    @model_validator(mode='after')
    def standard_model(self):
        if self.category_id is None and self.category!='未分类物料' and self.product_type=='标准品' and not self.product_model:raise ValueError('标准产品请填写规格型号，非标产品可选择定制品')
        return self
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
SOURCE='public.products p JOIN public.product_categories c ON c.category_id=p.category_id'
COLUMNS="p.*,c.name AS category,p.version::text AS version,(SELECT model_required FROM public.product_category_versions v WHERE v.category_id=p.category_id AND v.revision=p.template_revision) AS model_required,"+REF_COUNT+" AS reference_count,(SELECT count(*) FROM public.product_boms b WHERE b.product_id=p.product_id AND b.status='已启用') AS active_bom_count,"+UNIT_ENABLED+" AS unit_enabled,(SELECT to_jsonb(i)||jsonb_build_object('version',i.version::text,'used',public.inventory_item_used(i.item_id)) FROM inventory_items i WHERE i.product_id=p.product_id) AS inventory"
EQUALS={'category':'c.name','kind':'p.product_type','active':"CASE WHEN p.is_active THEN '1' ELSE '0' END",**{name:"CASE WHEN p.can_"+name+" THEN '1' ELSE '0' END" for name in ('sell','purchase','manufacture','stock')}}
SEARCH="p.product_code,p.product_name,p.product_model,(SELECT string_agg(p.attributes->> (f->>'key'),' ') FROM jsonb_array_elements(p.attribute_schema) f WHERE COALESCE((f->>'searchable')::boolean,FALSE))"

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
    reason:str=Field(min_length=1,max_length=2000)

def register_product_routes(mcp,get_connection,register_response,register_filters,csv_cell):
    def product_filters(params):
        filters,values=register_filters(params,SEARCH,EQUALS,())
        if params.get('category_id'):
            try:identifier=UUID(params['category_id'])
            except ValueError:raise ValueError('请选择有效的产品分类')
            filters.append('p.category_id IN (WITH RECURSIVE descendants AS (SELECT category_id FROM public.product_categories WHERE category_id=%s UNION ALL SELECT c.category_id FROM public.product_categories c JOIN descendants d ON c.parent_id=d.category_id) SELECT category_id FROM descendants)')
            values.append(identifier)
        return filters,values
    @mcp.custom_route('/api/products/options',methods=['GET'])
    async def options(request):
        def read():
            with get_connection() as conn:
                rows=conn.execute('SELECT *,version::text AS version FROM public.product_categories ORDER BY sort_order,name,category_id').fetchall()
                return {'categories':[r['name'] for r in rows],'types':TYPES,'category_records':rows}
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(read)),headers={'Cache-Control':'no-store'})
        except psycopg.Error:return JSONResponse({'error':'分类配置读取失败，请检查迁移021'},status_code=503)

    @mcp.custom_route('/api/products/categories',methods=['POST','PUT'])
    async def category_write(request):
        def save(body,actor):
            with get_connection() as conn:
                payload=body.model_dump(mode='json',exclude={'category_id','version','reason'})
                return conn.execute('SELECT public.save_product_category(%s,%s,%s,%s,%s,%s) AS category_id',(Jsonb(payload),body.category_id,int(body.version) if body.version else None,actor['user_id'],actor['csrf_token'],body.reason)).fetchone()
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
        except psycopg.Error:return JSONResponse({'error':'分类配置保存失败，请检查迁移021'},status_code=503)

    @mcp.custom_route('/api/products/category-history',methods=['GET'])
    async def category_history(request):
        try:
            identifier=UUID(request.query_params.get('category_id',''))
            def read():
                with get_connection() as conn:return conn.execute('SELECT * FROM product_category_versions WHERE category_id=%s ORDER BY revision DESC LIMIT 100',(identifier,)).fetchall()
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except ValueError:return JSONResponse({'error':'分类标识无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'模板历史读取失败'},status_code=503)

    @mcp.custom_route('/api/products',methods=['GET'])
    async def listing(request):
        return await register_response(request,query=COLUMNS,source=SOURCE,key='p.product_id::text',sort='p.updated_at DESC,p.product_id',search=SEARCH,equals=EQUALS,choices={},filter_builder=product_filters)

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
                if 'attributes' in values:values['attributes']=Jsonb(values['attributes'])
                if method=='PUT' and not body.change_reason.strip():raise ValueError('请填写产品修改原因')
                if method=='POST':
                    result=conn.execute(sql.SQL('INSERT INTO public.products ({}) VALUES ({}) RETURNING *').format(sql.SQL(',').join(map(sql.Identifier,values)),sql.SQL(',').join([sql.Placeholder()]*len(values))),list(values.values())).fetchone()
                else:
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
        except psycopg.Error:return JSONResponse({'error':'产品操作失败，请检查连接及迁移021'},status_code=503)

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
            for name,(source,columns,sort) in sources.items():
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
        columns=[('product_code','产品编号'),('product_name','产品名称'),('product_model','规格型号'),('category','分类'),('product_type','产品类型'),('unit','基本单位'),('can_sell','可销售'),('can_purchase','可采购'),('can_manufacture','可制造'),('can_stock','可库存'),('stock_category','库存类别'),('template_revision','模板版本'),('attribute_text','品类属性'),('technical_requirements','标准技术说明'),('is_active','启用状态'),('remark','备注')]
        output=io.StringIO(newline='');writer=csv.writer(output,quoting=csv.QUOTE_ALL);writer.writerow([label for _,label in columns])
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            with conn.cursor(name='product_export') as cursor:
                cursor.execute('SELECT p.*,c.name AS category FROM '+SOURCE+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY p.product_code',values)
                for row in cursor:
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
