"""Sales follow-through. All business amounts remain PostgreSQL numerics."""
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from hashlib import sha256
import logging
import secrets
import sales_access
from uuid import UUID
import psycopg
from psycopg.types.json import Jsonb
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from user_management import audit_context

STAGES = ['待排产','已排产','生产中','待发运','已发运','已签收','已取消']
REASONS = {'NO_BOM':'无可用 BOM','NO_PROCESS':'无已发布工艺路线','NO_CAPACITY':'无可用产能数据',
           'NO_STOCK_DATA':'无库存数据','UNSCHEDULED':'未确认足量计划','SHORT':'库存不足'}


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def event(c, entity, ref, action, actor, **detail):
    c.execute('INSERT INTO auth.sales_events(entity,ref,action,actor,detail) VALUES(%s,%s,%s,%s,%s)',
              (entity,str(ref),action,actor,Jsonb(to_jsonable_python(detail))))


def history(c, entity, ref):
    return c.execute("""SELECT action,actor,created_at,detail FROM auth.sales_events
      WHERE entity=%s AND ref=%s ORDER BY id DESC LIMIT 100""",(entity,str(ref))).fetchall()


def assess(r):
    qty = r['quantity']
    stock = r.get('available', r['stock'])
    causes = []
    if r['manufacture']:
        if not r['bom']: causes.append('NO_BOM')
        if not r['process_ready']: causes.append('NO_PROCESS')
    if stock is None: causes.append('NO_STOCK_DATA')
    elif stock < qty - r.get('shipped',0): causes.append('SHORT')
    eta = None
    if r.get('stage') == 6:
        basis = '已取消'
    elif r.get('stage') == 5:
        eta, basis = r['actual_delivery_date'], '已签收'
        causes.clear()
    elif r.get('stage') == 4:
        basis = '已发运，待签收'
        causes.clear()
    elif r.get('allocated',0) >= qty-r.get('shipped',0):
        eta, basis = today(), '本单已占用足量成品'
    elif r.get('stage') == 3:
        basis = '已完工未入库' if r['received']<r['good'] else '已入库，待核对可用库存'
    elif r.get('scrap') and r['good']<qty:
        basis = '报废后合格不足，待补产或确认库存'
    elif r.get('planned',0) >= qty:
        eta, basis = r['finish_date'], '确认计划完工日'
    else:
        if r['manufacture']: causes += ['UNSCHEDULED','NO_CAPACITY']
        basis = '，'.join(REASONS[x] for x in causes)
    return dict(eta=eta,basis=basis,causes=causes)


PROGRESS = """WITH lines AS (
 SELECT p.*,r.*,coalesce(a.reserved,0) reserved,
 CASE WHEN r.stock IS NOT NULL THEN greatest(0,r.stock-coalesce(a.reserved,0))+p.allocated END available,
 CASE WHEN p.stage=5 THEN p.actual_delivery_date WHEN p.stage IN (4,6) THEN NULL
 WHEN p.allocated>=p.quantity-p.shipped THEN (now() AT TIME ZONE 'Asia/Shanghai')::date
 WHEN p.stage=3 OR (p.scrap>0 AND p.good<p.quantity) THEN NULL
 WHEN p.planned>=p.quantity THEN p.finish_date END suggestion
 FROM auth.sales_lines p
 LEFT JOIN auth.sales_reserved a ON a.product_id=p.product_id AND a.unit=p.unit
 CROSS JOIN LATERAL auth.sales_ready(p.product_id,p.product,p.product_model,p.unit,p.customer_id,
 (SELECT bom_id FROM orders WHERE order_id=p.line_id)) r
 WHERE (%(id)s='' OR p.sales_order_id=%(id)s)
), summary AS (
 SELECT sales_order_id AS order_id,min(stage) phase,sum(plan_count) plans,sum(work_count) works,
 max(changed) changed,CASE WHEN bool_and(stage=6 OR suggestion IS NOT NULL) THEN max(suggestion) END eta,
 CASE WHEN min(stage)=5 THEN max(actual_delivery_date) END signed_date,
 jsonb_agg(to_jsonb(lines) ORDER BY line_number) lines
 FROM lines GROUP BY sales_order_id
)
SELECT s.*,d.customer,d.customer_id,d.owner_name,d.status,d.due_date,d.quantity,d.unit,d.items_count,
 d.actual_delivery_date,d.updated_at,d.shipped,d.signed,d.grand_total,(d.status<>'已取消' AND b.overdue>0) payment_overdue,count(*) OVER() total
 FROM summary s JOIN auth.sales_documents d USING(order_id)
 JOIN auth.sales_balances b USING(order_id)
 WHERE (%(q)s='' OR concat_ws(' ',d.order_id,d.customer) ILIKE '%%'||%(q)s||'%%')
 AND (%(team)s::text[] IS NULL OR d.customer_id IN (SELECT customer_id FROM customers WHERE owner_name=ANY(%(team)s::text[])))
 AND (%(owner)s='' OR d.owner_name ILIKE '%%'||%(owner)s||'%%')
 AND (%(phase)s=-1 OR s.phase=%(phase)s)
 AND d.due_date BETWEEN coalesce(nullif(%(start)s,'')::date,'-infinity') AND coalesce(nullif(%(end)s,'')::date,'infinity')
 ORDER BY d.updated_at DESC,d.order_id LIMIT 50 OFFSET %(offset)s"""


