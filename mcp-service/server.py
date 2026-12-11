"""PostgreSQL 通用行服务：在同一进程提供 MCP 工具、通用 HTTP CRUD 和工作台业务接口。"""
import json
import os
import secrets
import hashlib
import hmac
import getpass
import argparse
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4
from decimal import ROUND_HALF_UP
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, field_validator
from pydantic_core import to_jsonable_python

# 加载当前文件所在目录下的环境变量配置文件
load_dotenv(Path(__file__).resolve().parent / ".env")
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb, set_json_loads
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import uvicorn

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


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return "$".join(("scrypt", salt, digest))


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


DUMMY_PASSWORD_HASH = password_hash("unknown-user", "0" * 32)


def session_user(token):
    if not token:
        return None
    with get_connection() as conn:
        return conn.execute("""SELECT u.user_id::text, u.username, s.csrf_token FROM auth.sessions s
            JOIN auth.users u ON u.user_id = s.user_id
            WHERE s.token_hash = %s AND s.expires_at > NOW() AND u.is_active""", (token_hash(token),)).fetchone()


class SessionAuth(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path.startswith("/api/database/") or path == "/api/auth/login":
            return await call_next(request)
        try:
            user = await run_in_threadpool(session_user, request.cookies.get("delivery_session"))
        except psycopg.Error:
            return JSONResponse({"error": "认证服务暂时不可用，请联系管理员检查数据库迁移"}, status_code=503)
        if not user:
            return JSONResponse({"error": "请先登录"}, status_code=401)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not secrets.compare_digest(
                request.headers.get("x-csrf-token", "").encode(), user["csrf_token"].encode()):
            return JSONResponse({"error": "登录校验已失效，请刷新页面"}, status_code=403)
        request.state.user = user
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)


def authenticate(username, password):
    with get_connection() as conn:
        user = conn.execute("SELECT *, locked_until > NOW() AS locked FROM auth.users WHERE username = %s FOR UPDATE",
                            (username,)).fetchone()
        stored = user["password_hash"] if user else DUMMY_PASSWORD_HASH
        salt = stored.split("$")[1]
        valid = hmac.compare_digest(password_hash(password, salt), stored)
        if not user or not user["is_active"] or user["locked"]:
            return None
        if not valid:
            conn.execute("""UPDATE auth.users SET failed_attempts = failed_attempts + 1,
                locked_until = CASE WHEN failed_attempts >= 4 THEN NOW() + INTERVAL '15 minutes' END
                WHERE user_id = %s""", (user["user_id"],))
            return None
        conn.execute("UPDATE auth.users SET failed_attempts = 0, locked_until = NULL WHERE user_id = %s", (user["user_id"],))
        conn.execute("DELETE FROM auth.sessions WHERE expires_at <= NOW()")
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        conn.execute("""INSERT INTO auth.sessions(token_hash, user_id, csrf_token, expires_at)
            VALUES (%s, %s, %s, NOW() + INTERVAL '8 hours')""", (token_hash(token), user["user_id"], csrf))
        return {"username": user["username"], "csrf_token": csrf, "token": token}


