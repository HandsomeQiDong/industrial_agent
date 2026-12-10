import os
from datetime import date
from pathlib import Path
from dotenv import load_dotenv

# 加载当前文件所在目录下的环境变量配置文件
load_dotenv(Path(__file__).resolve().parent / ".env")
import psycopg
from psycopg.rows import dict_row
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

# ============================
# 1. 初始化 MCP Server
# ============================

mcp = FastMCP(
    "PostgreSQL MCP Server",
    host="0.0.0.0",
    port=8000,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "python-dev:8000",
            "localhost:8000",
            "127.0.0.1:8000",
        ],
        allowed_origins=[],
    ),
)


# ============================
# 2. 数据库连接配置
# ============================

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "postgres"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "delivery_db"),
    "user": os.getenv("DB_USER", "mcp_writer"),
    "password": os.environ["DB_PASSWORD"],
    "connect_timeout": 5,
    "row_factory": dict_row,
}


# ============================
# 3. 数据库基础操作
# ============================


def get_connection():
    """建立数据库连接。"""
    return psycopg.connect(**DB_CONFIG)


def execute_sql(sql: str, params: tuple = ()) -> list[dict]:
    """执行内部 SQL 语句并返回结果。"""

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)

            if cursor.description is not None:
                return cursor.fetchall()

            return []


@mcp.custom_route("/api/orders/pending-summary", methods=["GET"])
async def pending_order_summary(request: Request) -> JSONResponse:
    """按当前状态汇总仍需交付的订单，每行订单计为一笔。"""
    sql = """
        SELECT status AS name, COUNT(*) AS value,
               COUNT(*) FILTER (WHERE due_date < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS overdue
        FROM public.orders
        WHERE actual_delivery_date IS NULL
          AND status NOT IN ('已交付', '已取消')
        GROUP BY status
        ORDER BY value DESC, status
    """
    headers = {"Cache-Control": "no-store"}
    try:
        rows = await run_in_threadpool(execute_sql, sql)
    except psycopg.Error:
        return JSONResponse({"error": "订单统计暂不可用"}, status_code=503, headers=headers)
    return JSONResponse(
        {
            "total": sum(row["value"] for row in rows),
            "in_production": sum(row["value"] for row in rows if row["name"] == "生产中"),
            "overdue": sum(row["overdue"] for row in rows),
            "distribution": [{"name": row["name"], "value": row["value"]} for row in rows],
        },
        headers=headers,
    )


# ============================
# 4. CREATE：新增订单
# ============================


@mcp.tool()
def create_order(
    order_id: str,
    customer: str,
    product: str,
    quantity: int,
    due_date: date,
    status: str = "待生产",
) -> dict:
    """新增一条订单记录。

    Args:
        order_id: 唯一订单编号。
        customer: 客户名称。
        product: 产品名称。
        quantity: 订单数量，必须大于0。
        due_date: 计划交付日期，格式为YYYY-MM-DD。
        status: 订单状态，默认为待生产。
    """

    if quantity <= 0:
        raise ValueError("订单数量必须大于0")

    sql = """
        INSERT INTO public.orders (
            order_id,
            customer,
            product,
            quantity,
            due_date,
            status
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING *;
    """

    rows = execute_sql(
        sql,
        (
            order_id,
            customer,
            product,
            quantity,
            due_date,
            status,
        ),
    )

    return {
        "success": True,
        "message": "订单创建成功",
        "data": rows[0],
    }


# ============================
# 5. READ：查询订单
# ============================


@mcp.tool()
def query_orders(
    order_id: str | None = None,
    customer: str | None = None,
    product: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> dict:
    """根据指定条件查询订单，不指定条件时查询订单列表。

    Args:
        order_id: 订单编号。
        customer: 客户名称。
        product: 产品名称。
        status: 订单状态。
        limit: 最大返回记录数，范围为1至500。
    """

    if not 1 <= limit <= 500:
        raise ValueError("limit 必须在1至500之间")

    sql = "SELECT * FROM public.orders WHERE 1=1"

    params = []

    if order_id is not None:
        sql += " AND order_id = %s"
        params.append(order_id)

    if customer is not None:
        sql += " AND customer = %s"
        params.append(customer)

    if product is not None:
        sql += " AND product = %s"
        params.append(product)

    if status is not None:
        sql += " AND status = %s"
        params.append(status)

    sql += " ORDER BY due_date, order_id LIMIT %s"
    params.append(limit)

    rows = execute_sql(sql, tuple(params))

    return {
        "success": True,
        "count": len(rows),
        "data": rows,
    }


# ============================
# 6. UPDATE：修改订单
# ============================


@mcp.tool()
def update_order(
    order_id: str,
    customer: str | None = None,
    product: str | None = None,
    quantity: int | None = None,
    due_date: date | None = None,
    status: str | None = None,
) -> dict:
    """根据订单编号修改订单，仅修改传入的字段。

    Args:
        order_id: 待修改的订单编号。
        customer: 新客户名称。
        product: 新产品名称。
        quantity: 新订单数量。
        due_date: 新计划交付日期。
        status: 新订单状态。
    """

    if quantity is not None and quantity <= 0:
        raise ValueError("订单数量必须大于0")

    if all(value is None for value in [customer, product, quantity, due_date, status]):
        raise ValueError("至少需要指定一个待修改字段")

    sql = """
        UPDATE public.orders
        SET
            customer = COALESCE(%s, customer),
            product = COALESCE(%s, product),
            quantity = COALESCE(%s, quantity),
            due_date = COALESCE(%s, due_date),
            status = COALESCE(%s, status)
        WHERE order_id = %s
        RETURNING *;
    """

    rows = execute_sql(
        sql,
        (
            customer,
            product,
            quantity,
            due_date,
            status,
            order_id,
        ),
    )

    if not rows:
        return {
            "success": False,
            "message": "指定订单不存在",
        }

    return {
        "success": True,
        "message": "订单修改成功",
        "data": rows[0],
    }


# ============================
# 7. DELETE：删除订单
# ============================


@mcp.tool()
def delete_order(
    order_id: str,
    confirm: bool = False,
) -> dict:
    """根据订单编号永久删除单条订单。

    必须在用户明确确认删除后，才可以将confirm设置为True。

    Args:
        order_id: 待删除的订单编号。
        confirm: 是否已确认删除。
    """

    if not confirm:
        return {
            "success": False,
            "message": "删除操作需要确认",
        }

    sql = """
        DELETE FROM public.orders
        WHERE order_id = %s
        RETURNING *;
    """

    rows = execute_sql(sql, (order_id,))

    if not rows:
        return {
            "success": False,
            "message": "指定订单不存在",
        }

    return {
        "success": True,
        "message": "订单删除成功",
        "data": rows[0],
    }


# ============================
# 8. 启动 MCP Server
# ============================

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
