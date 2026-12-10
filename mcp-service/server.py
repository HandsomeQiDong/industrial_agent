import os
import base64
import secrets
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from pydantic_core import to_jsonable_python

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


def read_register(query, *, source, key, sort, filters, values, choices, page, selected):
    # SQL 片段由下方两个路由固定提供；所有用户输入均作为参数绑定。
    where = " WHERE " + " AND ".join(filters) if filters else ""
    with get_connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        total = conn.execute("SELECT count(*) AS n FROM " + source + where, values).fetchone()["n"]
        size = 50
        page = min(page, max(1, (total + size - 1) // size))
        select = f"SELECT {query} FROM {source}"
        rows = conn.execute(select + where + f" ORDER BY {sort} LIMIT %s OFFSET %s",
                            [*values, size, (page - 1) * size]).fetchall()
        detail = None
        if selected:
            detail = conn.execute(select + f" WHERE {key} = %s", (selected,)).fetchone()
        options = {}
        for name, field in choices.items():
            records = conn.execute(f"SELECT DISTINCT {field} AS value FROM {source} "
                                   f"WHERE {field} IS NOT NULL ORDER BY 1").fetchall()
            options[name] = [row["value"] for row in records]
    return dict(items=rows, total=total, page=page, page_size=size, selected=detail, **options)


async def register_response(request, *, query, source, key, sort, search, equals, choices, base_filters=()):
    params = request.query_params
    try:
        page = int(params.get("page", "1"))
        if page < 1:
            raise ValueError
    except ValueError:
        return JSONResponse({"error": "页码必须是正整数"}, status_code=400)
    filters, values = list(base_filters), []
    if keyword := params.get("keyword", "").strip():
        filters.append(f"strpos(lower(concat_ws(' ', {search})), lower(%s)) > 0")
        values.append(keyword)
    for param, field in equals.items():
        if value := params.get(param):
            filters.append(f"{field} = %s")
            values.append(value)
    try:
        result = await run_in_threadpool(read_register, query, source=source, key=key, sort=sort,
                                         filters=filters, values=values, choices=choices,
                                         page=page, selected=params.get("selected"))
    except psycopg.Error:
        return JSONResponse({"error": "数据库记录暂时无法读取"}, status_code=503)
    return JSONResponse(to_jsonable_python(result), headers={"Cache-Control": "no-store"})


@mcp.custom_route("/api/orders", methods=["GET"])
async def sales_orders(request: Request) -> JSONResponse:
    featured = request.query_params.get("featured") == "1"
    return await register_response(
        request, query="o.*, o.xmin::text AS version", source="public.orders o", key="o.order_id",
        sort="o.due_date, o.order_id" if featured else "o.order_date DESC, o.order_id",
        search="o.order_id, o.customer, o.product, o.product_model",
        equals={"category": "o.status"}, choices={"categories": "o.status"},
        base_filters=("o.is_key_order",) if featured else (),
    )


@mcp.custom_route("/api/production-event-files", methods=["GET"])
async def production_event_files(request: Request) -> JSONResponse:
    return await register_response(
        request, query="f.*, e.event_type, e.order_id, e.occurred_at, e.source",
        source="public.production_event_files f JOIN public.production_events e ON e.event_id = f.event_id",
        key="f.file_id::text", sort="e.occurred_at DESC, f.created_at DESC, f.file_id",
        search="f.file_name, f.file_category, f.file_path, f.remark, e.event_type, e.order_id, e.source, e.event_id",
        equals={"category": "e.event_type", "order": "e.order_id", "event": "e.event_id::text"},
        choices={"categories": "e.event_type", "orders": "e.order_id"},
    )


@mcp.custom_route("/api/orders/pending-summary", methods=["GET"])
async def pending_order_summary(request: Request) -> JSONResponse:
    """按当前状态汇总仍需交付的订单，每行订单计为一笔。"""
    sql = """
        SELECT status AS name,
               COUNT(*) FILTER (WHERE actual_delivery_date IS NULL AND status <> '已交付') AS value,
               COUNT(*) FILTER (WHERE actual_delivery_date IS NULL AND status <> '已交付'
                                AND due_date < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS overdue,
               trim_scale((CASE WHEN COUNT(*) = 0 THEN 0 ELSE SUM(amount) END) * 0.0001)::text AS sales_amount_wan,
               COUNT(*) FILTER (WHERE amount IS NULL) AS unpriced
        FROM public.orders
        WHERE status <> '已取消'
        GROUP BY GROUPING SETS ((), (status))
        ORDER BY GROUPING(status) DESC, value DESC, status
    """
    headers = {"Cache-Control": "no-store"}
    try:
        rows = await run_in_threadpool(execute_sql, sql)
    except psycopg.Error:
        return JSONResponse({"error": "订单统计暂不可用"}, status_code=503, headers=headers)
    # 第一行是全部非取消订单的小计，其后各行按状态分组。
    totals = rows[0]
    pending = [row for row in rows[1:] if row["value"]]
    return JSONResponse(
        {
            "total": totals["value"],
            "in_production": sum(row["value"] for row in pending if row["name"] == "生产中"),
            "overdue": totals["overdue"],
            "distribution": [{"name": row["name"], "value": row["value"]} for row in pending],
            "sales_amount_wan": totals["sales_amount_wan"],
            "unpriced_orders": totals["unpriced"],
        },
        headers=headers,
    )


# ============================
# 4. CREATE：新增订单
# ============================


UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]


class OrderKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(min_length=1, max_length=50)


class OrderForm(OrderKey):
    customer: str = Field(min_length=1, max_length=100)
    product: str = Field(min_length=1, max_length=100)
    product_model: str | None = Field(default=None, max_length=100)
    quantity: int = Field(gt=0, le=2147483647)
    unit: str = Field(default="台", min_length=1, max_length=20)
    unit_price: UnitPrice | None = None
    order_date: date
    due_date: date
    actual_delivery_date: date | None = None
    status: str = Field(default="待生产", min_length=1, max_length=50)
    priority: int = Field(default=3, ge=1, le=5)
    remark: str | None = None


class ExistingOrder(OrderKey):
    version: str = Field(pattern=r"^[0-9]+$")


class EditedOrder(OrderForm, ExistingOrder):
    pass


class StarredOrder(ExistingOrder):
    is_key_order: StrictBool


@mcp.custom_route("/api/orders", methods=["POST", "PUT", "PATCH", "DELETE"])
async def write_sales_order(request: Request) -> JSONResponse:
    password = os.getenv("ORDER_WRITE_PASSWORD")
    if not password:
        return JSONResponse({"error": "请在 python-dev 配置 ORDER_WRITE_PASSWORD 后启用订单维护"}, status_code=503)
    expected = base64.b64encode(("orders:" + password).encode()).decode()
    auth = request.headers.get("authorization", "").split()
    if len(auth) != 2 or auth[0].lower() != "basic" or not secrets.compare_digest(auth[1].encode(), expected.encode()):
        return JSONResponse({"error": "订单维护需要认证"}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="Order management", charset="UTF-8"'})
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return JSONResponse({"error": "需要 JSON 格式的订单数据"}, status_code=415)
    method = request.method
    models = {"POST": OrderForm, "PUT": EditedOrder, "PATCH": StarredOrder, "DELETE": ExistingOrder}
    try:
        fields = models[method].model_validate_json(await request.body()).model_dump()
    except ValidationError as exc:
        field = ".".join(map(str, exc.errors()[0]["loc"]))
        return JSONResponse({"error": "订单字段无效：" + (field or "请求内容")}, status_code=422)

    if method == "POST":
        columns = ", ".join(fields)
        placeholders = ", ".join(["%s"] * len(fields))
        sql = f"INSERT INTO public.orders ({columns}) VALUES ({placeholders})"
        params = list(fields.values())
    else:
        order_id = fields.pop("order_id")
        version = fields.pop("version")
        sql = "DELETE FROM public.orders"
        if method != "DELETE":
            assignments = ", ".join(f"{field} = %s" for field in fields)
            sql = f"UPDATE public.orders SET {assignments}, updated_at = NOW()"
        sql += " WHERE order_id = %s AND xmin::text = %s"
        params = [*fields.values(), order_id, version]
    try:
        rows = await run_in_threadpool(execute_sql, sql + " RETURNING order_id", tuple(params))
    except psycopg.errors.UniqueViolation:
        return JSONResponse({"error": "订单号已存在"}, status_code=409)
    except psycopg.errors.ForeignKeyViolation:
        return JSONResponse({"error": "该订单已有关联记录，无法删除"}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "写入失败，请检查数据库权限和迁移状态"}, status_code=503)
    if not rows:
        return JSONResponse({"error": "订单已被修改或删除，请刷新后重试"}, status_code=409)
    return JSONResponse(rows[0], status_code=201 if method == "POST" else 200)


@mcp.tool()
def create_order(
    order_id: str,
    customer: str,
    product: str,
    quantity: int,
    due_date: date,
    status: str = "待生产",
    unit_price: UnitPrice | None = None,
) -> dict:
    """新增一条订单记录。

    Args:
        order_id: 唯一订单编号。
        customer: 客户名称。
        product: 产品名称。
        quantity: 订单数量，必须大于0。
        due_date: 计划交付日期，格式为YYYY-MM-DD。
        status: 订单状态，默认为待生产。
        unit_price: 单价（元），最多四位小数，留空表示未报价。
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
            status,
            unit_price
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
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
            unit_price,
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
    unit_price: UnitPrice | None = None,
) -> dict:
    """根据订单编号修改订单，仅修改传入的字段。

    Args:
        order_id: 待修改的订单编号。
        customer: 新客户名称。
        product: 新产品名称。
        quantity: 新订单数量。
        due_date: 新计划交付日期。
        status: 新订单状态。
        unit_price: 新单价（元），最多四位小数。
    """

    if quantity is not None and quantity <= 0:
        raise ValueError("订单数量必须大于0")

    if all(value is None for value in [customer, product, quantity, due_date, status, unit_price]):
        raise ValueError("至少需要指定一个待修改字段")

    sql = """
        UPDATE public.orders
        SET
            customer = COALESCE(%s, customer),
            product = COALESCE(%s, product),
            quantity = COALESCE(%s, quantity),
            due_date = COALESCE(%s, due_date),
            status = COALESCE(%s, status),
            unit_price = COALESCE(%s, unit_price)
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
            unit_price,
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
