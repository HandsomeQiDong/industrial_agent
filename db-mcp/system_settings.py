"""Display settings and account-scoped preferences. No credentials or business switches."""
import base64
import binascii
import hashlib
import struct
import zlib
import re
from urllib.parse import urlsplit, urlunsplit
from typing import Literal

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from user_management import audit_context, guard, live_session

HOME_PAGES={
 'overview.cockpit':'经营驾驶舱','sales.customers':'客户管理','sales.quotes':'产品报价','sales.orders':'销售订单',
 'process.bom':'产品 BOM','planning.plans':'生产计划','planning.work-orders':'生产工单','production.tasks':'生产任务',
 'production.progress':'生产进度','production.reporting':'生产报工','events.feed':'事件列表','events.timeline':'事件时间轴',
 'system.connections':'服务连接状态','system.configuration':'系统配置','system.users':'用户管理'}
NAV_GROUPS=set('overview sales planning production procurement inventory quality process equipment events algorithms agent system'.split())
DEFAULT_PREFS={'theme':'light','compact_nav':None,'agent_width':560,'home_page':'overview.cockpit','nav_expanded':None}
RULES=[
 {'title':'业务编号','description':'产品、客户、订单、报价、BOM、生产计划、工单以及库存物料、货架、批次、单据编号在保存时自动生成，生成后只读。报价及 BOM 修订沿用原编号、递增版本；税号、产品型号、供应商批号和炉号按真实业务资料填写。历史未关联的BOM子件编码保留原资料。','page':None},
 {'title':'库存记账','description':'主仓库按物料、货架、批次记账；草稿不改库存，确认后生成不可改写的流水。禁止负库存，货架移位同时调出调入，盘点账面变化须重新复核，正式单据有原因冲销。','page':'inventory.movements'},
 {'title':'批次追溯','description':'生产入库按实际领料流水分配投入数量；分配与退料合计不能超领料，未分配时明确提示追溯信息未完善。报工与实物入库分别确认，成品累计入库不超合格报工数量。','page':'inventory.trace'},
 {'title':'订单编号','description':'保存时自动生成，采用北京时间日期与至少6位全局流水号，不含固定前缀；不允许手工改号。','page':'sales.orders'},
 {'title':'客户资料关联','description':'客户被订单、报价或客户专用 BOM 引用时不能直接删除。停止合作可调整客户阶段，保留历史资料。','page':'sales.customers'},
 {'title':'生产与交付','description':'计划单据状态、有效合格报工进度和销售交付分别管理。计划关闭或工单完工不会自动将订单设为已交付。','page':'planning.plans'},
 {'title':'产品档案','description':'报价、订单和BOM关联产品ID并保存当时资料；已引用产品不能删除或更换型号、单位和关键规格，停用不影响历史。临时报价订单可在生产计划确认前核对关联产品，不改写原报价。','page':'process.products'},
 {'title':'BOM 版本','description':'确认计划时校验并固定 BOM 版本；已确认资料保留原版，不能因新版启用而改写历史。','page':'process.bom'},
 {'title':'报工与更正','description':'报工保留原始记录，错报须填写原因冲销并更正；合格数量和有效未结目标受统一数量约束。','page':'production.reporting'},
 {'title':'日期与币种','description':'业务日期使用中国时区（Asia/Shanghai）。报价可选择启用的币种，金额统一保留两位，不自动换汇；销售订单仍按人民币管理，外币报价暂不可转单。币种和计量单位由管理员在基础数据中维护。','page':None}]

class SettingsConflict(ValueError):
    pass


