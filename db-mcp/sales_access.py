"""Opt-in sales assignments narrow existing operator sessions. Admin and viewer retain platform policy."""
from uuid import UUID


def allowed(user, path, method):
    job=user.get('sales_job')
    if not job or path.startswith(('/api/auth/','/api/notifications')) or path in (
        '/api/preferences','/api/sales-flow','/api/number-reservations'):
        return True
    if path=='/api/quotes' or path.startswith('/api/quotes/'):
        return job in ('sales','manager')
    if path in ('/api/sales-orders/vouchers','/api/sales-orders/vouchers/file'):
        return job in ('sales','manager','finance')
    read=method in ('GET','HEAD')
    if job in ('sales','manager'):
        if path in ('/api/customers','/api/quotations','/api/sales-orders','/api/orders/milestones','/api/orders/followups'):
            return True
        return read and path in ('/api/customers/export','/api/orders/workspace','/api/orders','/api/products',
                                  '/api/base-data','/api/products/options','/api/orders/pending-summary')
    if job=='planner' and path.startswith('/api/production-plans'):
        return True
    return read


def check(c,user,kind,ref):
    owners=(user or {}).get('sales_owners')
    if owners is None:return
    queries={
        'customer':'SELECT customer_id FROM customers WHERE customer_id=%s',
        'quote':'SELECT customer_id FROM quotations WHERE quotation_id=%s',
        'pdf':'SELECT customer_id FROM quotations JOIN auth.quote_shares USING(quotation_id) WHERE id=%s',
        'line':'SELECT customer_id FROM orders WHERE order_id=%s',
        'order':'SELECT customer_id FROM sales_order_register WHERE order_id=resolve_sales_order(%s)'
    }
    if not c.execute('SELECT 1 FROM customers WHERE customer_id=('+queries[kind]+') AND owner_name=ANY(%s)',
                     (ref,owners)).fetchone():
        raise ValueError('记录不存在或不属于当前销售团队')


def guard_flow(c,user,op,d):
    job=user.get('sales_job')
    if job=='planner' and op not in ('settings','tracking','product','plan','suggest','adopt'):
        raise PermissionError()
    if job=='finance' and op not in ('settings','tracking','product','customer','finance','entry','credit','contract','quote','pdf','remind','funnel'):
        raise PermissionError()
    if job not in ('sales','manager'):return
    if op in ('plan','adopt','entry','contract','price','prices','credit','config','assign'):
        raise PermissionError()
    if op=='product' and d.get('customer_id'):
        check(c,user,'customer',UUID(d['customer_id']))
    for kind,ops in [('quote',('quote','approve','delivery','send','mark_sent')),('pdf',('pdf',)),
                     ('order',('finance','remind')),('customer',('follow','customer')),('line',('commitment','suggest'))]:
        if op in ops:
            check(c,user,kind,UUID(d['id']) if kind in ('customer','quote','pdf') else d['id'])


def assign(c,d,actor):
    from sales_flow import event,field
    uid=UUID(d['id'])
    if not c.execute("SELECT 1 FROM auth.users WHERE user_id=%s AND role='operator' AND is_active FOR UPDATE",(uid,)).fetchone():
        raise ValueError('请选择启用中的业务操作员')
    old=c.execute('SELECT job,team FROM auth.sales_members WHERE user_id=%s',(uid,)).fetchone()
    job=field(d,'job')
    team=field(d,'team',80)
    c.execute("""INSERT INTO auth.sales_members VALUES(%s,%s,%s)
        ON CONFLICT(user_id) DO UPDATE SET job=excluded.job,team=excluded.team""",(uid,job,team))
    event(c,'access',uid,'分配销售岗位',actor,before=old,after=dict(job=job,team=team))
    return {}