def tracking(c, params,team=None):
    page = max(1,int(params.get('page',1)))
    args = {k:params.get(k,'') for k in ('id','q','owner','start','end')}
    args.update(team=team,phase=int(params.get('phase') or -1),offset=(page-1)*50)
    rows = c.execute(PROGRESS,args).fetchall()
    for doc in rows:
        doc['stage'] = STAGES[doc['phase']]
        risks = {'回款逾期'} if doc['payment_overdue'] else set()
        for line in doc['lines']:
            stage = line['stage']
            line['status'] = line['stage_name'] = STAGES[stage]
            line.update(assess(line))
            flags = []
            if stage in (4,5) and line['open_count']:flags.append('工单待结案')
            if stage<5 and line['due_date']<today().isoformat():
                flags.append(['超期未排产','超期未完工','超期未完工','逾期未交付','逾期未签收'][stage])
            if stage<5 and line['eta'] and str(line['eta'])>line['due_date']: flags.append('预计延期')
            gap=min(line['scrap'],max(0,line['planned']-line['good']))
            line['gap']=gap
            if gap and stage<5:
                coverage=min(gap,max(0,line['allocated']+line['shipped']-line['received']))
                line['coverage']=coverage
                flags.append(f"合格缺口 {gap} {line['unit']}，库存覆盖 {coverage}，"+('请核对补产' if coverage<gap else '按占用发货'))
            if stage==3: flags.append('已完工未入库' if line['received']<line['good'] else '已完工未出库')
            if 0<line['signed']<line['quantity']: flags.append('部分签收')
            if 0<line['shipped']<line['quantity']: flags.append('部分出库')
            if stage==0 and line['plan_count']: flags.append('计划待确认')
            line['risks']=flags
            risks.update(flags)
            if args['id']:
                key=(line['line_id'],)
                line['plans']=c.execute("SELECT plan_number,plan_id,CASE WHEN status='已确认' AND ex.open_count=0 AND ex.good_quantity>=p.quantity THEN '可关闭' ELSE status END status FROM production_plans p JOIN plan_execution ex USING(plan_id) WHERE order_id=%s ORDER BY created_at",key).fetchall()
                line['works']=c.execute("SELECT work_order_number,work_order_id,status FROM production_work_orders WHERE order_id=%s ORDER BY created_at",key).fetchall()
                line['shipments']=c.execute("""SELECT document_number,document_id,d.status,x.tracking_number,x.signed_date,
                  (SELECT string_agg(b.batch_code||' × '||trim_scale(-l.quantity)::text,'、')
                   FROM inventory_ledger l JOIN inventory_batches b USING(batch_id)
                   WHERE l.document_id=d.document_id AND l.reverses_id IS NULL) batches
                  FROM inventory_documents d LEFT JOIN delivery_shipments x USING(document_id)
                  WHERE order_id=%s AND kind='销售出库' ORDER BY d.created_at""",key).fetchall()
                line['history']=history(c,'line',line['line_id'])
        doc['risks']=sorted(risks)
        doc['causes']=sorted({cause for line in doc['lines'] for cause in line['causes']})
    return dict(items=rows,page=page,total=rows[0]['total'] if rows else 0)


def make_plan(c,line,owner,automatic=False,finish=None):
    c.execute('SELECT order_id FROM orders WHERE order_id=%s FOR UPDATE',(line,))
    row=c.execute("""SELECT o.*,r.* FROM orders o CROSS JOIN LATERAL
        auth.sales_ready(o.product_id,o.product,o.product_model,o.unit,o.customer_id,o.bom_id) r
        WHERE o.order_id=%s AND o.status NOT IN ('已交付','已取消')""",(line,)).fetchone()
    if not row or not row['manufacture'] or not row['bom'] or row['quantity']%1:
        if automatic: return
        raise ValueError('需可制造、有效 BOM 和整数生产数量，请先核对订单与计量单位')
    if c.execute("SELECT 1 FROM production_plans WHERE order_id=%s AND status<>'已取消'",(line,)).fetchone():
        raise ValueError('该明细已有计划，请刷新查看')
    start=max(row['order_date'],today())
    return c.execute("""INSERT INTO production_plans(order_id,bom_id,owner_id,quantity,start_date,finish_date,remark)
        VALUES(%s,%s,%s,%s,%s,%s,'来源销售订单，待计划员核定日期与产能') RETURNING plan_id,plan_number""",
        (line,row['bom'],owner,int(row['quantity']),start,finish or max(start,row['due_date']))).fetchone()


def auto_plans(c,order_id,user):
    if user and c.execute('SELECT auto_plan FROM auth.sales_config').fetchone()['auto_plan']:
        for row in c.execute('SELECT order_id FROM orders WHERE sales_order_id=%s',(order_id,)).fetchall():
            make_plan(c,row['order_id'],user['user_id'],True)


