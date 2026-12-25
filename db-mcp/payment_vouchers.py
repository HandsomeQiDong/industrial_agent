"""Payment voucher attachments. Uploads never alter the order or payment ledger."""
import json
from urllib.parse import quote
from uuid import UUID

import psycopg
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

import sales_access
from payment_voucher_rules import MAX_REQUEST_BYTES, permitted, validate_file


def register_payment_voucher_routes(mcp, get_connection):
    def check_order(conn, user, order_id):
        if not isinstance(order_id, str) or not order_id or len(order_id) > 50:
            raise ValueError('订单编号无效')
        sales_access.check(conn, user, 'order', order_id)
        if not conn.execute('SELECT 1 FROM public.sales_order_headers WHERE order_id=%s', (order_id,)).fetchone():
            raise ValueError('订单不存在或无权查看')

    def list_files(user, order_id):
        with get_connection() as conn:
            check_order(conn, user, order_id)
            rows = conn.execute('''SELECT id,file_name,file_type,octet_length(content) AS size,uploaded_by,uploaded_at
                FROM auth.sales_payment_vouchers WHERE order_id=%s AND deleted_at IS NULL ORDER BY uploaded_at DESC,id DESC''', (order_id,)).fetchall()
            return {'items': rows}

    def save_file(user, payload):
        if not isinstance(payload, dict) or set(payload) != {'order_id', 'file_name', 'content'}:
            raise ValueError('请检查上传内容')
        name, file_type, content = validate_file(payload['file_name'], payload['content'])
        with get_connection() as conn:
            check_order(conn, user, payload['order_id'])
            return conn.execute('''INSERT INTO auth.sales_payment_vouchers(order_id,file_name,file_type,content,uploaded_by)
                VALUES(%s,%s,%s,%s,%s) RETURNING id,file_name,file_type,octet_length(content) AS size,uploaded_by,uploaded_at''',
                (payload['order_id'], name, file_type, content, user['username'])).fetchone()

    def read_file(user, identifier):
        try:
            voucher_id = UUID(identifier)
        except (TypeError, ValueError):
            raise ValueError('凭证不存在或无权查看') from None
        with get_connection() as conn:
            row = conn.execute('SELECT order_id,file_name,file_type,content FROM auth.sales_payment_vouchers WHERE id=%s AND deleted_at IS NULL', (voucher_id,)).fetchone()
            if not row:
                raise ValueError('凭证不存在或无权查看')
            try:
                check_order(conn, user, row['order_id'])
            except ValueError:
                raise ValueError('凭证不存在或无权查看') from None
            return row

    def delete_file(user, identifier):
        try:
            voucher_id = UUID(identifier)
        except (TypeError, ValueError):
            raise ValueError('凭证不存在或无权操作') from None
        with get_connection() as conn:
            row = conn.execute('SELECT order_id FROM auth.sales_payment_vouchers WHERE id=%s AND deleted_at IS NULL FOR UPDATE', (voucher_id,)).fetchone()
            if not row:
                raise ValueError('凭证不存在或无权操作')
            try:
                check_order(conn, user, row['order_id'])
            except ValueError:
                raise ValueError('凭证不存在或无权操作') from None
            conn.execute('UPDATE auth.sales_payment_vouchers SET deleted_at=clock_timestamp(), deleted_by=%s WHERE id=%s AND deleted_at IS NULL', (user['username'], voucher_id))

    def failure(exc):
        if isinstance(exc, ValueError):
            return JSONResponse({'error': str(exc)}, status_code=400)
        return JSONResponse({'error': '凭证服务暂不可用，请检查数据库迁移和连接'}, status_code=503)

    @mcp.custom_route('/api/sales-orders/vouchers', methods=['GET', 'POST'])
    async def vouchers(request):
        user = request.state.user
        if not permitted(user):
            return JSONResponse({'error': '当前账号无权查看或上传付款凭证'}, status_code=403)
        try:
            if request.method == 'GET':
                result = await run_in_threadpool(list_files, user, request.query_params.get('order_id', ''))
                return JSONResponse(to_jsonable_python(result), headers={'Cache-Control': 'no-store'})
            if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
                return JSONResponse({'error': '请使用 JSON 上传'}, status_code=415)
            chunks, total = [], 0
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_REQUEST_BYTES:
                    return JSONResponse({'error': '文件须为 5 MB 以内的 PDF、PNG 或 JPEG'}, status_code=413)
                chunks.append(chunk)
            try:
                payload = json.loads(b''.join(chunks))
            except (ValueError, UnicodeDecodeError):
                raise ValueError('上传内容无效') from None
            result = await run_in_threadpool(save_file, user, payload)
            return JSONResponse(to_jsonable_python(result), status_code=201, headers={'Cache-Control': 'no-store'})
        except (psycopg.Error, ValueError) as exc:
            return failure(exc)

    @mcp.custom_route('/api/sales-orders/vouchers/file', methods=['GET', 'DELETE'])
    async def voucher_file(request):
        user = request.state.user
        if not permitted(user):
            return JSONResponse({'error': '当前账号无权查看付款凭证'}, status_code=403)
        try:
            if request.method == 'DELETE':
                await run_in_threadpool(delete_file, user, request.query_params.get('id', ''))
                return Response(status_code=204, headers={'Cache-Control': 'no-store'})
            row = await run_in_threadpool(read_file, user, request.query_params.get('id', ''))
            return Response(bytes(row['content']), media_type=row['file_type'], headers={
                'Content-Disposition': "attachment; filename=payment-voucher; filename*=UTF-8''" + quote(row['file_name'], safe=''),
                'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
                'Content-Security-Policy': "sandbox; default-src 'none'"})
        except (psycopg.Error, ValueError) as exc:
            return failure(exc)