@mcp.custom_route("/api/auth/login", methods=["POST"])
async def login(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return JSONResponse({"error": "登录请求需使用 JSON"}, status_code=415)
    try:
        body = LoginBody.model_validate_json(await request.body())
    except ValidationError:
        return JSONResponse({"error": "请输入账号和密码"}, status_code=422)
    try:
        result = await run_in_threadpool(authenticate, body.username, body.password)
    except psycopg.Error:
        return JSONResponse({"error": "认证数据库暂时不可用，请联系管理员"}, status_code=503)
    if not result:
        return JSONResponse({"error": "账号或密码错误，账号停用或暂时锁定时也无法登录"}, status_code=401)
    token = result.pop("token")
    response = JSONResponse(result, headers={"Cache-Control": "no-store"})
    response.set_cookie("delivery_session", token, httponly=True, samesite="lax", max_age=28800,
                        secure=os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true")
    return response


@mcp.custom_route("/api/auth/me", methods=["GET"])
async def current_user(request):
    return JSONResponse(request.state.user, headers={"Cache-Control": "no-store"})


@mcp.custom_route("/api/auth/logout", methods=["POST"])
async def logout(request):
    try:
        await run_in_threadpool(execute_sql, "DELETE FROM auth.sessions WHERE token_hash = %s",
                               (token_hash(request.cookies["delivery_session"]),))
    except psycopg.Error:
        return JSONResponse({"error": "退出失败，请重试"}, status_code=503)
    response = JSONResponse({"success": True})
    response.delete_cookie("delivery_session")
    return response


def manage_user(action, username):
    if not 1 <= len(username) <= 100:
        raise ValueError("账号长度必须在 1 到 100 之间")
    hashed = None
    if action in ("create", "reset-password"):
        password = getpass.getpass("密码（至少 10 位）: ")
        if len(password) < 10 or len(password) > 1024 or password != getpass.getpass("再次输入密码: "):
            raise ValueError("密码长度不符合要求或两次输入不一致")
        hashed = password_hash(password)
    with get_connection() as conn:
        if action == "create":
            conn.execute("INSERT INTO auth.users(username,password_hash) VALUES (%s,%s)", (username, hashed))
        else:
            user = conn.execute("SELECT user_id FROM auth.users WHERE username=%s FOR UPDATE", (username,)).fetchone()
            if not user:
                raise ValueError("账号不存在")
            if action == "reset-password":
                conn.execute("UPDATE auth.users SET password_hash=%s, failed_attempts=0, locked_until=NULL WHERE user_id=%s",
                             (hashed, user["user_id"]))
            else:
                conn.execute("UPDATE auth.users SET is_active=%s WHERE user_id=%s", (action == "enable", user["user_id"]))
            conn.execute("DELETE FROM auth.sessions WHERE user_id=%s", (user["user_id"],))
    print("账号操作已完成")


def table_columns(conn, schema, table):
    columns = conn.execute("""
        SELECT a.attname AS name, format_type(a.atttypid, a.atttypmod) AS type,
               a.attnotnull AS not_null, a.attgenerated <> '' AS generated,
               a.attidentity AS identity_kind
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname::text = %s AND c.relname::text = %s AND c.relkind IN ('r', 'p')
          AND n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'auth')
          AND a.attnum > 0 AND NOT a.attisdropped
          AND has_schema_privilege(n.oid, 'USAGE')
          AND has_table_privilege(c.oid, 'SELECT')
        ORDER BY a.attnum
    """, (schema, table)).fetchall()
    if not columns:
        raise ValueError("业务表不存在或当前角色无权读取")
    return {column["name"]: column for column in columns}


class TableRows:
    def __init__(self, conn, schema, table):
        self.conn = conn
        self.columns = table_columns(conn, schema, table)
        self.table = sql.Identifier(schema, table)
        self.input_row = sql.SQL("jsonb_populate_record(NULL::{}, %s)").format(self.table)
        set_json_loads(partial(json.loads, parse_float=Decimal), conn)

    def check_fields(self, values, *, writing=False):
        for name in values:
            column = self.columns.get(name)
            if not column:
                raise ValueError(f"未知字段：{name}")
            if writing and (column["generated"] or column["identity_kind"] == "a"):
                raise ValueError(f"字段由数据库生成：{name}")

    def filtered_source(self, filters):
        source = sql.SQL(" FROM {} AS t").format(self.table)
        if not filters:
            return source, []
        self.check_fields(filters)
        conditions = []
        for name in filters:
            field = sql.Identifier(name)
            # json 支持转换为 jsonb 后按内容比较。
            expr = "t.{0} IS NOT DISTINCT FROM k.{0}"
            if self.columns[name]["type"] == "json":
                expr = "t.{0}::jsonb IS NOT DISTINCT FROM k.{0}::jsonb"
            conditions.append(sql.SQL(expr).format(field))
        return source + sql.SQL(" CROSS JOIN {} AS k WHERE {}").format(
            self.input_row, sql.SQL(" AND ").join(conditions)), [Jsonb(filters)]

    def locate_one(self, filters):
        if not filters:
            raise ValueError("修改或删除需要提供能定位一行的条件")
        source, params = self.filtered_source(filters)
        matches = self.conn.execute(
            sql.SQL("SELECT t.tableoid, t.ctid") + source + sql.SQL(" LIMIT 2 FOR UPDATE OF t"),
            params,
        ).fetchall()
        if len(matches) != 1:
            raise ValueError("未找到该记录" if not matches else "条件匹配多行，请提供更具体的条件")
        return matches[0]["tableoid"], matches[0]["ctid"]

    def write(self, statement, params):
        row = self.conn.execute(statement + sql.SQL(" RETURNING to_jsonb(t.*) AS record"), params).fetchone()
        if row is None:
            raise ValueError("数据库未写入该记录")
        return to_jsonable_python(row["record"])


@mcp.tool()
def list_tables(schema: str = "public") -> dict:
    """列出指定业务 schema 下当前角色可读的普通表和分区表。"""
    with get_connection() as conn:
        tables = conn.execute("""
            SELECT c.relname AS name FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname::text = %s AND c.relkind IN ('r', 'p')
              AND n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'auth')
              AND has_schema_privilege(n.oid, 'USAGE') AND has_table_privilege(c.oid, 'SELECT')
            ORDER BY c.relname
        """, (schema,)).fetchall()
        return {"tables": [t["name"] for t in tables]}


@mcp.tool()
def describe_table(table: str, schema: str = "public") -> dict:
    """查看业务表的字段、类型及生成列，schema 和 table 分别传入。"""
    with get_connection() as conn:
        return {"columns": list(table_columns(conn, schema, table).values())}


@mcp.tool()
def query_table(table: str, filters: dict[str, Any] | None = None, limit: int = 100,
                offset: int = 0, schema: str = "public") -> dict:
    """分页查询业务表，filters 为字段到精确值的映射，多个条件同时满足。"""
    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("limit 范围为 1 至 500，offset 必须非负")
    with get_connection() as conn:
        rows = TableRows(conn, schema, table)
        source, params = rows.filtered_source(filters)
        records = conn.execute(sql.SQL("SELECT to_jsonb(t.*) AS record") + source
                               + sql.SQL(" ORDER BY t.tableoid, t.ctid LIMIT %s OFFSET %s"),
                               [*params, limit, offset]).fetchall()
        return {"data": to_jsonable_python([row["record"] for row in records]), "count": len(records)}


@mcp.tool()
def insert_table_row(table: str, values: dict[str, Any], schema: str = "public") -> dict:
    """插入一行，省略的字段使用数据库默认值。日期用 ISO 字符串，高精度金额可用十进制字符串。"""
    with get_connection() as conn:
        rows = TableRows(conn, schema, table)
        rows.check_fields(values, writing=True)
        insert = sql.SQL("INSERT INTO {} AS t").format(rows.table)
        if not values:
            return rows.write(insert + sql.SQL(" DEFAULT VALUES"), [])
        fields = sql.SQL(", ").join(map(sql.Identifier, values))
        return rows.write(insert + sql.SQL(" ({0}) SELECT {0} FROM {1}").format(fields, rows.input_row),
                          [Jsonb(values)])


@mcp.tool()
def update_table_row(table: str, filters: dict[str, Any], values: dict[str, Any], schema: str = "public") -> dict:
    """更新匹配的一行，仅写入 values 指定的字段；条件匹配多行时取消操作。"""
    if not values:
        raise ValueError("请提供要更新的字段")
    with get_connection() as conn:
        rows = TableRows(conn, schema, table)
        rows.check_fields(values, writing=True)
        location = rows.locate_one(filters)
        assignments = sql.SQL(", ").join(sql.SQL("{0} = v.{0}").format(sql.Identifier(k)) for k in values)
        query = sql.SQL("UPDATE {} AS t SET {} FROM {} AS v WHERE t.tableoid = %s AND t.ctid = %s").format(
            rows.table, assignments, rows.input_row)
        return rows.write(query, [Jsonb(values), *location])


@mcp.tool()
def delete_table_row(table: str, filters: dict[str, Any], confirm: bool = False, schema: str = "public") -> dict:
    """按条件删除一行；用户确认后传 confirm=true，条件须唯一定位目标。"""
    if not confirm:
        raise ValueError("删除操作需要确认")
    with get_connection() as conn:
        rows = TableRows(conn, schema, table)
        location = rows.locate_one(filters)
        query = sql.SQL("DELETE FROM {} AS t WHERE t.tableoid = %s AND t.ctid = %s").format(rows.table)
        return rows.write(query, location)


class InsertRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, Any]


class UpdateRow(InsertRow):
    filters: dict[str, Any] = Field(min_length=1)


class DeleteRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: dict[str, Any] = Field(min_length=1)
    confirm: StrictBool


@mcp.custom_route("/api/database/{schema}/{table}", methods=["GET", "POST", "PATCH", "DELETE"])
async def database_rows(request: Request) -> JSONResponse:
    """容器内的通用 HTTP 入口，与 MCP 工具共用行操作及事务。"""
    token = os.getenv("DATABASE_API_TOKEN")
    if not token:
        return JSONResponse({"error": "请先配置 DATABASE_API_TOKEN"}, status_code=503)
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(credential.encode(), token.encode()):
        return JSONResponse({"error": "通用数据库接口需要认证"}, status_code=401,
                            headers={"WWW-Authenticate": "Bearer"})
    target = request.path_params
    try:
        if request.method in ("GET", "HEAD"):
            params = request.query_params
            filters = json.loads(params.get("filters", "{}"))
            if not isinstance(filters, dict):
                raise ValueError("filters 必须为 JSON 对象")
            result = await run_in_threadpool(query_table, **target, filters=filters,
                                             limit=int(params.get("limit", 100)), offset=int(params.get("offset", 0)))
        else:
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return JSONResponse({"error": "请求体必须为 application/json"}, status_code=415)
            model, operation = {"POST": (InsertRow, insert_table_row), "PATCH": (UpdateRow, update_table_row),
                                "DELETE": (DeleteRow, delete_table_row)}[request.method]
            body = model.model_validate_json(await request.body())
            result = await run_in_threadpool(operation, **target, **body.model_dump())
    except (ValidationError, json.JSONDecodeError):
        return JSONResponse({"error": "请求参数或 JSON 格式无效"}, status_code=422)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except psycopg.errors.InsufficientPrivilege:
        return JSONResponse({"error": "数据库角色缺少该操作的权限"}, status_code=403)
    except psycopg.IntegrityError:
        return JSONResponse({"error": "记录违反数据库约束"}, status_code=409)
    except psycopg.DataError:
        return JSONResponse({"error": "字段值与数据库类型不匹配"}, status_code=422)
    except psycopg.Error:
        return JSONResponse({"error": "数据库操作失败"}, status_code=503)
    return JSONResponse(result, status_code=201 if request.method == "POST" else 200,
                        headers={"Cache-Control": "no-store"})


def execute_sql(sql: str, params: tuple = ()) -> list[dict]:
    """执行内部 SQL 语句并返回结果。"""

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)

            if cursor.description is not None:
                return cursor.fetchall()

            return []