def price_info(c,pid,cid,currency):
    base=c.execute("""SELECT p.price,p.floor_price,p.tax FROM auth.sales_prices p
        WHERE product_id=%s AND customer_id IS NULL AND segment IS NULL AND currency=%s""",(pid,currency)).fetchone() or {}
    deal=c.execute("""SELECT price,tax FROM auth.sales_prices WHERE product_id=%s AND currency=%s
      AND (customer_id=%s OR segment=(SELECT status FROM customers WHERE customer_id=%s))
      ORDER BY customer_id NULLS LAST LIMIT 1""",(pid,currency,cid,cid)).fetchone() or {}
    last=c.execute("""SELECT line_unit_price FROM orders WHERE product_id=%s AND customer_id=%s AND status<>'已取消'
        AND line_unit_price IS NOT NULL ORDER BY order_date DESC,created_at DESC LIMIT 1""",(pid,cid)).fetchone() if currency=='CNY' else None
    for amount,source in [(deal.get('price'),'协议价'),(base.get('price'),'标准售价'),(last and last['line_unit_price'],'最近成交价'),(None,'未维护价格')]:
        if amount is not None or source=='未维护价格':break
    tax=next((x for x in [deal.get('tax'),base.get('tax'),c.execute('SELECT tax FROM auth.sales_config').fetchone()['tax']] if x is not None),None)
    return dict(price=amount,source=source,tax=tax,floor=base.get('floor_price'))


def review(c,q):
    rules=c.execute('SELECT * FROM auth.sales_config').fetchone()
    items=c.execute("""SELECT i.*,r.* FROM quotation_items i CROSS JOIN LATERAL
        auth.sales_ready(i.product_id,i.product,i.product_model,i.unit,%s) r
        WHERE quotation_id=%s ORDER BY line_number""",(q['customer_id'],q['quotation_id'])).fetchall()
    risks=[]
    missing=[]
    facts=[]
    for i in items:
        p=price_info(c,i['product_id'],q['customer_id'],q['currency'])
        if i['manufacture'] and not i['bom']: missing.append(i['line_number'])
        if (p['floor'] is not None and i['unit_price']*(100-i['discount_percent']) < p['floor']*100
            or rules['discount_limit'] is not None and i['discount_percent']>rules['discount_limit']):
            risks.append(i['line_number'])
        facts.append([i['line_number'],p['price'],i['unit_price'],i['discount_percent'],p['floor'],rules['discount_limit']])
    saved=c.execute('SELECT * FROM auth.sales_actions WHERE quotation_id=%s',(q['quotation_id'],)).fetchone()
    facts=to_jsonable_python(facts)
    balance=credit(c,q['customer_id'])
    gross=sum(i['net_amount']+i['tax_amount'] for i in items)+(q['shipping_fee'] or 0)
    code=None
    if balance and not q['converted_at']:
        if balance['overdue']>0:code='CREDIT_OVERDUE'
        elif balance['remaining'] is not None and gross>balance['remaining']:code='CREDIT_LIMIT'
    bom_blocked=bool(missing and rules['require_bom'])
    unlinked=[i['line_number'] for i in items if not i['product_id'] and (rules['require_bom'] or rules['discount_limit'] is not None)]
    return dict(risks=risks,missing=missing,blocked=bool(code or bom_blocked or unlinked),snapshot=facts,
                bom_blocked=bom_blocked,unlinked=unlinked,credit_code=code,
                pending=bool(risks and not(saved and saved['approved'] and saved['snapshot']==facts)))


def guard_quote(c,q,convert=False,light=False):
    check=review(c,q)
    if not light and check['pending']: raise ValueError('特价或超折扣报价须先经销售主管或管理员审批')
    if check['unlinked']:raise ValueError('请先关联产品档案' if light else '请先关联产品档案，再进行审批、发送或转单')
    if convert and check['bom_blocked']: raise ValueError('存在缺少可用 BOM 的自产产品，暂不能转单')


def check_prices(c,qid,reason,actor):
    q=c.execute('SELECT * FROM quotations WHERE quotation_id=%s',(qid,)).fetchone()
    check=review(c,q)
    changes=[v for v in check['snapshot'] if v[1] is not None and Decimal(v[1])!=Decimal(v[2])]
    if changes and not reason.strip():raise ValueError('修改建议单价须填写调价原因')
    if changes or check['risks']:
        event(c,'quote',qid,'价格复核',actor,changes=changes,risks=check['risks'],reason=reason)
    c.execute('DELETE FROM auth.sales_actions WHERE quotation_id=%s',(qid,))


def rejection(message):
    if '信用额度' in message:return dict(error=message,code='CREDIT_LIMIT')
    if '逾期应收' in message:return dict(error=message,code='CREDIT_OVERDUE')
    return dict(error=message)


def record_credit_block(connection,actor,ref,reason):
    if '信用额度' not in reason and '逾期应收' not in reason:return
    # The failed document transaction has rolled back. Persist the refusal separately.
    with connection() as c:
        event(c,'credit',ref,'信用拦截',actor,reason=reason)


