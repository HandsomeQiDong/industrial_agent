"""Account-bound number reservations; business inserts consume them atomically."""
from contextvars import ContextVar
from uuid import UUID
import psycopg
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

reservation_context=ContextVar('number_reservation',default=None)
PATHS={'customers':'/api/customers','orders':'/api/sales-orders','quotations':'/api/quotations','boms':'/api/boms',
 'products':'/api/products','production-plans':'/api/production-plans','work-orders':'/api/work-orders',
 'categories':'/api/products/categories','templates':'/api/products/templates','racks':'/api/inventory/racks',
 'batches':'/api/inventory/batches','documents':'/api/inventory/documents'}

def register_number_routes(mcp,get_connection):
    @mcp.custom_route('/api/number-reservations',methods=['POST'])
    async def reserve(request):
        try:
            body=await request.json()
            if not isinstance(body,dict) or set(body)-{'kind','token'} or body.get('kind') not in PATHS:raise ValueError('编号类型无效')
            prior=str(UUID(body['token'])) if body.get('token') else None
            def allocate():
                with get_connection() as conn:
                    return conn.execute('SELECT auth.reserve_number(%s,%s,%s) AS value',
                        (body['kind'],request.state.user['user_id'],prior)).fetchone()['value']
            result=await run_in_threadpool(allocate)
            return JSONResponse(result,headers={'Cache-Control':'no-store'})
        except (ValueError,TypeError):return JSONResponse({'error':'编号请求无效'},status_code=422)
        except psycopg.errors.CheckViolation as exc:return JSONResponse({'error':exc.diag.message_primary},status_code=409)
        except psycopg.Error:return JSONResponse({'error':'编号获取失败，请重试；请确认已完成024迁移'},status_code=503)