def read_register(query, *, source, key, sort, filters, values, choices, page, selected,
                  detail_query=None, selected_value="%s"):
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
            detail = conn.execute(f"SELECT {detail_query or query} FROM {source} WHERE {key} = {selected_value}",
                                  (selected,)).fetchone()
        options = {}
        for name, field in choices.items():
            records = conn.execute(f"SELECT DISTINCT {field} AS value FROM {source} "
                                   f"WHERE {field} IS NOT NULL ORDER BY 1").fetchall()
            options[name] = [row["value"] for row in records]
    return dict(items=rows, total=total, page=page, page_size=size, selected=detail, **options)


async def register_response(request, *, query, source, key, sort, search, equals, choices, base_filters=(),
                            detail_query=None, selected_value="%s", date_ranges=None):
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
    for param, (field, operator) in (date_ranges or {}).items():
        if value := params.get(param):
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                return JSONResponse({"error":"日期筛选格式无效"},status_code=422)
            filters.append(f"{field} {operator} %s")
            values.append(parsed)
    try:
        result = await run_in_threadpool(read_register, query, source=source, key=key, sort=sort,
                                         filters=filters, values=values, choices=choices,
                                         page=page, selected=params.get("selected"),
                                         detail_query=detail_query, selected_value=selected_value)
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