def credit(c,cid):
    return c.execute("""SELECT x.credit_limit,coalesce(sum(b.outstanding),0) used,
        x.credit_limit-coalesce(sum(b.outstanding),0) remaining,coalesce(sum(b.overdue),0) overdue
        FROM customers x LEFT JOIN auth.sales_balances b ON b.customer_id=x.customer_id AND b.status<>'已取消'
        WHERE x.customer_id=%s GROUP BY x.customer_id""",(cid,)).fetchone()

def snapshot(c,q):
    fields=('quotation_number','revision','title','seller_name','quote_date','delivery_date','valid_until','payment_terms','currency','shipping_fee')
    result={k:q[k] for k in fields}
    result['customer']=q['customer_snapshot']['customer_name']
    result['items']=c.execute("""SELECT product,product_model,unit,quantity,unit_price,discount_percent,tax_percent,
      net_amount,tax_amount FROM quotation_items WHERE quotation_id=%s ORDER BY line_number""",(q['quotation_id'],)).fetchall()
    result['total']=sum(i['net_amount']+i['tax_amount'] for i in result['items'])+q['shipping_fee']
    return to_jsonable_python(result)


def quote_pdf(q):
    """Paginated customer snapshot with PDF's predefined Simplified Chinese CID font."""
    from textwrap import wrap
    lines=[q['title'], q['quotation_number']+' / V'+str(q['revision']), '报价企业 '+q['seller_name'],
           '客户 '+q['customer'], '报价日期 '+q['quote_date']+'   有效至 '+q['valid_until']+'   计划交付 '+q['delivery_date']]
    for n,i in enumerate(q['items'],1):
        lines += [f"{n}. {i['product']}  {i['product_model'] or ''}",
                  f"数量 {i['quantity']} {i['unit']}    未税单价 {i['unit_price']}   折扣 {i['discount_percent']}%",
                  f"未税金额 {i['net_amount']}    税率 {i['tax_percent']}%    税额 {i['tax_amount']}"]
    lines += ['含税运费 '+q['shipping_fee'], '含税总额 '+q['currency']+' '+q['total'],'付款条件 '+(q['payment_terms'] or '—')]
    lines=[part for line in lines for part in wrap(line,width=43)]
    objects=['<< /Type /Catalog /Pages 2 0 R >>','',
        '<< /Type /Font /Subtype /Type0 /BaseFont /STSong-Light /Encoding /UniGB-UCS2-H /DescendantFonts [4 0 R] >>',
        '<< /Type /Font /Subtype /CIDFontType0 /BaseFont /STSong-Light /CIDSystemInfo << /Registry (Adobe) /Ordering (GB1) /Supplement 4 >> >>']
    pages=[]
    for pos in range(0,len(lines),37):
        pages.append(f'{len(objects)+1} 0 R')
        content='BT /F1 11 Tf 45 810 Td 20 TL '+''.join('<'+line.encode('utf-16-be').hex()+"> Tj T* " for line in lines[pos:pos+37])+'ET'
        objects.extend(['<< /Type /Page /MediaBox [0 0 595 842] /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >> /Contents '+str(len(objects)+2)+' 0 R >>',
            f'<< /Length {len(content)} >>\nstream\n{content}\nendstream'])
    objects[1]=f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(pages)}] >>"
    output=bytearray(b'%PDF-1.4\n')
    index=['0000000000 65535 f ']
    for n,obj in enumerate(objects,1):
        index.append(f'{len(output):010} 00000 n ')
        output.extend(f'{n} 0 obj\n{obj}\nendobj\n'.encode())
    offset=len(output)
    output.extend((f'xref\n0 {len(index)}\n'+'\n'.join(index)+f'\ntrailer\n<< /Root 1 0 R /Size {len(index)} >>\nstartxref\n{offset}\n%%EOF').encode())
    return bytes(output)


def receipt(c,data,client):
    token=data.get('token','')
    if not isinstance(token,str) or len(token)!=43: raise ValueError('确认链接无效，请联系销售重新发送')
    row=c.execute("""SELECT q.*,s.snapshot,s.id FROM auth.quote_shares s JOIN quotations q USING(quotation_id)
      WHERE s.token_hash=%s FOR UPDATE OF q""",(sha256(token.encode()).hexdigest(),)).fetchone()
    if not row or row['valid_until']<today() or row['converted_at'] or row['status'] not in ('已报价','已接受','已拒绝'):
        raise ValueError('链接无效、已过期或报价已关闭，请联系销售')
    qid=row['quotation_id']
    latest=c.execute('SELECT id FROM auth.quote_shares WHERE quotation_id=%s ORDER BY created_at DESC LIMIT 1',(qid,)).fetchone()
    if latest['id']!=row['id']:raise ValueError('请使用销售最新发送的链接')
    action=data.get('reply')
    if action is not None:
        if action not in ('已接受','已拒绝'): raise ValueError('请选择接受或拒绝')
        note=field(data,'note',1000,False)
        c.execute("SELECT set_config('app.receipt',%s,true)",(str(qid),))
        c.execute('UPDATE quotations SET status=%s,feedback=%s,updated_at=now() WHERE quotation_id=%s',(action,note,qid))
        event(c,'quote',qid,'客户'+action,'客户',share=row['id'],before=row['status'],after=action,note=note,**client)
    return dict(quote=row['snapshot'],status=action or row['status'])