def png_bytes(value):
    if not value.startswith('data:image/png;base64,'):raise ValueError('企业标识只支持 PNG 图片')
    try:data=base64.b64decode(value.split(',',1)[1],validate=True)
    except (ValueError,binascii.Error):raise ValueError('PNG 图片编码无效') from None
    if not 1<=len(data)<=65536 or data[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('请上传64KB以内的PNG图片')
    offset=8;chunks=[];image_data=False
    while offset+12<=len(data):
        size=struct.unpack('>I',data[offset:offset+4])[0];kind=data[offset+4:offset+8];end=offset+8+size
        if end+4>len(data) or zlib.crc32(data[offset+4:end])&0xffffffff!=struct.unpack('>I',data[end:end+4])[0]:raise ValueError('PNG 图片结构损坏，请重新导出')
        if not chunks:
            if kind!=b'IHDR' or size!=13:raise ValueError('PNG 图片头无效')
            width,height=struct.unpack('>II',data[offset+8:offset+16])
            if not 1<=width<=512 or not 1<=height<=512:raise ValueError('企业标识长边不能超过512像素')
        image_data=image_data or kind==b'IDAT';chunks.append(kind);offset=end+4
        if kind==b'IEND':
            if size!=0 or offset!=len(data) or not image_data:raise ValueError('PNG 图片不完整')
            return data
    raise ValueError('PNG 图片不完整')


class SettingsEdit(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    company_name:str=Field(min_length=1,max_length=200)
    short_name:str=Field(default='',max_length=40)
    platform_name:str=Field(min_length=1,max_length=100)
    version:str=Field(pattern=r'^[0-9]+$')
    reason:str=Field(min_length=1,max_length=2000)
    logo_action:Literal['keep','replace','remove']='keep'
    logo_data:str|None=Field(default=None,max_length=90000)

    @model_validator(mode='after')
    def logo_input(self):
        if (self.logo_action=='replace') != bool(self.logo_data):raise ValueError('替换标识时请上传PNG图片')
        return self


class DshEdit(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    dsh_web_url:str|None=Field(max_length=2000)
    version:str=Field(pattern=r'^[0-9]+$')
    reason:str=Field(min_length=1,max_length=2000)

    @model_validator(mode='after')
    def valid_address(self):
        value=self.dsh_web_url
        if not value:
            self.dsh_web_url=None
            return self
        if re.search(r'[\s\\?#]',value) or any(ord(char)<32 or ord(char)==127 for char in value):
            raise ValueError('地址不可包含空格、查询参数或片段')
        try:
            parsed=urlsplit(value)
            if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.port==0:
                raise ValueError()
            # Validate the browser-visible authority; no server-side connection is made.
            if not re.fullmatch(r'[A-Za-z0-9.\-:\[\]]+',parsed.netloc):raise ValueError()
            parsed.port  # Also reject malformed or out-of-range ports.
            self.dsh_web_url=urlunsplit((parsed.scheme,parsed.netloc.lower(),parsed.path or '/','',''))
        except ValueError:
            raise ValueError('请填写完整的http或https服务地址，不包含账号、密码或令牌') from None
        return self


class PreferenceChanges(BaseModel):
    model_config=ConfigDict(extra='forbid')
    theme:Literal['light','dark']|None=None
    compact_nav:StrictBool|None=None
    agent_width:int|None=Field(default=None,strict=True,ge=360,le=840)
    home_page:str|None=Field(default=None,max_length=60)
    nav_expanded:list[str]|None=Field(default=None,max_length=13)

    @model_validator(mode='after')
    def values(self):
        for key in ('theme','agent_width','home_page'):
            if key in self.model_fields_set and getattr(self,key) is None:raise ValueError('偏好字段不可为空')
        if self.home_page is not None and self.home_page not in HOME_PAGES:raise ValueError('默认页面无效')
        if self.nav_expanded is not None and (len(set(self.nav_expanded))!=len(self.nav_expanded) or not set(self.nav_expanded)<=NAV_GROUPS):raise ValueError('导航分组无效')
        if not self.model_fields_set:raise ValueError('没有待保存的偏好')
        return self


class PreferenceEdit(BaseModel):
    model_config=ConfigDict(extra='forbid')
    version:str=Field(pattern=r'^[0-9]+$')
    changes:PreferenceChanges


def settings_result(row):
    logo_hash=hashlib.sha256(bytes(row['logo'])).hexdigest() if row['logo'] is not None else None
    return {**{key:row[key] for key in ('company_name','short_name','platform_name','updated_at','updated_by')},
            'version':str(row['version']),'logo_url':'/api/branding/logo?v='+logo_hash if logo_hash else None}


def preference_result(row,actor):
    values={key:row[key] for key in DEFAULT_PREFS} if row else dict(DEFAULT_PREFS)
    options=[{'id':key,'title':title} for key,title in HOME_PAGES.items() if key!='system.users' or actor['role']=='admin']
    if values['home_page'] not in {item['id'] for item in options}:values['home_page']='overview.cockpit'
    return {'preferences':values,'version':str(row['version']) if row else '0','home_pages':options,
            'updated_at':row['updated_at'] if row else None,'source':'account' if row else 'default'}


def register_settings_routes(mcp,get_connection):
    def load_settings():
        with get_connection() as conn:
            row=conn.execute('SELECT * FROM auth.platform_settings WHERE id=1').fetchone()
            if not row:raise ValueError('企业配置缺失，请检查初始化状态')
            return row

    def dsh_result(row):
        return {'dsh_web_url':row['dsh_web_url'],'version':str(row['version']),
                'updated_at':row['updated_at'],'updated_by':row['updated_by']}

    def save_dsh(body,actor):
        with get_connection() as conn:
            guard(conn)
            if not live_session(conn,actor,admin=True):raise PermissionError('管理员权限或会话已变化，请重新登录')
            row=conn.execute('SELECT * FROM auth.platform_settings WHERE id=1 FOR UPDATE').fetchone()
            if not row or str(row['version'])!=body.version:raise SettingsConflict('系统配置已被修改，请重新载入后核对；输入已保留')
            if row['dsh_web_url']==body.dsh_web_url:return dsh_result(row)
            audit_context(conn,actor,'修改DSH入口',body.reason)
            return dsh_result(conn.execute('UPDATE auth.platform_settings SET dsh_web_url=%s WHERE id=1 RETURNING *',(body.dsh_web_url,)).fetchone())

    @mcp.custom_route('/api/settings/dsh',methods=['GET','PUT'])
    async def dsh_settings(request):
        try:
            if request.method=='GET':data=dsh_result(await run_in_threadpool(load_settings))
            else:
                if request.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'请使用JSON提交配置'},status_code=415)
                body=DshEdit.model_validate_json(await request.body())
                data=await run_in_threadpool(save_dsh,body,request.state.user)
            return JSONResponse(to_jsonable_python(data))
        except ValidationError:return JSONResponse({'error':'地址无效：请填写完整http或https地址，不包含账号、密码、查询参数或片段'},status_code=422)
        except PermissionError as exc:return JSONResponse({'error':str(exc)},status_code=403)
        except SettingsConflict as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except (psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return JSONResponse({'error':'系统配置正在被修改，请重新载入后重试'},status_code=409)
        except (psycopg.Error,ValueError):return JSONResponse({'error':'DSH地址配置暂不可用，请检查连接及迁移016'},status_code=503)

    def save_settings(body,actor):
        logo=png_bytes(body.logo_data) if body.logo_action=='replace' else None
        with get_connection() as conn:
            guard(conn)
            if not live_session(conn,actor,admin=True):raise PermissionError('管理员权限或会话已变化，请重新登录')
            row=conn.execute('SELECT * FROM auth.platform_settings WHERE id=1 FOR UPDATE').fetchone()
            if not row or str(row['version'])!=body.version:raise SettingsConflict('企业配置已被其他管理员修改，请刷新后重试；输入已保留')
            if body.logo_action=='keep':logo=bytes(row['logo']) if row['logo'] is not None else None
            if all(row[key]==getattr(body,key) for key in ('company_name','short_name','platform_name')) and (bytes(row['logo']) if row['logo'] is not None else None)==logo:return settings_result(row)
            audit_context(conn,actor,'修改企业配置',body.reason)
            result=conn.execute('''UPDATE auth.platform_settings SET company_name=%s,short_name=%s,platform_name=%s,logo=%s
              WHERE id=1 RETURNING *''',(body.company_name,body.short_name,body.platform_name,logo)).fetchone()
            return settings_result(result)

    def prefs(actor,body=None):
        with get_connection() as conn:
            if body:
                conn.execute('SELECT user_id FROM auth.users WHERE user_id=%s FOR UPDATE',(actor['user_id'],))
                if not live_session(conn,actor):raise PermissionError('账号或会话已变化，请重新登录')
            row=conn.execute('SELECT * FROM auth.user_preferences WHERE user_id=%s'+(' FOR UPDATE' if body else ''),(actor['user_id'],)).fetchone()
            if body:
                if str(row['version'] if row else 0)!=body.version:raise ValueError('其他设备已修改个人偏好，请选择采用云端或保留本机设置')
                changes=body.changes.model_dump(exclude_unset=True)
                if changes.get('home_page')=='system.users' and actor['role']!='admin':raise PermissionError('当前角色不能将用户管理设为默认页面')
                values={**({key:row[key] for key in DEFAULT_PREFS} if row else DEFAULT_PREFS),**changes}
                if row and all(row[key]==values[key] for key in DEFAULT_PREFS):return preference_result(row,actor)
                row=conn.execute('''INSERT INTO auth.user_preferences(user_id,theme,compact_nav,agent_width,home_page,nav_expanded)
                 VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET theme=EXCLUDED.theme,compact_nav=EXCLUDED.compact_nav,
                 agent_width=EXCLUDED.agent_width,home_page=EXCLUDED.home_page,nav_expanded=EXCLUDED.nav_expanded RETURNING *''',
                 (actor['user_id'],values['theme'],values['compact_nav'],values['agent_width'],values['home_page'],Jsonb(values['nav_expanded']) if values['nav_expanded'] is not None else None)).fetchone()
            return preference_result(row,actor)

    @mcp.custom_route('/api/branding',methods=['GET','HEAD'])
    async def branding(request):
        try:
            data=settings_result(await run_in_threadpool(load_settings));etag='"brand-'+data['version']+'"'
            headers={'ETag':etag,'Cache-Control':'no-cache'}
            if request.headers.get('if-none-match')==etag:return Response(status_code=304,headers=headers)
            return JSONResponse({key:data[key] for key in ('company_name','short_name','platform_name','logo_url','version')},headers=headers)
        except (psycopg.Error,ValueError):return JSONResponse({'error':'企业展示信息暂不可用'},status_code=503)

    @mcp.custom_route('/api/branding/logo',methods=['GET','HEAD'])
    async def branding_logo(request):
        try:
            row=await run_in_threadpool(load_settings)
            if row['logo'] is None:return Response(status_code=404)
            data=bytes(row['logo']);digest=hashlib.sha256(data).hexdigest()
            if request.query_params.get('v',digest)!=digest:return Response(status_code=404)
            headers={'ETag':'"'+digest+'"','Cache-Control':'public, max-age=31536000, immutable' if request.query_params.get('v') else 'no-cache','X-Content-Type-Options':'nosniff'}
            if request.headers.get('if-none-match')==headers['ETag']:return Response(status_code=304,headers=headers)
            return Response(data,media_type='image/png',headers=headers)
        except (psycopg.Error,ValueError):return Response(status_code=503)

    @mcp.custom_route('/api/settings',methods=['GET','PUT'])
    async def settings(request):
        try:
            if request.method=='GET':data=settings_result(await run_in_threadpool(load_settings))
            else:
                if request.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'请使用JSON提交配置'},status_code=415)
                body=SettingsEdit.model_validate_json(await request.body());data=await run_in_threadpool(save_settings,body,request.state.user)
            return JSONResponse(to_jsonable_python(data))
        except ValidationError:return JSONResponse({'error':'配置字段无效，请检查必填项、长度和企业标识'},status_code=422)
        except PermissionError as exc:return JSONResponse({'error':str(exc)},status_code=403)
        except SettingsConflict as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=422 if request.method=='PUT' else 503)
        except (psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return JSONResponse({'error':'配置正在被其他管理员修改，请刷新后重试'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'配置操作失败，请检查数据库迁移和连接'},status_code=503)

    @mcp.custom_route('/api/settings/audit',methods=['GET'])
    async def settings_audit(request):
        try:
            page=max(1,int(request.query_params.get('page','1')))
            def read():
                with get_connection() as conn:
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    total=conn.execute('SELECT count(*) AS n FROM auth.settings_audit').fetchone()['n'];p=min(page,max(1,(total+19)//20))
                    items=conn.execute('SELECT * FROM auth.settings_audit ORDER BY created_at DESC,audit_id LIMIT 20 OFFSET %s',((p-1)*20,)).fetchall()
                    return {'items':items,'total':total,'page':p,'page_size':20}
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except (ValueError,OverflowError):return JSONResponse({'error':'分页参数无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'配置记录暂时无法读取'},status_code=503)

    @mcp.custom_route('/api/settings/rules',methods=['GET'])
    async def rules(request):return JSONResponse({'items':RULES,'source':'后端业务校验与数据库约束','editable':False})

    @mcp.custom_route('/api/preferences',methods=['GET','PATCH'])
    async def preferences(request):
        try:
            body=None
            if request.method=='PATCH':
                if request.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'请使用JSON提交偏好'},status_code=415)
                body=PreferenceEdit.model_validate_json(await request.body())
            return JSONResponse(to_jsonable_python(await run_in_threadpool(prefs,request.state.user,body)))
        except ValidationError:return JSONResponse({'error':'个人偏好字段无效'},status_code=422)
        except PermissionError as exc:return JSONResponse({'error':str(exc)},status_code=403)
        except ValueError as exc:return JSONResponse({'error':str(exc),'code':'PREFERENCE_CONFLICT'},status_code=409)
        except (psycopg.errors.UniqueViolation,psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return JSONResponse({'error':'偏好已被其他设备修改，请重新载入','code':'PREFERENCE_CONFLICT'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'个人偏好暂时无法同步'},status_code=503)
