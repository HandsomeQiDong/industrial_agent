"""Account-scoped inbox; publishing is a local administrator CLI, never a web endpoint."""
import argparse
import json
from pathlib import Path
from typing import Literal
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

Category = Literal['product','system','business']
VISIBLE = '(n.recipient_id IS NULL OR n.recipient_id=%s) AND n.published_at<=NOW()'


class Publication(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    id: str=Field(min_length=1,max_length=90)
    category: Category
    title: str=Field(min_length=1,max_length=120)
    body: str=Field(min_length=1,max_length=20000)
    recipient: str | None=Field(default=None,min_length=1,max_length=100)
    page_name: Literal['sales.orders','sales.quotes','events.feed','process.bom','planning.plans','planning.work-orders'] | None=None
    record_id: str | None=Field(default=None,min_length=1,max_length=100)

    @model_validator(mode='after')
    def delivery(self):
        if self.category=='business' and not self.recipient:
            raise ValueError('业务通知必须指定 recipient 账号')
        if bool(self.page_name)!=bool(self.record_id):
            raise ValueError('跳转页面和记录编号必须同时填写')
        return self


def publish(conn, items):
    """One transaction for the entire file; stable IDs make deployment retries safe."""
    created=0
    for item in items:
        recipient=None
        if item.recipient:
            user=conn.execute('SELECT user_id FROM auth.users WHERE username=%s AND is_active',(item.recipient,)).fetchone()
            if not user:raise ValueError('接收账号不存在或已停用：'+item.recipient)
            recipient=user['user_id']
        key=item.id+(':'+str(recipient) if recipient else ':all')
        values=(item.category,item.title,item.body,recipient,item.page_name,item.record_id)
        inserted=conn.execute('''INSERT INTO auth.notifications(notice_key,category,title,body,recipient_id,page_name,record_id)
            VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(notice_key) DO NOTHING RETURNING notification_id''',(key,*values)).fetchone()
        if inserted:created+=1
        else:
            old=conn.execute('SELECT category,title,body,recipient_id,page_name,record_id FROM auth.notifications WHERE notice_key=%s',(key,)).fetchone()
            if tuple(old.values())!=values:raise ValueError('已发布通知不可覆盖，请使用新的 id：'+item.id)
    return created


def register_notification_routes(mcp,get_connection):
    def inbox(user,category,page,summary):
        with get_connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            counts=conn.execute('''SELECT n.category,count(*) FILTER(WHERE r.user_id IS NULL) AS unread
                FROM auth.notifications n LEFT JOIN auth.notification_reads r ON r.notification_id=n.notification_id AND r.user_id=%s
                WHERE '''+VISIBLE+' GROUP BY n.category',(user,user)).fetchall()
            unread={key:0 for key in ('product','system','business')}
            unread.update({row['category']:row['unread'] for row in counts})
            if summary:return dict(unread=unread)
            total=conn.execute('SELECT count(*) AS n FROM auth.notifications n WHERE '+VISIBLE+' AND n.category=%s',(user,category)).fetchone()['n']
            page=min(page,max(1,(total+19)//20))
            rows=conn.execute('''SELECT n.notification_id,n.category,n.title,n.body,n.page_name,n.record_id,n.published_at,
                r.read_at FROM auth.notifications n LEFT JOIN auth.notification_reads r ON r.notification_id=n.notification_id AND r.user_id=%s
                WHERE '''+VISIBLE+''' AND n.category=%s ORDER BY n.published_at DESC,n.notification_id DESC LIMIT 20 OFFSET %s''',
                (user,user,category,(page-1)*20)).fetchall()
            return dict(items=rows,total=total,page=page,page_size=20,unread=unread)

    @mcp.custom_route('/api/notifications',methods=['GET'])
    async def notifications(request):
        try:
            category=request.query_params.get('category','product')
            page=int(request.query_params.get('page','1'))
            if category not in ('product','system','business') or not 1<=page<=1000000:raise ValueError()
        except ValueError:return JSONResponse({'error':'通知分类或页码无效'},status_code=422)
        try:
            data=await run_in_threadpool(inbox,request.state.user['user_id'],category,page,request.query_params.get('summary')=='1')
            return JSONResponse(to_jsonable_python(data))
        except psycopg.Error:return JSONResponse({'error':'通知读取失败，请重试或检查迁移011'},status_code=503)

    class ReadBody(BaseModel):
        model_config=ConfigDict(extra='forbid')
        notification_id: UUID | None=None
        category: Category | None=None
        @model_validator(mode='after')
        def one_target(self):
            if bool(self.notification_id)==bool(self.category):raise ValueError('指定单条通知或一个分类')
            return self

    def mark_read(user,body):
        with get_connection() as conn:
            condition=' AND n.notification_id=%s' if body.notification_id else ' AND n.category=%s'
            target=body.notification_id or body.category
            conn.execute('''INSERT INTO auth.notification_reads(user_id,notification_id)
                SELECT %s,n.notification_id FROM auth.notifications n WHERE '''+VISIBLE+condition+
                ' ON CONFLICT DO NOTHING',(user,user,target))

    @mcp.custom_route('/api/notifications/read',methods=['POST'])
    async def read_notification(request):
        try:body=ReadBody.model_validate_json(await request.body())
        except ValidationError:return JSONResponse({'error':'请选择通知或分类'},status_code=422)
        try:
            await run_in_threadpool(mark_read,request.state.user['user_id'],body)
            return JSONResponse({'ok':True})
        except psycopg.Error:return JSONResponse({'error':'已读状态保存失败，请重试'},status_code=503)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='发布产品更新、系统通知和指定账号的业务通知')
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    from server import get_connection
    try:
        raw=json.loads(args.file.read_text(encoding='utf-8-sig'))
        if not isinstance(raw,list) or not 1<=len(raw)<=100:raise ValueError('文件须包含1至100条通知的JSON数组')
        items=[Publication.model_validate(row) for row in raw]
        with get_connection() as conn:count=publish(conn,items)
        print(f'发布完成：新增 {count} 条，已发布的相同内容保持不变。')
    except (OSError,ValueError,psycopg.Error) as exc:
        parser.exit(1,'发布失败，未提交本次文件。请检查通知内容、账号、迁移011及数据库连接。\n')