def field(data,key,size=100,required=True):
    value=data.get(key,'')
    if not isinstance(value,str) or len(value)>size or (required and not value.strip()):
        raise ValueError('请检查必填内容和长度')
    return value.strip()


def access(user,job=None):
    if user['role']=='operator' and job and user.get('sales_job')==job:return
    if user['role']!='admin':raise PermissionError('需要管理员权限')


def finance(c,d,actor):
    oid=field(d,'id')
    if not c.execute('SELECT 1 FROM sales_order_headers WHERE order_id=%s FOR UPDATE',(oid,)).fetchone():
        raise ValueError('订单不存在')
    balance=c.execute('SELECT * FROM auth.sales_balances WHERE order_id=%s',(oid,)).fetchone()
    if balance['total'] is None or balance['status']=='已取消':raise ValueError('未定价或已取消的订单不能登记')
    amount=Decimal(str(d['amount']))
    if not amount.is_finite() or amount<=0 or amount.as_tuple().exponent < -2: raise ValueError('金额须为正数且最多两位小数')
    kind=field(d,'kind')
    booked=c.execute("SELECT coalesce(sum(amount),0) n FROM auth.sales_entries WHERE order_id=%s AND kind=%s",(oid,kind)).fetchone()['n']
    if amount+booked>balance['total']: raise ValueError('累计登记金额超过订单总额')
    number=field(d,'number')
    entry=c.execute("""INSERT INTO auth.sales_entries(order_id,kind,number,amount,business_date,note,actor)
      VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(oid,kind,number,amount,date.fromisoformat(d['date']),field(d,'note',2000,False),actor)).fetchone()
    if kind=='合同':
        import base64
        attachment=None
        if d.get('attachment'):
            attachment=base64.b64decode(field(d,'attachment',7000000),validate=True)
            if len(attachment)>5242880 or not attachment.startswith(b'%PDF-'):
                raise ValueError('请上传不超过 5 MB 的 PDF 合同')
        c.execute("""INSERT INTO auth.sales_contracts(entry_id,seller,buyer,terms,attachment)
            VALUES(%s,%s,%s,%s,%s)""",(entry['id'],field(d,'seller',200),balance['customer'],field(d,'terms',10000,False),attachment))
    event(c,'order',oid,kind,actor,number=number,amount=amount)
    return {}


def import_customers(c,data,model,actor,team=None):
    import csv,io
    from pydantic import ValidationError
    text=field(data,'csv',500000).lstrip('\ufeff')
    reader=csv.DictReader(io.StringIO(text))
    headers=['客户名称','税号','联系人','联系电话','行业','客户来源','销售负责人']
    if reader.fieldnames!=headers:raise ValueError('请使用客户导入模板，保留表头顺序')
    result=[]
    names=set()
    taxes=set()
    saved=0
    rules=c.execute('SELECT industries,sources FROM auth.sales_config').fetchone()
    owners={r['username'] for r in c.execute('SELECT username FROM auth.users WHERE is_active')}
    for n,row in enumerate(reader,2):
        if n>501:raise ValueError('每次最多导入 500 行')
        issue=''
        try:
            if None in row:raise ValueError('列数不匹配')
            form=model(customer_name=row['客户名称'],tax_id=row['税号'],contact_name=row['联系人'],phone=row['联系电话'],
                industry=row['行业'],source=row['客户来源'],owner_name=row['销售负责人'])
            key=form.customer_name.lower()
            tax=(form.tax_id or '').lower()
            if team is not None and form.owner_name not in team:raise ValueError('请选择本团队负责人')
            if form.owner_name and form.owner_name not in owners:raise ValueError('负责人账号不存在')
            if any(x and opts and x not in opts for x,opts in [(form.industry,rules['industries']),(form.source,rules['sources'])]):
                raise ValueError('行业或来源不在已维护字典内')
            if key in names or tax in taxes or c.execute("""SELECT 1 FROM customers WHERE lower(trim(customer_name))=%s
                OR lower(trim(tax_id))=nullif(%s,'')""",(key,tax)).fetchone():raise ValueError('客户名称或税号重复')
            if data.get('confirm') is True:
                with c.transaction():
                    c.execute("""INSERT INTO customers(customer_name,tax_id,contact_name,phone,industry,source,owner_name)
                     VALUES(%s,%s,%s,%s,%s,%s,%s)""",(form.customer_name,form.tax_id,form.contact_name,form.phone,form.industry,form.source,form.owner_name))
                saved+=1
            names.add(key)
            if tax:taxes.add(tax)
        except (ValidationError,psycopg.IntegrityError):issue='字段无效或记录冲突'
        except ValueError as exc:issue=str(exc)
        result.append(dict(line=n,name=row['客户名称'],error=issue))
    if saved:event(c,'customer','batch','导入客户',actor,count=saved)
    return dict(rows=result,saved=saved)


def dispatch(c,op,d,user,customer_form):
    actor=user['username']
    ref=d.get('id','')
    sales_access.guard_flow(c,user,op,d)
    team=user.get('sales_owners')
    if op=='assign':
        access(user)
        return sales_access.assign(c,d,actor)
    if op=='credit':
        access(user,'finance')
        cid=UUID(ref)
        limit=Decimal(str(d['limit'])) if d.get('limit') not in (None,'') else None
        if limit is not None and (not limit.is_finite() or limit<0 or limit.as_tuple().exponent < -2):
            raise ValueError('信用额度须为非负金额')
        old=c.execute('SELECT credit_limit FROM customers WHERE customer_id=%s FOR UPDATE',(cid,)).fetchone()
        if not old:raise ValueError('客户不存在')
        c.execute('UPDATE customers SET credit_limit=%s,updated_at=now() WHERE customer_id=%s',(limit,cid))
        event(c,'customer',cid,'信用额度',actor,before=old['credit_limit'],after=limit,reason=field(d,'reason',500))
        return {}
    if op=='tracking':return tracking(c,d,team)
    if op=='import':return import_customers(c,d,customer_form,actor,team)
    if op=='funnel':
        return c.execute("""SELECT status,count(*) count FROM (
            SELECT DISTINCT ON(customer_id) status FROM auth.sales_followups
             WHERE %s::text[] IS NULL OR customer_id IN (SELECT customer_id FROM customers WHERE owner_name=ANY(%s::text[]))
             ORDER BY customer_id,created_at DESC
          ) f GROUP BY status ORDER BY status""",(team,team)).fetchall()
    if op=='settings':
        config=c.execute('SELECT * FROM auth.sales_config').fetchone()
        for key in ('tax','discount_limit'):
            if config[key] is not None: config[key]=float(config[key])
        if user['role']=='admin':
            config['setup']=c.execute("""SELECT
              EXISTS(SELECT FROM products) products,EXISTS(SELECT FROM product_boms WHERE status='已启用') bom,
              EXISTS(SELECT FROM technical_documents WHERE kind='工艺路线' AND status='已发布') routes,
              EXISTS(SELECT FROM auth.sales_prices WHERE price IS NOT NULL) prices,
              EXISTS(SELECT FROM inventory_balances WHERE quantity>0) stock,
              EXISTS(SELECT FROM auth.platform_settings WHERE dsh_web_url IS NOT NULL) dsh""").fetchone()
            config['members']=c.execute("""SELECT u.user_id,u.username,m.job,m.team FROM auth.users u
              LEFT JOIN auth.sales_members m USING(user_id) WHERE u.role='operator' AND u.is_active ORDER BY username""").fetchall()
        config['has_sales_member']=bool(c.execute("""SELECT 1 FROM auth.sales_members JOIN auth.users USING(user_id)
          WHERE job IN ('sales','manager') AND is_active AND role='operator' LIMIT 1""").fetchone())
        config['owners']=team if team is not None else [x['username'] for x in c.execute('SELECT username FROM auth.users WHERE is_active ORDER BY username')]
        return config
    if op=='prices':
        access(user)
        return c.execute("""SELECT p.*,c.customer_name FROM auth.sales_prices p
          LEFT JOIN customers c USING(customer_id) WHERE product_id=%s ORDER BY currency,customer_name""",(UUID(ref),)).fetchall()
    if op=='product':
        pid=UUID(d['product_id'])
        cid=UUID(d['customer_id']) if d.get('customer_id') else None
        row=c.execute("""SELECT r.*,coalesce(a.reserved,0) reserved,
          CASE WHEN r.stock IS NOT NULL THEN greatest(0,r.stock-coalesce(a.reserved,0)) END available
          FROM products p LEFT JOIN auth.sales_reserved a ON a.product_id=p.product_id AND a.unit=p.unit
          CROSS JOIN LATERAL auth.sales_ready(p.product_id,p.product_name,p.product_model,p.unit,%s) r WHERE p.product_id=%s""",(cid,pid)).fetchone()
        if not row: raise ValueError('产品不存在')
        row.update(price_info(c,pid,cid,d.get('currency','CNY')))
        if user['role']!='admin':row.pop('floor')
        return row
    if op=='customer':
        cid=UUID(ref)
        owners=team if team is not None else [r['username'] for r in c.execute('SELECT username FROM auth.users WHERE is_active ORDER BY username')]
        return dict(credit=credit(c,cid),history=history(c,'customer',cid),owners=owners,
          follows=c.execute('SELECT * FROM auth.sales_followups WHERE customer_id=%s ORDER BY created_at DESC LIMIT 100',(cid,)).fetchall(),
          entries=c.execute("""SELECT e.* FROM auth.sales_records e JOIN auth.sales_balances b USING(order_id)
             WHERE customer_id=%s ORDER BY created_at DESC LIMIT 100""",(cid,)).fetchall())
    if op=='contract':
        access(user,'finance')
        row=c.execute('SELECT attachment FROM auth.sales_contracts WHERE entry_id=%s',(UUID(ref),)).fetchone()
        if not row or not row['attachment']:raise ValueError('未上传附件')
        return Response(bytes(row['attachment']),media_type='application/octet-stream',headers={
            'Content-Disposition':'attachment; filename="contract.pdf"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    if op=='finance':
        b=c.execute('SELECT * FROM auth.sales_balances WHERE order_id=%s',(ref,)).fetchone()
        if not b: raise ValueError('订单不存在')
        b['seller']=c.execute("""SELECT q.seller_name FROM sales_order_headers h LEFT JOIN quotations q
            ON q.quotation_id=h.source_quotation_id WHERE h.order_id=%s""",(ref,)).fetchone()['seller_name']
        return dict(balance=b,credit=credit(c,b['customer_id']),
            entries=c.execute('SELECT * FROM auth.sales_records WHERE order_id=%s ORDER BY created_at DESC',(ref,)).fetchall())
    if op=='pdf':
        row=c.execute('SELECT pdf FROM auth.quote_shares WHERE id=%s',(UUID(ref),)).fetchone()
        if not row: raise ValueError('快照不存在')
        return Response(bytes(row['pdf']),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="quotation.pdf"','Cache-Control':'no-store'})
    if op in ('quote','send','approve','delivery','mark_sent'):
        q=c.execute('SELECT *,xmin::text AS version FROM quotations WHERE quotation_id=%s FOR UPDATE',(UUID(ref),)).fetchone()
        if not q:raise ValueError('报价不存在')
        if op!='quote' and d.get('version')!=q['version'] and op!='delivery':raise ValueError('报价有变化，请刷新后重试')
        check=review(c,q)
        if op=='quote':
            records=history(c,'quote',ref)
            if user['role']!='admin' and user.get('sales_job')!='manager':
                check.pop('snapshot')
                for record in records:
                    for key in ('prices','changes'):record['detail'].pop(key,None)
            return dict(**check,events=records)
        if op=='approve':
            access(user,'manager')
            if not check['pending'] or q['status'] not in ('已报价','已接受'):raise ValueError('当前报价无需审批')
            reason=field(d,'reason',500)
            c.execute("""INSERT INTO auth.sales_actions VALUES(%s,%s,true,%s) ON CONFLICT(quotation_id)
               DO UPDATE SET snapshot=excluded.snapshot,approved=true,reason=excluded.reason""",(ref,Jsonb(check['snapshot']),reason))
            event(c,'quote',ref,'特价审批通过',actor,reason=reason,prices=check['snapshot'])
            return {}
        if op=='mark_sent':
            if user['role'] not in ('admin','operator'):raise PermissionError('需要报价维护权限')
            if q['status']!='已报价' or q['valid_until']<today():
                raise ValueError('仅可登记有效期内已报价的版本')
            guard_quote(c,q)
            channel=field(d,'channel',100)
            event(c,'quote',ref,'已发送报价',actor,channel=channel)
            return {}
        if op=='delivery':
            sid=UUID(d['share'])
            if not c.execute('SELECT 1 FROM auth.quote_shares WHERE id=%s AND quotation_id=%s',(sid,ref)).fetchone():
                raise ValueError('发送记录不存在')
            if d.get('copied') is not True:
                logging.getLogger(__name__).warning('sales.quote.clipboard_failed')
            action='链接已复制' if d.get('copied') is True else '复制失败，请手动复制或重试'
            if not c.execute("SELECT 1 FROM auth.sales_events WHERE entity='quote' AND ref=%s AND action=%s AND detail->>'share'=%s",(ref,action,str(sid))).fetchone():
                event(c,'quote',ref,action,actor,share=sid)
            return {}
        if q['status']!='已报价' or q['valid_until']<today():raise ValueError('仅可发送有效期内已报价的版本')
        guard_quote(c,q)
        recipient=field(d,'recipient',200)
        token=secrets.token_urlsafe(32)
        view=snapshot(c,q)
        pdf=quote_pdf(view)
        digest=sha256(pdf).hexdigest()
        sid=c.execute("""INSERT INTO auth.quote_shares(quotation_id,token_hash,recipient,snapshot,pdf,pdf_hash)
          VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",(ref,sha256(token.encode()).hexdigest(),recipient,Jsonb(view),pdf,digest)).fetchone()['id']
        event(c,'quote',ref,'生成确认链接',actor,recipient=recipient,pdf_hash=digest,share=sid)
        return dict(token=token,share=sid)
    if op=='adopt':
        from sales_capacity import adopt
        return adopt(c,ref,d['proposal'],user)
    if op=='plan': return make_plan(c,ref,user['user_id'])
    if op=='commitment':
        reason=field(d,'reason',500)
        due=date.fromisoformat(d['date'])
        old=c.execute('SELECT due_date,status FROM orders WHERE order_id=%s FOR UPDATE',(ref,)).fetchone()
        if not old or old['status'] in ('已交付','已取消') or str(old['due_date'])!=d['original']:raise ValueError('订单已变更或关闭，请刷新')
        c.execute('UPDATE orders SET due_date=%s WHERE order_id=%s',(due,ref))
        event(c,'line',ref,'人工承诺',actor,before=old['due_date'],after=due,reason=reason)
        return {}
    if op=='remind':
        doc=c.execute('SELECT owner_name FROM sales_order_register WHERE order_id=%s',(ref,)).fetchone()
        if not doc or not doc['owner_name']:raise ValueError('请先为订单指定销售负责人')
        owners=c.execute('SELECT user_id FROM auth.users WHERE is_active AND (username=%s OR display_name=%s)',(doc['owner_name'],doc['owner_name'])).fetchall()
        if len(owners)!=1:raise ValueError('请先将销售负责人关联到唯一启用账号')
        c.execute("""INSERT INTO auth.notifications(notice_key,category,title,body,recipient_id,page_name,record_id)
          VALUES(%s,'business','订单履约提醒',%s,%s,'sales.orders',%s) ON CONFLICT DO NOTHING""",
          ('tracking:'+ref+str(today()),f'请核对订单 {ref} 的交期、履约进度与应收风险',owners[0]['user_id'],ref))
        return {}
    if op=='follow':
        if team is not None and d.get('owner') not in team:raise ValueError('请选择本团队负责人')
        c.execute("""INSERT INTO auth.sales_followups(customer_id,note,owner_name,next_date,status,actor)
          VALUES(%s,%s,%s,%s,%s,%s)""",(UUID(ref),field(d,'note',2000),field(d,'owner'),date.fromisoformat(d['date']) if d.get('date') else None,field(d,'status'),actor))
        return {}
    if op=='entry':
        access(user,'finance')
        return finance(c,d,actor)
    if op=='config':
        access(user)
        old=c.execute('SELECT * FROM auth.sales_config FOR UPDATE').fetchone()
        new=c.execute("""UPDATE auth.sales_config SET validity_days=%s,lead_days=%s,tax=%s,discount_limit=%s,
            require_bom=%s,auto_plan=%s,industries=%s,sources=%s,require_trace=%s RETURNING *""",
            (d['validity_days'],d.get('lead_days') or None,d.get('tax'),d.get('discount_limit'),d['require_bom'],d['auto_plan'],d['industries'],d['sources'],d.get('require_trace',old['require_trace']))).fetchone()
        event(c,'settings','sales','销售规则',actor,before=old,after=new)
        return {}
    if op=='price':
        access(user)
        pid=UUID(ref)
        cid=UUID(d['customer_id']) if d.get('customer_id') else None
        segment=d.get('segment') or None
        if segment and cid:raise ValueError('请选择一种协议价范围')
        old=price_info(c,pid,cid,d['currency'])
        new=c.execute("""INSERT INTO auth.sales_prices(product_id,customer_id,segment,currency,price,floor_price,tax)
          VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(product_id,customer_id,segment,currency)
          DO UPDATE SET price=excluded.price,floor_price=excluded.floor_price,tax=excluded.tax RETURNING *""",
          (pid,cid,segment,d['currency'],d.get('price'),d.get('floor'),d.get('tax'))).fetchone()
        event(c,'price',pid,'维护售价',actor,before=old,after=new)
        return {}
    raise ValueError('不支持的操作')

def register_sales_flow(mcp,get_connection,customer_form):
    reads={'contract','prices','funnel','settings','product','tracking','quote','customer','finance','pdf'}

    def run(op,data,user,client):
        with get_connection() as conn:
            if user is None:return receipt(conn,data,client)
            if op not in reads:audit_context(conn,user,'销售跟进',op)
            return dispatch(conn,op,data,user,customer_form)

    async def handle(request,public):
        try:
            data=dict(request.query_params) if request.method=='GET' else await request.json()
            if not isinstance(data,dict): raise TypeError()
            op=data.get('op','')
            if not public and (op in reads)!=(request.method=='GET'):
                return JSONResponse({'error':'请求方式错误'},405)
            user=None if public else request.state.user
            client=dict(ip=request.client.host if request.client else '',agent=request.headers.get('user-agent','')[:300])
            if op=='suggest' and not public:
                from sales_capacity import calculate
                result=await calculate(get_connection,data,user)
            else:
                result=await run_in_threadpool(run,op,data,user,client)
            if isinstance(result,Response):return result
            return JSONResponse(to_jsonable_python(result),headers={'Cache-Control':'no-store'})
        except PermissionError:
            return JSONResponse({'error':'当前岗位无此权限','code':'FORBIDDEN'},403)
        except psycopg.errors.UniqueViolation:
            return JSONResponse({'error':'编号重复，请检查已有记录','code':'DUPLICATE'},409)
        except psycopg.errors.CheckViolation as exc:
            return JSONResponse({'error':'请检查取值和业务状态' if exc.diag.constraint_name or public else exc.diag.message_primary,'code':'INVALID'},409)
        except psycopg.Error:
            logging.getLogger(__name__).error('sales.storage.failed')
            return JSONResponse({'error':'销售数据暂不可用，请检查迁移与连接','code':'STORAGE'},503)
        except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError,OverflowError) as exc:
            message=str(exc) if type(exc)==ValueError and str(exc)[:1] and '\u4e00'<=str(exc)[0]<='\u9fff' else '请检查输入内容'
            return JSONResponse({'error':message,'code':'SALES_RULE'},409)

    @mcp.custom_route('/api/sales-flow',methods=['GET','POST'])
    async def sales_flow(request):
        return await handle(request,False)

    @mcp.custom_route('/api/sales-flow/receipt',methods=['POST'])
    async def customer_receipt(request):
        return await handle(request,True)
