"""Standalone CNY quotations. No downstream workflow runs in these transactions."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from urllib.parse import quote
from uuid import UUID, uuid4

import psycopg
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

from quote_print import render_pdf

CENT = Decimal('0.01')
TZ = timezone(timedelta(hours=8))
NO_STORE = {'Cache-Control': 'no-store'}


class Refusal(Exception):
    def __init__(self, message, status=422):
        self.status = status
        super().__init__(message)


def today():
    return datetime.now(TZ).date()


def text(data, key, size, label, default=''):
    value = data.get(key, default)
    if not isinstance(value, str) or len(value) > size or '\x00' in value:
        raise Refusal(f'{label}最多 {size} 字')
    return value.strip()


def number(value, places, label, limit, optional=False):
    if optional and value in (None, ''):
        return None
    s = str(value)
    if len(s) > 30 or not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,' + str(places) + '})?', s):
        raise Refusal(f'{label}须为非负数，最多 {places} 位小数')
    result = Decimal(s)
    if result > limit:
        raise Refusal(f'{label}不得超过 {limit}')
    return result


def words(amount):
    digits = '零壹贰叁肆伍陆柒捌玖'
    yuan, cents = divmod(int(amount * 100), 100)
    result, gap = '', False
    for group in range(3, -1, -1):
        block = yuan // 10000**group % 10000
        if not block:
            gap = bool(result)
            continue
        for power in range(3, -1, -1):
            digit = block // 10**power % 10
            if not digit:
                gap = bool(result)
                continue
            result += ('零' if gap else '') + digits[digit] + ('', '拾', '佰', '仟')[power]
            gap = False
        result += ('', '万', '亿', '万亿')[group]
        gap = False
    jiao, fen = divmod(cents, 10)
    result = (result or '零') + '元'
    if not cents:
        return result + '整'
    if jiao:
        result += digits[jiao] + '角'
    elif yuan:
        result += '零'
    return result + (digits[fen] + '分' if fen else '')


MAX_AMOUNT = Decimal('9999999999999999.99')
MAX_INPUT = Decimal('99999999999999.9999')


def verify(data, amounts, label):
    for key, value in amounts.items():
        if value > MAX_AMOUNT:
            raise Refusal(label + '金额超出上限')
        if key in data and number(data[key], 2, label, MAX_AMOUNT) != value:
            raise Refusal(f'{label}金额与重算结果不一致，请核对后重试')


def item_values(data, n, final):
    label = f'第 {n} 行'
    name = text(data, 'product_name', 100, label+'产品名称')
    q = number(data.get('quantity'), 4, label+'数量', MAX_INPUT, True)
    p = number(data.get('unit_price'), 4, label+'未税单价', MAX_INPUT, True)
    if q == 0 or (final and (not name or q is None or p is None)):
        raise Refusal(label+'请填写产品名称、大于零的数量和未税单价')
    d = number(data.get('discount_rate'), 2, label+'折扣率', 100, True) or Decimal(0)
    t = number(data.get('tax_rate', 13), 2, label+'税率', 100)
    with localcontext() as ctx:
        ctx.prec = 48
        net = ((q or 0) * (p or 0) * (100-d) / 100).quantize(CENT, ROUND_HALF_UP)
        tax = (net*t/100).quantize(CENT, ROUND_HALF_UP)
    amounts = dict(net_amount=net, tax_amount=tax, gross_amount=net+tax)
    verify(data, amounts, label)
    return dict(line_no=n, product_name=name, product_id=UUID(data['product_id']) if data.get('product_id') else None,
                model_spec=text(data,'model_spec',500,label+'规格'), unit=text(data,'unit',20,label+'单位','台'),
                quantity=q, unit_price=p, discount_rate=d, tax_rate=t,
                line_remark=text(data,'line_remark',200,label+'备注'), **amounts)


def values(c, data, user, old, final):
    day = date.fromisoformat(data['quote_date'])
    if not final and not data.get('valid_until'):
        days = c.execute('SELECT validity_days FROM auth.sales_config').fetchone()['validity_days']
        until = day + timedelta(days=days)
    else:
        until = date.fromisoformat(data['valid_until'])
    if until < day:
        raise Refusal('有效期至不能早于报价日期')
    if data.get('currency','CNY') != 'CNY':
        raise Refusal('当前仅支持人民币')
    owner_id = UUID(data.get('sales_owner_id', user['user_id']))
    if old and old['sales_owner_id'] == owner_id:
        owner = old['sales_owner']
    else:
        owner_row = c.execute("""SELECT coalesce(nullif(display_name,''),username) name FROM auth.users
            WHERE user_id=%s AND is_active""", (owner_id,)).fetchone()
        if not owner_row:
            raise Refusal('请选择有效销售负责人')
        owner = owner_row['name']
    company = text(data,'quote_company_name',200,'报价方名称')
    customer = text(data,'customer_name',100,'客户名称')
    if not company and not final:
        company = c.execute('SELECT company_name FROM auth.platform_settings WHERE id=1').fetchone()['company_name']
    if not company:
        raise Refusal('请填写报价方名称')
    if final and not customer:
        raise Refusal('定稿前请填写客户名称')
    rows = data.get('items', [])
    if not isinstance(rows,list) or len(rows)>100 or any(not isinstance(r,dict) for r in rows):
        raise Refusal('请核对明细，最多 100 行')
    if final and not rows:
        raise Refusal('定稿至少需要一条明细')
    items = [item_values(r,n,final) for n,r in enumerate(rows,1)]
    freight = number(data.get('freight_amount',0),2,'运费 / 其他费用',MAX_AMOUNT).quantize(CENT)
    net = sum((i['net_amount'] for i in items), Decimal('0.00'))
    tax = sum((i['tax_amount'] for i in items), Decimal('0.00'))
    amounts = dict(net_total=net, tax_total=tax, gross_total=net+tax+freight)
    verify(data,amounts,'汇总')
    head = dict(title=text(data,'title',100,'标题') or '产品报价单', quote_company_name=company,
        customer_name=customer, customer_id=UUID(data['customer_id']) if data.get('customer_id') else None,
        contact_name=text(data,'contact_name',50,'联系人'), contact_phone=text(data,'contact_phone',30,'联系电话'),
        quote_date=day, valid_until=until, sales_owner_id=owner_id, sales_owner=owner, currency='CNY',
        freight_amount=freight, amount_in_words=words(amounts['gross_total']), **amounts,
        payment_terms=text(data,'payment_terms',500,'付款条件','月结30天'),
        delivery_place=text(data,'delivery_place',500,'交货地点'),
        delivery_period=text(data,'delivery_period',200,'交货周期'), warranty=text(data,'warranty',200,'质保期'),
        quote_note=text(data,'quote_note',4000,'报价说明'), internal_remark=text(data,'internal_remark',4000,'内部备注'))
    return head, items


def reserve(c, actor):
    prefix = today().strftime('QUO-%Y%m%d-')
    c.execute('SELECT pg_advisory_xact_lock(370001)')
    last = c.execute('SELECT max(quote_no) n FROM auth.quote_numbers WHERE quote_no LIKE %s',(prefix+'%',)).fetchone()['n']
    start = int(last[-4:])+1 if last else 1
    for index in range(start,10000):
        number_str = prefix + f'{index:04}'
        if c.execute("""INSERT INTO auth.quote_numbers(quote_no,actor_id) VALUES(%s,%s)
                        ON CONFLICT DO NOTHING RETURNING quote_no""",(number_str,actor)).fetchone():
            return number_str
    raise Refusal('当日报价编号已用完',409)


def event(c, doc, action, actor, **extra):
    payload = dict(event_id=uuid4(),event_type='quote.'+action,occurred_at=datetime.now(timezone.utc),
                   quote_id=doc['id'],quote_no=doc['quote_no'],source_quote_id=doc['source_quote_id'],
                   customer_id=doc['customer_id'],actor_id=actor,schema_version=1,version=doc['version'],**extra)
    c.execute("""INSERT INTO auth.quote_events VALUES
        (%(event_id)s,%(quote_id)s,%(event_type)s,%(occurred_at)s,%(payload)s::jsonb)""",
        {**payload,'payload':json.dumps(to_jsonable_python(payload))})


def listing(c, params, actor, admin):
    page = max(1,int(params.get('page',1)))
    size = min(100,max(1,int(params.get('size',20))))
    args = [admin,actor]
    where = ['(%s OR created_by=%s)']
    if params.get('customer_id'):
        where.append("customer_id=%s")
        args.append(UUID(params['customer_id']))
    if params.get('keyword'):
        where.append("concat_ws(' ',quote_no,title,customer_name) ILIKE %s")
        args.append('%'+params['keyword'].strip()+'%')
    for key, expr in [('status','status='),('from','quote_date>='),('to','quote_date<='),
                      ('valid_from','valid_until>='),('valid_to','valid_until<=')]:
        if params.get(key):
            where.append(expr+'%s')
            args.append(params[key] if key=='status' else date.fromisoformat(params[key]))
    clause = ' FROM auth.quotes WHERE '+' AND '.join(where)
    total = c.execute('SELECT count(*) n'+clause,args).fetchone()['n']
    page = min(page,max(1,(total+size-1)//size))
    items = c.execute("""SELECT id,quote_no,title,customer_name,quote_date,valid_until,gross_total,status,
         sales_owner,version,valid_until<%s AND status<>'VOID' expired""" + clause +
         ' ORDER BY updated_at DESC,id LIMIT %s OFFSET %s',[today(),*args,size,(page-1)*size]).fetchall()
    return dict(page=page,total=total,items=items)


def dispatch(c, user, action, identifier, data):
    actor = user['user_id']
    admin = user['role']=='admin'
    if not admin and (user['role']!='operator' or user.get('sales_job') in ('finance','planner')):
        raise Refusal('当前账号无报价单权限',403)
    if action=='list':
        return listing(c,data,actor,admin)
    if action=='options':
        cfg = c.execute("""SELECT company_name,validity_days FROM auth.platform_settings CROSS JOIN auth.sales_config
                           WHERE platform_settings.id=1""").fetchone()
        owners = c.execute('SELECT user_id,username,display_name FROM auth.users WHERE is_active ORDER BY username').fetchall()
        return dict(**cfg,owners=owners,today=today())
    if action=='reserve':
        return dict(quote_no=reserve(c,actor))
    old = None
    if identifier:
        old = c.execute("""SELECT * FROM auth.quotes WHERE id=%s AND (%s OR created_by=%s)""" +
                        (' FOR UPDATE' if action in ('update','finalize','void') else ' FOR SHARE'),
                        (UUID(identifier),admin,actor)).fetchone()
        if not old:
            raise Refusal('报价单不存在或无权访问',404)
        old['items'] = c.execute('SELECT * FROM auth.quote_items WHERE quote_id=%s ORDER BY line_no',(old['id'],)).fetchall()
        if action=='detail':
            return dict(**old,expired=old['status']!='VOID' and old['valid_until']<today())
        if action in ('print','pdf'):
            pdf = render_pdf(old)
            disposition='inline'
            if action=='pdf':
                event(c,old,'pdf_generated',actor,file_url=f"/api/quotes/{identifier}/pdf")
                disposition='attachment'
            filename = re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',f"报价单_{old['quote_no']}_{old['customer_name']}.pdf")
            return Response(pdf,media_type='application/pdf',headers={**NO_STORE,
                'Content-Disposition':disposition+"; filename*=UTF-8''"+quote(filename)})
        if action!='copy' and data.get('version')!=old['version']:
            raise Refusal('报价单已被修改，请刷新后重试',409)
        if action=='void':
            if old['status']=='VOID':
                raise Refusal('报价单已作废',409)
            reason=text(data,'void_reason',500,'作废原因')
            doc=c.execute("""UPDATE auth.quotes SET status='VOID',void_reason=%s,version=version+1,
                             updated_at=now() WHERE id=%s RETURNING *""",(reason,old['id'])).fetchone()
            event(c,doc,'voided',actor,void_reason=reason)
            return dict(**doc,items=old['items'])
        if action=='copy':
            days=c.execute('SELECT validity_days FROM auth.sales_config').fetchone()['validity_days']
            data={**to_jsonable_python(old),'quote_date':today().isoformat(),
                  'valid_until':(today()+timedelta(days=days)).isoformat()}
        elif old['status']!='DRAFT':
            raise Refusal('已定稿或已作废的报价单不可编辑',409)
        elif action=='finalize' and set(data)=={'version'}:
            data=to_jsonable_python(old)

    final = action in ('finalize','create_final')
    head,items = values(c,data,user,old,final)
    if action=='preview':
        return Response(render_pdf(dict(**head,quote_no=text(data,'quote_no',32,'报价单号'),items=items,status='DRAFT')),
                        media_type='application/pdf',headers=NO_STORE)
    head['status']='FINALIZED' if final else 'DRAFT'
    # Column names come only from the server-side field list above.
    if not old or action=='copy':
        no = data.get('quote_no') if not old else None
        if no:
            if not c.execute('SELECT 1 FROM auth.quote_numbers WHERE quote_no=%s AND actor_id=%s',(no,actor)).fetchone():
                raise Refusal('请使用系统分配的报价单号')
        else:
            no=reserve(c,actor)
        head.update(quote_no=no,created_by=actor,source_quote_id=old['id'] if old else None)
        doc=c.execute(f"""INSERT INTO auth.quotes ({','.join(head)})
                      VALUES ({','.join(['%s']*len(head))}) RETURNING *""",list(head.values())).fetchone()
        event(c,doc,'created',actor)
        if old:
            event(c,doc,'copied',actor,new_quote_id=doc['id'])
    else:
        assignments=','.join(k+'=%s' for k in head)
        doc=c.execute(f"""UPDATE auth.quotes SET {assignments},updated_at=now(),version=version+1
                      WHERE id=%s RETURNING *""",[*head.values(),old['id']]).fetchone()
        c.execute('DELETE FROM auth.quote_items WHERE quote_id=%s',(old['id'],))
        if not final:
            event(c,doc,'updated',actor)
    if final:
        event(c,doc,'finalized',actor,gross_total=doc['gross_total'])
    if items:
        c.cursor().executemany("""INSERT INTO auth.quote_items(quote_id,line_no,product_name,product_id,
            model_spec,unit,quantity,unit_price,discount_rate,tax_rate,net_amount,tax_amount,gross_amount,line_remark)
            VALUES(%(quote_id)s,%(line_no)s,%(product_name)s,%(product_id)s,%(model_spec)s,%(unit)s,
            %(quantity)s,%(unit_price)s,%(discount_rate)s,%(tax_rate)s,%(net_amount)s,%(tax_amount)s,
            %(gross_amount)s,%(line_remark)s)""",[{**r,'quote_id':doc['id']} for r in items])
    saved = c.execute('SELECT * FROM auth.quote_items WHERE quote_id=%s ORDER BY line_no',(doc['id'],)).fetchall()
    return dict(**doc,items=saved,expired=doc['valid_until']<today())


def register(mcp,get_connection):
    def run(user,action,identifier,data):
        with get_connection() as c:
            return dispatch(c,user,action,identifier,data)

    def route(path,method,action):
        @mcp.custom_route('/api/quotes'+path,methods=[method])
        async def handler(request):
            try:
                data = dict(request.query_params) if method=='GET' else json.loads(await request.body() or b'{}',parse_float=Decimal)
                if not isinstance(data,dict):
                    raise Refusal('请检查报价单数据')
                result = await run_in_threadpool(run,request.state.user,action,request.path_params.get('id'),data)
                if isinstance(result,Response):
                    return result
                return JSONResponse(to_jsonable_python(result),201 if action in ('create','create_final','copy') else 200,headers=NO_STORE)
            except Refusal as exc:
                return JSONResponse({'error':str(exc)},exc.status)
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError,ArithmeticError,psycopg.DataError):
                return JSONResponse({'error':'请检查日期、负责人及明细格式'},422)
            except psycopg.IntegrityError:
                return JSONResponse({'error':'单号已使用或报价数据冲突，请刷新后重试'},409)
            except psycopg.Error:
                return JSONResponse({'error':'报价服务暂不可用，请核对数据库迁移'},503)

    route('','GET','list')
    route('','POST','create')
    route('/options','GET','options')
    route('/reserve','POST','reserve')
    route('/preview','POST','preview')
    route('/finalize','POST','create_final')
    route('/{id}','GET','detail')
    route('/{id}','PUT','update')
    for action in ('finalize','copy','void','print','pdf'):
        route('/{id}/'+action,'GET' if action in ('print','pdf') else 'POST',action)