@mcp.custom_route("/api/customers", methods=["GET"])
async def customers(request: Request) -> JSONResponse:
    return await register_response(
        request, query="c.*, c.xmin::text AS version", source="public.customers c", key="c.customer_id::text",
        sort="c.updated_at DESC, c.customer_id",
        search="c.customer_code, c.customer_name, c.short_name, c.tax_id, c.contact_name, c.phone, c.email, c.owner_name",
        equals={"category": "c.status"}, choices={"categories": "c.status"},
    )


class CustomerForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_code: str = Field(min_length=1, max_length=50)
    customer_name: str = Field(min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=50)
    status: str = Field(default="潜在客户", pattern="^(潜在客户|合作客户|暂停合作|流失客户)$")
    industry: str | None = Field(default=None, max_length=100)
    source: str | None = Field(default=None, max_length=100)
    owner_name: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=100)
    contact_title: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=500)
    country: str | None = Field(default=None, max_length=100)
    province: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = None
    postal_code: str | None = Field(default=None, max_length=20)
    billing_address: str | None = None
    shipping_address: str | None = None
    payment_terms: str | None = Field(default=None, max_length=100)
    credit_limit: Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)] | None = None
    annual_revenue: Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)] | None = None
    employee_count: int | None = Field(default=None, ge=0, le=2147483647)
    remark: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def empty_to_null(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class CustomerKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    version: str = Field(pattern=r"^[0-9]+$")


class CustomerEdit(CustomerForm, CustomerKey):
    pass


@mcp.custom_route("/api/customers", methods=["POST", "PUT", "DELETE"])
async def write_customer(request: Request) -> JSONResponse:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return JSONResponse({"error": "请使用 JSON 提交客户资料"}, status_code=415)
    model = {"POST": CustomerForm, "PUT": CustomerEdit, "DELETE": CustomerKey}[request.method]
    try:
        fields = model.model_validate_json(await request.body()).model_dump()
    except ValidationError as exc:
        name = ".".join(map(str, exc.errors()[0]["loc"]))
        return JSONResponse({"error": "客户字段无效：" + (name or "请求内容")}, status_code=422)
    if request.method == "POST":
        names = sql.SQL(", ").join(map(sql.Identifier, fields))
        query = sql.SQL("INSERT INTO public.customers ({}) VALUES ({})").format(
            names, sql.SQL(", ").join([sql.Placeholder()] * len(fields)))
        params = list(fields.values())
    else:
        customer_id, version = fields.pop("customer_id"), fields.pop("version")
        query = sql.SQL("DELETE FROM public.customers")
        if request.method == "PUT":
            assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in fields)
            query = sql.SQL("UPDATE public.customers SET {}").format(assignments)
        query += sql.SQL(" WHERE customer_id::text = %s AND xmin::text = %s")
        params = [*fields.values(), customer_id, version]
    try:
        rows = await run_in_threadpool(execute_sql, query + sql.SQL(" RETURNING customer_id::text"), tuple(params))
    except psycopg.errors.UniqueViolation:
        return JSONResponse({"error": "客户编号或税号已存在，请检查重复客户"}, status_code=409)
    except psycopg.IntegrityError:
        return JSONResponse({"error": "客户资料违反数据库约束，无法保存或删除"}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "客户操作失败，请检查数据库迁移和连接"}, status_code=503)
    if not rows:
        return JSONResponse({"error": "客户已被修改或删除，请刷新后重试"}, status_code=409)
    return JSONResponse(rows[0], status_code=201 if request.method == "POST" else 200)


class QuoteItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product: str = Field(min_length=1, max_length=100)
    product_model: str | None = Field(default=None, max_length=100)
    dn: str | None = Field(default=None, max_length=50)
    pressure: str | None = Field(default=None, max_length=50)
    material: str | None = Field(default=None, max_length=100)
    connection: str | None = Field(default=None, max_length=100)
    actuator: str | None = Field(default=None, max_length=100)
    technical_requirements: str = ""
    quantity: int = Field(gt=0, le=2147483647)
    unit: str = Field(default="台", min_length=1, max_length=20)
    unit_price: Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]
    discount_percent: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] = Decimal(0)
    tax_percent: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] = Decimal(0)


class QuoteForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    customer_id: UUID
    seller_name: str = Field(min_length=1, max_length=200)
    owner_name: str = Field(min_length=1, max_length=100)
    quote_date: date
    valid_until: date
    delivery_date: date
    delivery_address: str = ""
    payment_terms: str = ""
    shipping_fee: Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)] = Decimal(0)
    remark: str = ""
    items: list[QuoteItem] = Field(min_length=1, max_length=100)


class QuoteKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quotation_id: UUID
    version: str = Field(pattern=r"^[0-9]+$")


class QuoteEdit(QuoteForm, QuoteKey):
    pass


class QuoteAction(QuoteKey):
    action: str = Field(pattern="^(publish|accept|reject|cancel|revise|convert)$")
    feedback: str = ""
    revision_reason: str = ""


