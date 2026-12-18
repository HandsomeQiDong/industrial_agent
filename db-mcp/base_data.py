"""Shared currency and unit catalog; admin-only, versioned configuration changes."""
from typing import Literal
import psycopg
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from user_management import guard, live_session, audit_context

class BaseDataEdit(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    category:Literal['currency','unit']
    code:str=Field(min_length=1,max_length=20)
    is_active:StrictBool
    is_default:StrictBool
    sort_order:int=Field(strict=True,ge=0,le=9999)
    version:str=Field(pattern=r'^[0-9]+$')
    reason:str=Field(min_length=1,max_length=2000)

def register_base_data_routes(mcp,get_connection):
    def read():
        with get_connection() as conn:
            conn.execute('SET TRANSACTION READ ONLY')
            return {'items':conn.execute('SELECT *,version::text AS version FROM auth.base_data ORDER BY category,sort_order,code').fetchall()}

    def edit(body,actor):
        with get_connection() as conn:
            guard(conn)
            if not live_session(conn,actor,admin=True):raise PermissionError('仅系统管理员可维护基础数据')
            row=conn.execute('SELECT * FROM auth.base_data WHERE category=%s AND code=%s FOR UPDATE',(body.category,body.code)).fetchone()
            if not row or str(row['version'])!=body.version:raise ValueError('基础数据已被修改，请重新载入')
            if body.is_default and not body.is_active:raise ValueError('默认选项必须启用')
            if row['is_default'] and not body.is_default:raise ValueError('请先将同类的其他启用选项设为默认值')
            audit_context(conn,actor,'base-data',body.reason)
            if body.is_default and not row['is_default']:
                conn.execute('UPDATE auth.base_data SET is_default=FALSE WHERE category=%s AND is_default',(body.category,))
            conn.execute('UPDATE auth.base_data SET is_active=%s,is_default=%s,sort_order=%s WHERE category=%s AND code=%s',
                (body.is_active,body.is_default,body.sort_order,body.category,body.code))
        return read()

    @mcp.custom_route('/api/base-data',methods=['GET','PATCH'])
    async def base_data(request):
        try:
            if request.method=='GET':data=await run_in_threadpool(read)
            else:
                body=BaseDataEdit.model_validate_json(await request.body())
                data=await run_in_threadpool(edit,body,request.state.user)
            return JSONResponse(to_jsonable_python(data),headers={'Cache-Control':'no-store'})
        except ValidationError:return JSONResponse({'error':'基础数据字段无效，请检查状态、排序和修改原因'},status_code=422)
        except PermissionError as exc:return JSONResponse({'error':str(exc)},status_code=403)
        except ValueError as exc:return JSONResponse({'error':str(exc)},status_code=409)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary if not exc.diag.constraint_name else '默认选项必须启用'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'基础数据操作失败，请检查迁移和连接后重试'},status_code=503)
