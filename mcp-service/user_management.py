"""Internal account management. Never expose auth tables through generic MCP tools."""
from uuid import UUID, uuid4
from typing import Literal

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

ROLE_NAMES={'admin':'系统管理员','operator':'业务操作员','viewer':'只读用户'}
USER_COLUMNS='u.user_id::text,u.username,u.display_name,u.role,u.is_active,u.must_change_password,u.last_login_at,u.created_at,u.updated_at,u.management_version::text AS version'


class UserFields(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    display_name:str=Field(min_length=1,max_length=100)
    role:Literal['admin','operator','viewer']


class UserCreate(UserFields):
    user_id:UUID=Field(default_factory=uuid4)
    username:str=Field(pattern=r'^[A-Za-z0-9_.-]{3,50}$')
    # Passwords preserve spaces, unlike metadata.
    password:str=Field(min_length=10,max_length=128)
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=False)

    @model_validator(mode='after')
    def valid_name(self):
        self.display_name=self.display_name.strip()
        if not self.display_name:raise ValueError('姓名不能为空')
        return self


class UserKey(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    user_id:UUID
    version:str=Field(pattern=r'^[0-9]+$')
    reason:str=Field(min_length=1,max_length=2000)


class UserEdit(UserFields,UserKey):
    pass


class UserAction(UserKey):
    action:Literal['enable','disable','reset-password']
    password:str|None=Field(default=None,min_length=10,max_length=128)
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=False)

    @model_validator(mode='after')
    def valid_action(self):
        self.reason=self.reason.strip()
        if not self.reason:raise ValueError('操作原因不能为空')
        if (self.action=='reset-password') != (self.password is not None):raise ValueError('重置密码时必须提供临时密码')
        return self


class PasswordChange(BaseModel):
    model_config=ConfigDict(extra='forbid')
    current_password:str=Field(min_length=1,max_length=1024)
    new_password:str=Field(min_length=10,max_length=128)


def audit_context(conn,actor,action,reason):
    for key,value in [('app.actor',actor['username']),('app.user_actor_id',str(actor['user_id']) if actor.get('user_id') else ''),
                      ('app.user_action',action),('app.user_reason',reason)]:
        conn.execute('SELECT set_config(%s,%s,TRUE)',(key,value))


def guard(conn):
    conn.execute('UPDATE auth.user_admin_guard SET revision=revision+1 WHERE id=1')


def live_session(conn,actor,admin=False):
    return conn.execute('''SELECT 1 FROM auth.users u JOIN auth.sessions s ON s.user_id=u.user_id
      WHERE u.user_id=%s AND u.is_active AND s.csrf_token=%s AND s.expires_at>NOW()
      AND (%s=FALSE OR (u.role='admin' AND NOT u.must_change_password))''',
      (actor['user_id'],actor['csrf_token'],admin)).fetchone() is not None


def public_user(conn,identifier):
    return conn.execute('SELECT '+USER_COLUMNS+''' ,(SELECT count(*) FROM auth.sessions s
        WHERE s.user_id=u.user_id AND s.expires_at>NOW()) AS active_sessions FROM auth.users u WHERE u.user_id=%s''',
        (identifier,)).fetchone()