QUOTE_SOURCE = """public.quotations q LEFT JOIN LATERAL (
    SELECT COUNT(*) AS item_count, COALESCE(SUM(net_amount),0) AS net_total,
           COALESCE(SUM(tax_amount),0) AS tax_total FROM public.quotation_items
    WHERE quotation_id = q.quotation_id
) totals ON TRUE"""
QUOTE_COLUMNS = """q.*, q.xmin::text AS version, totals.item_count,
    totals.net_total::text AS net_total, totals.tax_total::text AS tax_total,
    (totals.net_total + totals.tax_total + q.shipping_fee)::text AS grand_total,
    (q.valid_until < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS expired"""
QUOTE_DETAILS = QUOTE_COLUMNS + """, (SELECT jsonb_agg(to_jsonb(i) || jsonb_build_object(
    'unit_price',i.unit_price::text,'net_amount',i.net_amount::text,'tax_amount',i.tax_amount::text,
    'discount_percent',i.discount_percent::text,'tax_percent',i.tax_percent::text)
    ORDER BY line_number) FROM public.quotation_items i WHERE i.quotation_id=q.quotation_id) AS items"""


@mcp.custom_route("/api/quotations", methods=["GET"])
async def quotations(request):
    return await register_response(
        request, query=QUOTE_COLUMNS, detail_query=QUOTE_DETAILS, source=QUOTE_SOURCE,
        key="q.quotation_id::text", sort="q.updated_at DESC, q.quotation_id",
        search="q.quotation_number, q.title, q.customer_snapshot->>'customer_name', q.owner_name",
        equals={"category":"q.status", "customer":"q.customer_id::text", "owner":"q.owner_name"},
        choices={"categories":"q.status"},
        date_ranges={"date_from":("q.quote_date",">="),"date_to":("q.quote_date","<=")},
    )


def save_quote_items(conn, quotation_id, items):
    for number, item in enumerate(items, 1):
        fields = item.model_dump()
        fields.update(quotation_id=quotation_id, line_number=number)
        names = sql.SQL(", ").join(map(sql.Identifier, fields))
        conn.execute(sql.SQL("INSERT INTO public.quotation_items ({}) VALUES ({})").format(
            names, sql.SQL(", ").join([sql.Placeholder()] * len(fields))), list(fields.values()))


def insert_quote(conn, fields, items, number=None, revision=1, snapshot=None):
    customer = conn.execute("SELECT to_jsonb(c) AS data FROM public.customers c WHERE customer_id=%s",
                            (fields["customer_id"],)).fetchone()
    if not customer:
        raise ValueError("所选客户不存在")
    fields = dict(fields, quotation_id=uuid4(), quotation_number=number or "QUO-" + uuid4().hex[:16].upper(),
                  revision=revision, customer_snapshot=Jsonb(snapshot or customer["data"]))
    names = sql.SQL(", ").join(map(sql.Identifier, fields))
    conn.execute(sql.SQL("INSERT INTO public.quotations ({}) VALUES ({})").format(
        names, sql.SQL(", ").join([sql.Placeholder()] * len(fields))), list(fields.values()))
    save_quote_items(conn, fields["quotation_id"], items)
    return str(fields["quotation_id"])


