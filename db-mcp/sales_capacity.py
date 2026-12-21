"""Single pool, make-to-order capacity estimates. Never reserve stock or confirm a plan here."""
import asyncio
import os
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def solve(payload):
    token = os.getenv('CLSP_MCP_TOKEN')
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    async with streamablehttp_client('http://clsp-mcp:8000/mcp', headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            answer = await session.call_tool('solve_clsp', {'payload': payload})
            if answer.isError or not answer.structuredContent:
                raise ValueError('计算失败')
            return answer.structuredContent


def source(c, line):
    row = c.execute("""SELECT o.order_id,o.quantity,o.unit,o.order_date,o.due_date,o.xmin::text AS revision
        FROM orders o WHERE order_id=%s AND status NOT IN ('已取消','已交付')
        AND NOT EXISTS(SELECT FROM production_plans WHERE order_id=o.order_id AND status<>'已取消')""",
        (line,)).fetchone()
    if not row or row['quantity'] % 1 or row['quantity'] > 10**9:
        raise ValueError('需要未排产的整数数量订单行')
    return row


async def calculate(get_connection, data, user):
    from sales_access import guard_flow
    actor=user['username']
    from sales_flow import event, today
    from starlette.concurrency import run_in_threadpool
    def read():
        with get_connection() as c:
            guard_flow(c,user,'suggest',data)
            return source(c, data['id'])
    row = await run_in_threadpool(read)
    start = max(today(), row['order_date'])
    days = (row['due_date'] - start).days + 1
    if not 1 <= days <= 104:
        raise ValueError('承诺交期须落在排产起点后的 104 个日历日内')
    capacity, hours, setup = (Decimal(str(data[k])) for k in ('capacity','hours','setup'))
    if not (0 < hours <= 1000000 and 0 < capacity <= 1000000 and 0 <= setup <= 1000000):
        raise ValueError('请核对单位工时、准备时间和每日净产能')
    quantity = int(row['quantity'])
    daily = max(0, int((capacity - setup) / hours))
    # Only the unit and aggregate demand leave the service. No customer identifiers.
    payload = dict(products=[dict(product_id='line', unit=row['unit'], initial_inventory=0,
        production_cost=0, setup_cost=0, holding_cost=0, processing_hours=float(hours), setup_hours=float(setup))],
        periods=[dict(period=i, capacity_hours=float(capacity)) for i in range(1, days+1)],
        demands=[dict(product_id='line', period=days, quantity=quantity)], period_unit='day',
        solver=dict(time_limit_seconds=6))
    try:
        result = await asyncio.wait_for(solve(payload),timeout=12)
    except Exception:
        import logging
        logging.getLogger(__name__).warning('sales.capacity.unavailable')
        raise ValueError('产能求解超时或服务不可用，请核对 CLSP 连接后重试') from None
    finish = None
    if result.get('has_solution'):
        active = [p for p in result['plan'] if p['production'] > 0]
        if not active or sum(p['production'] for p in active) != quantity or any(
                not 1 <= p['period'] <= days or p['production'] > daily for p in active):
            raise ValueError('产能结果与需求不一致，请重新评估')
        finish = start + timedelta(days=max(p['period'] for p in active)-1)
    proposal = dict(id=str(uuid4()), status=result['status'], start=start, finish=finish,
        gap=max(0,quantity-days*daily), revision=row['revision'], hours=hours, setup=setup, capacity=capacity)
    def record():
        with get_connection() as c:
            if source(c, data['id']) != row:
                raise ValueError('订单已变更，请重新评估')
            event(c, 'line', data['id'], '计划建议', actor, **proposal)
    await run_in_threadpool(record)
    return proposal


def adopt(c, line, identifier, user):
    from sales_flow import event, make_plan, today, access
    from datetime import date
    access(user,'planner')
    c.execute("SELECT order_id FROM orders WHERE order_id=%s FOR UPDATE", (line,))
    row = source(c, line)
    last = c.execute("""SELECT detail FROM auth.sales_events WHERE entity='line' AND ref=%s
        AND action='计划建议' ORDER BY id DESC LIMIT 1""",(line,)).fetchone()
    p = last['detail'] if last else {}
    if (not p.get('finish') or p['id'] != identifier or p['revision'] != row['revision']
            or date.fromisoformat(p['start']) < today()):
        raise ValueError('建议已过期或不可执行，请重新评估')
    plan = make_plan(c, line, user['user_id'], finish=date.fromisoformat(p['finish']))
    event(c, 'line', line, '采纳建议', user['username'], proposal=identifier, id=plan['plan_number'])
    return plan