def register_user_routes(mcp,get_connection,password_hash,password_matches):
    def listing(params):
        filters=[];values=[]
        if params.get('keyword'):
            filters.append('(u.username ILIKE %s OR u.display_name ILIKE %s)');values.extend(['%'+params['keyword'][:100]+'%']*2)
        if params.get('role'):
            if params['role'] not in ROLE_NAMES:raise ValueError('角色无效')
            filters.append('u.role=%s');values.append(params['role'])
        if params.get('active'):
            if params['active'] not in ('1','0'):raise ValueError('账号状态无效')
            filters.append('u.is_active=%s');values.append(params['active']=='1')
        page=max(1,int(params.get('page','1')));selected=params.get('selected')
        if selected:selected=UUID(selected)
        where=' WHERE '+' AND '.join(filters) if filters else ''
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            total=conn.execute('SELECT count(*) AS n FROM auth.users u'+where,values).fetchone()['n']
            page=min(page,max(1,(total+49)//50))
            items=conn.execute('SELECT '+USER_COLUMNS+' FROM auth.users u'+where+' ORDER BY u.created_at,u.user_id LIMIT 50 OFFSET %s',[*values,(page-1)*50]).fetchall()
            return {'items':items,'selected':public_user(conn,selected) if selected else None,'total':total,'page':page,'page_size':50}

    def history(params):
        identifier=UUID(params.get('user_id',''));page=max(1,int(params.get('page','1')))
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            total=conn.execute('SELECT count(*) AS n FROM auth.user_audit WHERE user_id=%s',(identifier,)).fetchone()['n']
            page=min(page,max(1,(total+19)//20))
            items=conn.execute('''SELECT audit_id::text,actor_name,action,reason,before_data,after_data,created_at
             FROM auth.user_audit WHERE user_id=%s ORDER BY created_at DESC,audit_id LIMIT 20 OFFSET %s''',(identifier,(page-1)*20)).fetchall()
            return {'items':items,'total':total,'page':page,'page_size':20}

    def maintain(method,body,actor):
        with get_connection() as conn:
            guard(conn)
            if not live_session(conn,actor,admin=True):raise PermissionError('账号权限或会话已变化，请重新登录')
            if method=='POST':
                old=public_user(conn,body.user_id)
                if old:
                    hashed=conn.execute('SELECT password_hash FROM auth.users WHERE user_id=%s',(body.user_id,)).fetchone()['password_hash']
                    if all(old[k]==getattr(body,k) for k in ('username','display_name','role')) and old['must_change_password'] and password_matches(body.password,hashed):return old
                    raise ValueError('该新增请求已经处理，请刷新用户列表')
                audit_context(conn,actor,'创建账号','创建内部员工账号')
                conn.execute('''INSERT INTO auth.users(user_id,username,display_name,role,password_hash,must_change_password)
                 VALUES(%s,%s,%s,%s,%s,TRUE)''',(body.user_id,body.username,body.display_name,body.role,password_hash(body.password)))
            else:
                old=conn.execute('SELECT '+USER_COLUMNS+' FROM auth.users u WHERE user_id=%s FOR UPDATE',(body.user_id,)).fetchone()
                if not old or old['version']!=body.version:raise ValueError('账号已被修改，请刷新后重试；输入已保留')
                self_account=str(body.user_id)==str(actor['user_id'])
                if method=='PUT':
                    if self_account and old['role']!=body.role:raise ValueError('不能修改当前账号自己的角色')
                    audit_context(conn,actor,'编辑账号资料',body.reason)
                    conn.execute('UPDATE auth.users SET display_name=%s,role=%s WHERE user_id=%s',(body.display_name,body.role,body.user_id))
                else:
                    if self_account:raise ValueError('不能对当前账号执行此操作；本人改密请进入个人账户')
                    action={'enable':'启用账号','disable':'停用账号','reset-password':'重置密码'}[body.action]
                    audit_context(conn,actor,action,body.reason)
                    if body.action=='reset-password':
                        conn.execute('UPDATE auth.users SET password_hash=%s,must_change_password=TRUE,failed_attempts=0,locked_until=NULL WHERE user_id=%s',
                                     (password_hash(body.password),body.user_id))
                    else:
                        active=body.action=='enable'
                        if active==old['is_active']:raise ValueError('账号状态已变化，请刷新')
                        conn.execute('UPDATE auth.users SET is_active=%s,failed_attempts=0,locked_until=NULL WHERE user_id=%s',(active,body.user_id))
            return public_user(conn,body.user_id)

    def change_password(body,actor):
        with get_connection() as conn:
            user=conn.execute('SELECT * FROM auth.users WHERE user_id=%s FOR UPDATE',(actor['user_id'],)).fetchone()
            if not user or not user['is_active'] or not live_session(conn,actor):return {'error':'账号或会话不可用，请重新登录'},401
            if not password_matches(body.current_password,user['password_hash']):
                conn.execute('''UPDATE auth.users SET failed_attempts=failed_attempts+1,
                  locked_until=CASE WHEN failed_attempts>=4 THEN NOW()+INTERVAL '15 minutes' ELSE locked_until END WHERE user_id=%s''',(user['user_id'],))
                if user['failed_attempts']>=4:
                    conn.execute('DELETE FROM auth.sessions WHERE user_id=%s',(user['user_id'],))
                    return {'error':'当前密码连续验证失败，请稍后重新登录'},401
                return {'error':'当前密码不正确，输入已保留'},422
            if body.current_password==body.new_password:return {'error':'新密码不能与当前密码相同'},422
            audit_context(conn,actor,'修改本人密码','本人修改登录密码')
            conn.execute('UPDATE auth.users SET password_hash=%s,must_change_password=FALSE,failed_attempts=0,locked_until=NULL WHERE user_id=%s',
                         (password_hash(body.new_password),user['user_id']))
            return {'success':True,'message':'密码已修改，请使用新密码重新登录'},200

    @mcp.custom_route('/api/users',methods=['GET','POST','PUT','PATCH'])
    async def users(request):
        try:
            if request.method=='GET':result=await run_in_threadpool(listing,request.query_params)
            else:
                if request.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'请使用 JSON 提交账号资料'},status_code=415)
                model={'POST':UserCreate,'PUT':UserEdit,'PATCH':UserAction}[request.method]
                body=model.model_validate_json(await request.body())
                result=await run_in_threadpool(maintain,request.method,body,request.state.user)
            return JSONResponse(to_jsonable_python(result),status_code=201 if request.method=='POST' else 200)
        except ValidationError:return JSONResponse({'error':'账号字段无效，请检查必填项、账号格式、密码长度与操作原因'},status_code=422)
        except PermissionError as exc:return JSONResponse({'error':str(exc)},status_code=403)
        except (ValueError,OverflowError) as exc:return JSONResponse({'error':str(exc)},status_code=409 if request.method!='GET' else 422)
        except psycopg.errors.UniqueViolation:return JSONResponse({'error':'登录账号已存在，请更换'},status_code=409)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except (psycopg.errors.SerializationFailure,psycopg.errors.DeadlockDetected):return JSONResponse({'error':'账号正在被其他管理员修改，请刷新后重试'},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'账号操作失败，请检查数据库迁移和连接'},status_code=503)

    @mcp.custom_route('/api/users/audit',methods=['GET'])
    async def user_audit(request):
        try:return JSONResponse(to_jsonable_python(await run_in_threadpool(history,request.query_params)))
        except (ValueError,OverflowError):return JSONResponse({'error':'操作记录查询参数无效'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'账号操作记录暂时无法读取'},status_code=503)

    @mcp.custom_route('/api/auth/password',methods=['POST'])
    async def own_password(request):
        try:
            if request.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'请使用 JSON 提交密码'},status_code=415)
            body=PasswordChange.model_validate_json(await request.body())
            result,status=await run_in_threadpool(change_password,body,request.state.user)
            response=JSONResponse(result,status_code=status)
            if status in (200,401):response.delete_cookie('delivery_session')
            return response
        except ValidationError:return JSONResponse({'error':'请填写当前密码及10至128位新密码'},status_code=422)
        except psycopg.Error:return JSONResponse({'error':'密码修改失败，输入已保留，请重试'},status_code=503)