def mutate_quote(method, body):
    with get_connection() as conn:
        if method in ("POST", "PUT"):
            if body.valid_until < body.quote_date or body.delivery_date < body.quote_date:
                raise ValueError("有效期和计划交付日期须不早于报价日期")
        if method == "POST":
            return insert_quote(conn, body.model_dump(exclude={"items"}), body.items)
        row = conn.execute("""SELECT *, xmin::text AS version,
                valid_until < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date AS expired
                FROM public.quotations WHERE quotation_id=%s FOR UPDATE""", (body.quotation_id,)).fetchone()
        if not row or row["version"] != body.version:
            raise ValueError("报价已被修改或删除，请刷新后重试")
        if method == "PUT":
            if row["status"] != "草稿":
                raise ValueError("只有草稿可编辑，请通过修订生成新版本")
            fields = body.model_dump(exclude={"quotation_id","version","items"})
            customer = conn.execute("SELECT to_jsonb(c) AS data FROM public.customers c WHERE customer_id=%s",
                                    (body.customer_id,)).fetchone()
            if not customer:
                raise ValueError("所选客户不存在")
            fields["customer_snapshot"] = Jsonb(customer["data"])
            assignments = sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in fields)
            conn.execute(sql.SQL("UPDATE public.quotations SET {},updated_at=NOW() WHERE quotation_id=%s").format(assignments),
                         [*fields.values(), body.quotation_id])
            conn.execute("DELETE FROM public.quotation_items WHERE quotation_id=%s", (body.quotation_id,))
            save_quote_items(conn, body.quotation_id, body.items)
        elif method == "DELETE":
            if row["status"] != "草稿":
                raise ValueError("仅可删除草稿，正式报价可作废")
            conn.execute("DELETE FROM public.quotations WHERE quotation_id=%s", (body.quotation_id,))
        elif body.action == "revise":
            if row["status"] not in ("已报价","已拒绝") or not body.revision_reason.strip():
                raise ValueError("已报价或已拒绝的报价可修订，请填写修订原因")
            fields = {k: row[k] for k in QuoteForm.model_fields if k != "items"}
            fields["revision_reason"] = body.revision_reason
            records = conn.execute("SELECT * FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number",
                                   (body.quotation_id,)).fetchall()
            items = [QuoteItem(**{k:r[k] for k in QuoteItem.model_fields}) for r in records]
            new_id = insert_quote(conn, fields, items, row["quotation_number"], row["revision"]+1, row["customer_snapshot"])
            conn.execute("UPDATE public.quotations SET status='已修订',updated_at=NOW() WHERE quotation_id=%s", (body.quotation_id,))
            return new_id
        elif body.action == "convert":
            if row["status"] != "已接受" or row["converted_at"]:
                raise ValueError("仅已接受且未转单的报价可生成订单")
            items = conn.execute("SELECT * FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number",
                                 (body.quotation_id,)).fetchall()
            if not items:
                raise ValueError("报价没有产品明细，无法转单")
            for item in items:
                order_id = "SO-" + body.quotation_id.hex[:20] + "-" + str(item["line_number"])
                price = (item["unit_price"] * (1 - item["discount_percent"]/100)).quantize(Decimal(".0001"), rounding=ROUND_HALF_UP)
                note = json.dumps({"报价单":row["quotation_number"],"版本":row["revision"],
                    "税率":str(item["tax_percent"]),"付款条件":row["payment_terms"],"交货地点":row["delivery_address"],
                    "报价单运费":str(row["shipping_fee"]), "技术要求":item["technical_requirements"],
                    "DN":item["dn"],"压力":item["pressure"],"材质":item["material"],
                    "连接":item["connection"],"驱动":item["actuator"]},ensure_ascii=False)
                conn.execute("""INSERT INTO public.orders(order_id,customer,product,product_model,quantity,unit,unit_price,due_date,remark)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (order_id,row["customer_snapshot"]["customer_name"],item["product"],item["product_model"],
                     item["quantity"],item["unit"],price,row["delivery_date"],note))
                conn.execute("UPDATE public.quotation_items SET generated_order_id=%s WHERE item_id=%s", (order_id,item["item_id"]))
            conn.execute("UPDATE public.quotations SET converted_at=NOW(),updated_at=NOW() WHERE quotation_id=%s", (body.quotation_id,))
        else:
            transitions = {"publish":("草稿","已报价"),"accept":("已报价","已接受"),
                           "reject":("已报价","已拒绝"),"cancel":(row["status"],"已作废")}
            source, target = transitions[body.action]
            if row["status"] != source or row["status"] in ("已作废","已修订","已接受"):
                raise ValueError("当前状态不支持此操作")
            if body.action in ("publish","accept") and row["expired"]:
                raise ValueError("报价已过有效期，请修订有效期后继续")
            if body.action == "publish" and not conn.execute(
                    "SELECT 1 FROM public.quotation_items WHERE quotation_id=%s LIMIT 1", (body.quotation_id,)).fetchone():
                raise ValueError("请先添加产品明细")
            conn.execute("UPDATE public.quotations SET status=%s,feedback=%s,updated_at=NOW() WHERE quotation_id=%s",
                         (target,body.feedback,body.quotation_id))
        return str(body.quotation_id)


@mcp.custom_route("/api/quotations", methods=["POST","PUT","PATCH","DELETE"])
async def write_quotation(request):
    try:
        model = {"POST":QuoteForm,"PUT":QuoteEdit,"PATCH":QuoteAction,"DELETE":QuoteKey}[request.method]
        body = model.model_validate_json(await request.body())
        identifier = await run_in_threadpool(mutate_quote, request.method, body)
        return JSONResponse({"quotation_id":identifier}, status_code=201 if request.method=="POST" else 200)
    except ValidationError as exc:
        return JSONResponse({"error":"报价字段无效：" + ".".join(map(str,exc.errors()[0]["loc"]))},status_code=422)
    except ValueError as exc:
        return JSONResponse({"error":str(exc)},status_code=409)
    except psycopg.IntegrityError:
        return JSONResponse({"error":"报价与数据库记录冲突，请检查客户、编号和关联订单"},status_code=409)
    except psycopg.Error:
        return JSONResponse({"error":"报价操作失败，请检查迁移和数据库连接"},status_code=503)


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


EVENT_TITLE = "COALESCE(NULLIF(btrim(e.remark), ''), NULLIF(e.payload->>'title', ''), e.source_event_id)"
EVENT_SORT = "e.occurred_at DESC, e.event_id"


@mcp.custom_route("/api/production-events", methods=["GET"])
async def production_events(request: Request) -> JSONResponse:
    # 兼容旧链接：通过附件编号定位它所属的事件。
    selected_value = "(SELECT event_id::text FROM public.production_event_files WHERE file_id::text = %s)" if request.query_params.get("by_file") == "1" else "%s"
    return await register_response(
        request, source="public.production_events e", key="e.event_id::text", sort=EVENT_SORT,
        query=f"e.event_id, e.event_type, e.occurred_at, e.order_id, e.source, {EVENT_TITLE} AS title",
        search="e.event_id, e.remark, e.payload->>'title', e.source_event_id, e.source, e.event_type, e.order_id",
        equals={"category": "e.event_type", "order": "e.order_id"},
        choices={"categories": "e.event_type", "orders": "e.order_id"},
        detail_query="""e.*, COALESCE((SELECT jsonb_agg(to_jsonb(f) ORDER BY f.created_at, f.file_id)
                         FROM public.production_event_files f WHERE f.event_id = e.event_id), '[]') AS files""",
        selected_value=selected_value,
    )


@mcp.custom_route("/api/production-event-files/latest", methods=["GET"])
@mcp.custom_route("/api/production-events/latest", methods=["GET"])
async def latest_production_events(request: Request) -> JSONResponse:
    query = f"""
        SELECT e.event_id, e.event_type, e.occurred_at, e.source, {EVENT_TITLE} AS title
        FROM public.production_events e
        ORDER BY {EVENT_SORT}
        LIMIT 3
    """
    try:
        rows = await run_in_threadpool(execute_sql, query)
    except psycopg.Error:
        return JSONResponse({"error": "最新生产事件暂时无法读取"}, status_code=503)
    return JSONResponse(to_jsonable_python(rows), headers={"Cache-Control": "no-store"})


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
    customer: str = Field(min_length=1, max_length=200)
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

def create_app():
    app = mcp.streamable_http_app()
    app.add_middleware(SessionAuth)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="数据库服务与管理员账号维护")
    parser.add_argument("--manage-user", choices=["create", "reset-password", "disable", "enable"])
    parser.add_argument("--username")
    args = parser.parse_args()
    if args.manage_user:
        if not args.username:
            parser.error("请提供 --username")
        try:
            manage_user(args.manage_user, args.username)
        except (ValueError, psycopg.Error) as exc:
            parser.exit(1, "账号操作失败，请检查账号、数据库迁移和连接配置。\n")
    else:
        uvicorn.run(create_app(), host="0.0.0.0", port=8000)
