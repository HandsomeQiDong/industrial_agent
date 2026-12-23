"""PostgreSQL 通用行服务：在同一进程提供 MCP 工具、通用 HTTP CRUD 和工作台业务接口。"""

import json
import os
import secrets
import hashlib
import hmac
import getpass
import argparse
import re
import csv
import io
from urllib.parse import quote as quote_url
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import partial
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4
from dotenv import load_dotenv
import sales_flow
import sales_lite
import quote_documents
import sales_access
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import to_jsonable_python

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb, set_json_loads
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
import uvicorn
from sales_orders import OrderQuantity, validate_order_quantity, register_document_routes, legacy_commercial, ITEMS as SALES_ORDER_ITEMS
from products import ProductForm, register_product_routes
from database_tool import register_database_tool, authorize_mcp
from inventory import register_inventory_routes, ItemForm, RackForm, BatchForm, DocumentForm
from product_bom import BomForm, register_bom_routes
from notifications import register_notification_routes
from production_plan import PlanForm, register_plan_routes
from organization import register_organization_routes
from fulfillment import register_fulfillment_routes
from production_execution import WorkOrderForm, ReportForm, register_execution_routes
from user_management import register_user_routes, audit_context, guard as user_guard
from base_data import register_base_data_routes
from system_settings import register_settings_routes
from equipment_registry import register_equipment_routes

# 加载当前文件所在目录下的环境变量配置文件
load_dotenv(Path(__file__).resolve().parent / ".env")
# Compose 注入凭据。直接在源码目录启动时从同一份本地文件读取。
if not os.getenv("DB_PASSWORD"):
    load_dotenv(Path(__file__).resolve().parents[1] / "db-server" / ".env.writer")

# 1. 服务配置


mcp = FastMCP(
    "PostgreSQL MCP Server",
    stateless_http=True,
    host="0.0.0.0",
    port=8000,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "db-mcp:8000",
            "localhost:8000",
            "127.0.0.1:8000",
        ],
        allowed_origins=[],
    ),
)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "postgres"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "delivery_db"),
    "user": os.getenv("DB_USER", "mcp_writer"),
    "password": os.environ["DB_PASSWORD"],
    "connect_timeout": 5,
    "row_factory": dict_row,
}
BUSINESS_TZ = timezone(timedelta(hours=8))


# 2. 数据库连接与 SQL 执行


from number_reservations import register_number_routes, reservation_context, PATHS as NUMBER_PATHS


def get_connection():
    """建立数据库连接。"""
    conn = psycopg.connect(**DB_CONFIG)
    context = reservation_context.get()
    if context:
        conn.execute("SELECT set_config('app.number_token',%s,true),set_config('app.number_user',%s,true)", context)
    return conn


@contextmanager
def rule_connection():
    try:
        with get_connection() as conn:
            yield conn
    except psycopg.errors.CheckViolation as exc:
        raise ValueError(business_constraint_message(exc)) from exc


def execute_sql(statement: str | sql.Composable, params: tuple = ()) -> list[dict]:
    """执行内部 SQL 语句并返回结果。"""

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(statement, params)

            if cursor.description is not None:
                return cursor.fetchall()

            return []


def write_versioned_row(table, key, method, fields, actor=None):
    """业务表单经 Pydantic 验证后写入，更新和删除校验列表读取时的 xmin。"""
    fields = dict(fields)
    target = sql.Identifier("public", table)
    primary_key = sql.Identifier(key)
    if method == "POST":
        columns = sql.SQL(", ").join(map(sql.Identifier, fields))
        statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            target, columns, sql.SQL(", ").join([sql.Placeholder()] * len(fields))
        )
        params = list(fields.values())
    else:
        identifier, version = fields.pop(key), fields.pop("version")
        statement = sql.SQL("DELETE FROM {}").format(target)
        if method != "DELETE":
            assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in fields)
            statement = sql.SQL("UPDATE {} SET {}, updated_at = NOW()").format(target, assignments)
        statement += sql.SQL(" WHERE {}::text = %s AND xmin::text = %s").format(primary_key)
        params = [*fields.values(), identifier, version]
    statement += sql.SQL(" RETURNING {}::text AS {}").format(primary_key, primary_key)
    if table=="orders" and method in ("POST","PUT"):
        with get_connection() as conn:
            if conn.execute("""SELECT 1 FROM auth.sales_config WHERE discount_limit IS NOT NULL OR require_bom OR tax IS NOT NULL
                         OR EXISTS(SELECT 1 FROM auth.sales_prices WHERE product_id=%s)""",(fields.get("product_id"),)).fetchone():
                raise ValueError("销售定价已启用，请在销售订单中填写价格与税率")
            return conn.execute(statement, tuple(params)).fetchall()
    if actor:
        with get_connection() as conn:
            audit_context(conn, actor, "维护客户", method)
            team=actor.get('sales_owners')
            if team is not None:
                if method!='POST':sales_access.check(conn,actor,'customer',identifier)
                if method!='DELETE':
                    if (method=='POST' or 'owner_name' in fields) and fields.get('owner_name') not in team:raise ValueError('请选择本团队销售负责人')
                    prior=None if method=='POST' else conn.execute('SELECT credit_limit FROM customers WHERE customer_id=%s',(identifier,)).fetchone()['credit_limit']
                    if 'credit_limit' in fields and fields['credit_limit']!=prior:raise ValueError('信用额度请由财务维护')
            return conn.execute(statement, tuple(params)).fetchall()
    return execute_sql(statement, tuple(params))


# 3. 通用数据库行操作与 MCP 工具


BUSINESS_NUMBER_FIELDS = {
    "product_categories": "category_code",
    "product_attribute_templates": "template_code",
    "inventory_items": "item_code",
    "inventory_racks": "rack_code",
    "inventory_batches": "batch_code",
    "inventory_documents": "document_number",
    "products": "product_code",
    "customers": "customer_code",
    "orders": "order_id",
    "quotations": "quotation_number",
    "product_boms": "bom_code",
    "production_plans": "plan_number",
    "production_work_orders": "work_order_number",
}


def table_columns(conn, schema, table):
    columns = conn.execute(
        """
        SELECT a.attname AS name, format_type(a.atttypid, a.atttypmod) AS type,
               a.attnotnull AS not_null, a.attgenerated <> '' AS generated,
               a.attidentity AS identity_kind,
               pg_get_expr(d.adbin, d.adrelid) AS default_value,
               EXISTS (SELECT 1 FROM pg_catalog.pg_index i
                       WHERE i.indrelid = c.oid AND i.indisprimary AND a.attnum = ANY(i.indkey)) AS primary_key
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
        LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
        WHERE n.nspname::text = %s AND c.relname::text = %s AND c.relkind IN ('r', 'p')
          AND n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'auth')
          AND a.attnum > 0 AND NOT a.attisdropped
          AND has_schema_privilege(n.oid, 'USAGE')
          AND has_table_privilege(c.oid, 'SELECT')
        ORDER BY a.attnum
    """,
        (schema, table),
    ).fetchall()
    if not columns:
        raise ValueError("业务表不存在或当前角色无权读取")
    for column in columns:
        if schema == "public" and column["name"] == BUSINESS_NUMBER_FIELDS.get(table):
            column.update(system_generated=True, readonly_after_create=True)
    return {column["name"]: column for column in columns}


class TableRows:
    def __init__(self, conn, schema, table):
        self.conn = conn
        self.schema, self.name = schema, table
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
            self.input_row, sql.SQL(" AND ").join(conditions)
        ), [Jsonb(filters)]

    def locate_one(self, filters):
        if not filters:
            raise ValueError("修改或删除需要提供能定位一行的条件")
        source, params = self.filtered_source(filters)
        matches = self.conn.execute(
            sql.SQL("SELECT t.tableoid, t.ctid, to_jsonb(t.*) AS record")
            + source
            + sql.SQL(" LIMIT 2 FOR UPDATE OF t"),
            params,
        ).fetchall()
        if len(matches) != 1:
            raise ValueError("未找到该记录" if not matches else "条件匹配多行，请提供更具体的条件")
        return matches[0]

    def write(self, statement, params):
        row = self.conn.execute(statement + sql.SQL(" RETURNING to_jsonb(t.*) AS record"), params).fetchone()
        if row is None:
            raise ValueError("数据库未写入该记录")
        return to_jsonable_python(row["record"])

    def insert(self, values):
        self.check_fields(values, writing=True)
        values = validate_table_values(self.schema, self.name, values)
        statement = sql.SQL("INSERT INTO {} AS t").format(self.table)
        if not values:
            return self.write(statement + sql.SQL(" DEFAULT VALUES"), [])
        fields = sql.SQL(", ").join(map(sql.Identifier, values))
        return self.write(
            statement + sql.SQL(" ({0}) SELECT {0} FROM {1}").format(fields, self.input_row),
            [Jsonb(values)],
        )

    def update(self, filters, values):
        if not values:
            raise ValueError("请提供要更新的字段")
        self.check_fields(values, writing=True)
        current = self.locate_one(filters)
        values = validate_table_values(self.schema, self.name, values, current["record"])
        location = current["tableoid"], current["ctid"]
        assignments = sql.SQL(", ").join(sql.SQL("{0} = v.{0}").format(sql.Identifier(k)) for k in values)
        statement = sql.SQL("UPDATE {} AS t SET {} FROM {} AS v WHERE t.tableoid = %s AND t.ctid = %s").format(
            self.table, assignments, self.input_row
        )
        return self.write(statement, [Jsonb(values), *location])

    def delete(self, filters):
        current = self.locate_one(filters)
        location = current["tableoid"], current["ctid"]
        statement = sql.SQL("DELETE FROM {} AS t WHERE t.tableoid = %s AND t.ctid = %s").format(self.table)
        return self.write(statement, location)


def readable_tables(conn, schema):
    tables = conn.execute(
        """
        SELECT c.relname AS name FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname::text = %s AND c.relkind IN ('r', 'p')
          AND n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'auth')
          AND has_schema_privilege(n.oid, 'USAGE') AND has_table_privilege(c.oid, 'SELECT')
        ORDER BY c.relname
    """,
        (schema,),
    ).fetchall()
    return {"tables": [t["name"] for t in tables]}


def describe_table(table: str, schema: str = "public") -> dict:
    """查看业务表字段、类型、主键、默认值、生成列及系统编号标记，schema 和 table 分别传入。"""
    with get_connection() as conn:
        return {"columns": list(table_columns(conn, schema, table).values())}


def query_table(
    table: str, filters: dict[str, Any] | None = None, limit: int = 100, offset: int = 0, schema: str = "public"
) -> dict:
    """分页查询业务表，filters 为字段到精确值的映射，多个条件同时满足。"""
    with get_connection() as conn:
        return query_rows(conn, table, filters, limit, offset, schema)


def query_rows(conn, table, filters=None, limit=100, offset=0, schema='public'):
    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("limit 范围为 1 至 500，offset 必须非负")
    rows = TableRows(conn, schema, table)
    source, params = rows.filtered_source(filters)
    records = conn.execute(
        sql.SQL("SELECT to_jsonb(t.*) AS record")
        + source
        + sql.SQL(" ORDER BY t.tableoid, t.ctid LIMIT %s OFFSET %s"),
        [*params, limit, offset],
    ).fetchall()
    return {"data": to_jsonable_python([row["record"] for row in records]), "count": len(records)}


def insert_table_row(table: str, values: dict[str, Any], schema: str = "public") -> dict:
    """插入一行；系统编号字段请省略，由数据库生成。其他省略字段使用默认值。日期用 ISO 字符串，高精度金额可用十进制字符串。"""
    with rule_connection() as conn:
        return TableRows(conn, schema, table).insert(values)


def update_table_row(table: str, filters: dict[str, Any], values: dict[str, Any], schema: str = "public") -> dict:
    """更新匹配的一行，仅写入 values 指定的字段；条件匹配多行时取消操作。"""
    with rule_connection() as conn:
        return TableRows(conn, schema, table).update(filters, values)


def delete_table_row(table: str, filters: dict[str, Any], confirm: bool = False, schema: str = "public") -> dict:
    """按条件删除一行；用户确认后传 confirm=true，条件须唯一定位目标。"""
    if not confirm:
        raise ValueError("删除操作需要确认")
    with rule_connection() as conn:
        return TableRows(conn, schema, table).delete(filters)


# 4. 会话认证与账号维护


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return "$".join(("scrypt", salt, digest))


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_matches(password, stored):
    try:
        salt = stored.split("$")[1]
        return hmac.compare_digest(password_hash(password, salt), stored)
    except (ValueError, IndexError):
        return False


DUMMY_PASSWORD_HASH = password_hash("unknown-user", "0" * 32)


def session_user(token):
    if not token:
        return None
    with get_connection() as conn:
        return conn.execute(
            """SELECT u.user_id::text, u.username,u.display_name,u.role,u.must_change_password,s.csrf_token,a.job sales_job,a.owners sales_owners FROM auth.sessions s
            JOIN auth.users u ON u.user_id = s.user_id LEFT JOIN auth.sales_assignments a ON a.user_id=u.user_id
            WHERE s.token_hash = %s AND s.expires_at > NOW() AND u.is_active""",
            (token_hash(token),),
        ).fetchone()


class SessionAuth(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path.rstrip("/") == "/mcp":
            denied = authorize_mcp(request)
            if denied is not None:
                return denied
            return await call_next(request)
        if (
            not path.startswith("/api/")
            or path.startswith("/api/database/")
            or path == "/api/auth/login"
            or (path == "/api/sales-flow/receipt" and request.method == "POST")
            or (path in ("/api/branding", "/api/branding/logo") and request.method in ("GET", "HEAD"))
        ):
            return await call_next(request)
        try:
            user = await run_in_threadpool(session_user, request.cookies.get("delivery_session"))
        except psycopg.Error:
            return JSONResponse({"error": "认证服务暂时不可用，请联系管理员检查数据库迁移"}, status_code=503)
        if not user:
            return JSONResponse({"error": "请先登录"}, status_code=401)
        if user["must_change_password"] and path not in ("/api/auth/me", "/api/auth/logout", "/api/auth/password"):
            return JSONResponse(
                {"error": "请先修改初始或重置后的密码", "code": "PASSWORD_CHANGE_REQUIRED"}, status_code=403
            )
        if (path == "/api/users" or path.startswith("/api/users/")) and user["role"] != "admin":
            return JSONResponse({"error": "仅系统管理员可以管理用户"}, status_code=403)
        if path in ("/api/settings", "/api/settings/audit", "/api/settings/dsh") and user["role"] != "admin":
            return JSONResponse({"error": "仅系统管理员可以管理企业配置"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not secrets.compare_digest(
            request.headers.get("x-csrf-token", "").encode(), user["csrf_token"].encode()
        ):
            return JSONResponse({"error": "登录校验已失效，请刷新页面"}, status_code=403)
        if (
            user["role"] == "viewer"
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and path not in ("/api/auth/logout", "/api/auth/password", "/api/notifications/read", "/api/preferences")
        ):
            return JSONResponse({"error": "只读账号不能提交业务变更"}, status_code=403)
        if not sales_access.allowed(user,path,request.method):
            return JSONResponse({"error":"当前销售岗位无此操作权限","code":"FORBIDDEN"},403)
        request.state.user = user
        reset = None
        if request.method == "POST" and request.headers.get("X-Number-Reservation"):
            try:
                number_token = str(UUID(request.headers["X-Number-Reservation"]))

                def check_number():
                    with get_connection() as conn:
                        return conn.execute(
                            "SELECT auth.reservation_kind(%s,%s) AS kind", (number_token, user["user_id"])
                        ).fetchone()["kind"]

                number_kind = await run_in_threadpool(check_number)
                if NUMBER_PATHS.get(number_kind) != path:
                    return JSONResponse({"error": "编号不属于当前账号或业务类型"}, status_code=409)
            except (ValueError, psycopg.Error):
                return JSONResponse({"error": "编号校验失败，请重试"}, status_code=409)
            reset = reservation_context.set((number_token, str(user["user_id"])))
        try:
            response = await call_next(request)
        finally:
            if reset is not None:
                reservation_context.reset(reset)
        response.headers["Cache-Control"] = "no-store"
        return response


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)


def authenticate(username, password):
    with get_connection() as conn:
        user = conn.execute(
            "SELECT *, locked_until > NOW() AS locked FROM auth.users WHERE username = %s FOR UPDATE", (username,)
        ).fetchone()
        stored = user["password_hash"] if user else DUMMY_PASSWORD_HASH
        valid = password_matches(password, stored)
        if not user or not user["is_active"] or user["locked"]:
            return None
        if not valid:
            conn.execute(
                """UPDATE auth.users SET failed_attempts = failed_attempts + 1,
                locked_until = CASE WHEN failed_attempts >= 4 THEN NOW() + INTERVAL '15 minutes' END
                WHERE user_id = %s""",
                (user["user_id"],),
            )
            return None
        conn.execute("DELETE FROM auth.sessions WHERE expires_at <= NOW()")
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        conn.execute(
            "UPDATE auth.users SET last_login_at=clock_timestamp(),failed_attempts=0,locked_until=NULL WHERE user_id=%s",
            (user["user_id"],),
        )
        conn.execute(
            """INSERT INTO auth.sessions(token_hash, user_id, csrf_token, expires_at)
            VALUES (%s, %s, %s, NOW() + INTERVAL '8 hours')""",
            (token_hash(token), user["user_id"], csrf),
        )
        assignment=conn.execute("SELECT job FROM auth.sales_assignments WHERE user_id=%s",(user['user_id'],)).fetchone()
        return {
            "sales_job": assignment['job'] if assignment else None,
            "user_id": str(user["user_id"]),
            "username": user["username"],
            "display_name": user["display_name"],
            "role": user["role"],
            "must_change_password": user["must_change_password"],
            "csrf_token": csrf,
            "token": token,
        }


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
    response.set_cookie(
        "delivery_session",
        token,
        httponly=True,
        samesite="lax",
        max_age=28800,
        secure=os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true",
    )
    return response


@mcp.custom_route("/api/auth/me", methods=["GET"])
async def current_user(request):
    return JSONResponse(request.state.user, headers={"Cache-Control": "no-store"})


@mcp.custom_route("/api/auth/logout", methods=["POST"])
async def logout(request):
    try:
        await run_in_threadpool(
            execute_sql,
            "DELETE FROM auth.sessions WHERE token_hash = %s",
            (token_hash(request.cookies["delivery_session"]),),
        )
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
        if len(password) < 10 or len(password) > 128 or password != getpass.getpass("再次输入密码: "):
            raise ValueError("密码长度不符合要求或两次输入不一致")
        hashed = password_hash(password)
    with get_connection() as conn:
        user_guard(conn)
        audit_context(
            conn,
            {"username": "运维命令", "user_id": None},
            {
                "create": "创建账号",
                "reset-password": "重置密码",
                "disable": "停用账号",
                "enable": "启用账号",
                "grant-admin": "授予管理员角色",
            }[action],
            "服务器管理命令显式执行",
        )
        if action == "create":
            if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", username):
                raise ValueError("新账号格式无效")
            conn.execute(
                "INSERT INTO auth.users(username,password_hash,must_change_password) VALUES (%s,%s,TRUE)",
                (username, hashed),
            )
        else:
            user = conn.execute(
                "SELECT user_id,is_active FROM auth.users WHERE username=%s FOR UPDATE", (username,)
            ).fetchone()
            if not user:
                raise ValueError("账号不存在")
            if action == "reset-password":
                conn.execute(
                    "UPDATE auth.users SET password_hash=%s,must_change_password=TRUE,failed_attempts=0,locked_until=NULL WHERE user_id=%s",
                    (hashed, user["user_id"]),
                )
            elif action == "grant-admin":
                if not user["is_active"]:
                    raise ValueError("账号已停用，请先启用后再授权")
                conn.execute("UPDATE auth.users SET role='admin' WHERE user_id=%s", (user["user_id"],))
            else:
                conn.execute(
                    "UPDATE auth.users SET is_active=%s WHERE user_id=%s", (action == "enable", user["user_id"])
                )
            conn.execute("DELETE FROM auth.sessions WHERE user_id=%s", (user["user_id"],))
    print("账号操作已完成")


# 5. 通用数据库 HTTP 接口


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
        return JSONResponse(
            {"error": "通用数据库接口需要认证"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
        )
    target = request.path_params
    try:
        if request.method in ("GET", "HEAD"):
            params = request.query_params
            filters = json.loads(params.get("filters", "{}"))
            if not isinstance(filters, dict):
                raise ValueError("filters 必须为 JSON 对象")
            result = await run_in_threadpool(
                query_table,
                **target,
                filters=filters,
                limit=int(params.get("limit", 100)),
                offset=int(params.get("offset", 0)),
            )
        else:
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return JSONResponse({"error": "请求体必须为 application/json"}, status_code=415)
            model, operation = {
                "POST": (InsertRow, insert_table_row),
                "PATCH": (UpdateRow, update_table_row),
                "DELETE": (DeleteRow, delete_table_row),
            }[request.method]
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
    return JSONResponse(
        result, status_code=201 if request.method == "POST" else 200, headers={"Cache-Control": "no-store"}
    )


# 6. 业务列表查询


def read_register(
    query, *, source, key, sort, filters, values, choices, page, selected, detail_query=None, selected_value="%s", page_size=50, team=None, owner_column=None
):
    scoped=team is not None and owner_column is not None
    restrict=owner_column+' IN (SELECT customer_id FROM customers WHERE owner_name=ANY(%s))' if scoped else ''
    if scoped:
        filters=[*filters,restrict]
        values=[*values,team]
    # SQL 片段由业务路由固定提供；所有用户输入均作为参数绑定。
    where = " WHERE " + " AND ".join(filters) if filters else ""
    with get_connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        total = conn.execute("SELECT count(*) AS n FROM " + source + where, values).fetchone()["n"]
        size = page_size
        page = min(page, max(1, (total + size - 1) // size))
        select = f"SELECT {query} FROM {source}"
        rows = conn.execute(
            select + where + f" ORDER BY {sort} LIMIT %s OFFSET %s", [*values, size, (page - 1) * size]
        ).fetchall()
        detail = None
        if selected:
            detail = conn.execute(
                f"SELECT {detail_query or query} FROM {source} WHERE {key} = {selected_value}"+(" AND "+restrict if scoped else ""),
                (selected,team) if scoped else (selected,)
            ).fetchone()
        options = {}
        for name, field in choices.items():
            records = conn.execute(
                f"SELECT DISTINCT {field} AS value FROM {source} " f"WHERE {field} IS NOT NULL "+("AND "+restrict if scoped else "")+" ORDER BY 1",
                (team,) if scoped else ()
            ).fetchall()
            options[name] = [row["value"] for row in records]
    return dict(items=rows, total=total, page=page, page_size=size, selected=detail, **options)


def register_filters(params, search, equals, base_filters=()):
    """List and export share literal keyword matching and bound equality filters."""
    filters, values = list(base_filters), []
    if keyword := params.get("keyword", "").strip():
        filters.append(f"strpos(lower(concat_ws(' ', {search})), lower(%s)) > 0")
        values.append(keyword)
    for param, field in equals.items():
        if value := params.get(param):
            filters.append(f"{field} = %s")
            values.append(value)
    return filters, values


async def register_response(
    request,
    *,
    query,
    source,
    key,
    sort,
    search,
    equals,
    choices,
    base_filters=(),
    detail_query=None,
    selected_value="%s",
    date_ranges=None,
    filter_builder=None,
    page_size=50,
):
    params = request.query_params
    try:
        page = int(params.get("page", "1"))
        if page < 1:
            raise ValueError
    except ValueError:
        return JSONResponse({"error": "页码必须是正整数"}, status_code=400)
    try:
        filters, values = (
            filter_builder(params) if filter_builder else register_filters(params, search, equals, base_filters)
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    for param, (field, operator) in (date_ranges or {}).items():
        if value := params.get(param):
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                return JSONResponse({"error": "日期筛选格式无效"}, status_code=422)
            filters.append(f"{field} {operator} %s")
            values.append(parsed)
    try:
        result = await run_in_threadpool(
            read_register,
            query,
            source=source,
            key=key,
            sort=sort,
            filters=filters,
            values=values,
            choices=choices,
            page=page,
            team=request.state.user.get('sales_owners'),
            owner_column={'/api/orders':'o.customer_id','/api/customers':'c.customer_id',
                '/api/sales-orders':'d.customer_id','/api/quotations':'q.customer_id'}.get(request.url.path),
            selected=params.get("selected"),
            detail_query=detail_query,
            selected_value=selected_value,
            page_size=page_size,
        )
    except psycopg.Error:
        return JSONResponse({"error": "数据库记录暂时无法读取"}, status_code=503)
    return JSONResponse(to_jsonable_python(result), headers={"Cache-Control": "no-store"})


# 7. 订单 HTTP 接口及统计


@mcp.custom_route("/api/orders", methods=["GET"])
async def sales_orders(request: Request) -> JSONResponse:
    featured = request.query_params.get("featured") == "1"
    return await register_response(
        request,
        query="""o.*,o.xmin::text AS version,o.status AS registered_status,f.fulfillment_status AS status,
                 f.actual_delivery_date AS actual_delivery_date,f.changed AS updated_at,f.shipped,f.signed""",
        source="public.orders o JOIN auth.sales_lines f ON f.line_id=o.order_id",
        key="o.order_id",
        sort="o.due_date, o.order_id" if featured else "o.order_date DESC, o.order_id",
        search="o.order_id, o.sales_order_id, o.customer, o.product, o.product_model",
        equals={"category": "f.fulfillment_status", "customer": "o.customer_id::text"},
        choices={"categories": "f.fulfillment_status"},
        base_filters=("o.is_key_order",) if featured else (),
    )


UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]


class OrderKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(min_length=1, max_length=50)


class OrderForm(OrderKey):
    product_id: UUID | None = None
    customer: str = Field(default="", max_length=200)
    customer_id: UUID | None = None
    product: str = Field(min_length=1, max_length=100)
    product_model: str | None = Field(default=None, max_length=100)
    quantity: OrderQuantity
    unit: str = Field(default="台", min_length=1, max_length=20)
    unit_price: UnitPrice | None = None
    order_date: date = Field(default_factory=lambda: datetime.now(BUSINESS_TZ).date())
    due_date: date
    actual_delivery_date: date | None = None
    status: Literal["待生产", "生产中", "待发运", "已交付", "已取消"] = "待生产"
    priority: int = Field(default=3, ge=1, le=5)
    remark: str | None = None
    owner_name: str | None = Field(default=None, max_length=100)
    estimated_delivery_date: date | None = None

    @model_validator(mode="after")
    def consistent_delivery(self):
        validate_order_quantity(self.quantity, self.unit)
        if (self.status == "已交付") != (self.actual_delivery_date is not None):
            raise ValueError("已交付订单须填写实际交付日期，其他状态须清空实际交付日期")
        if any(
            value and value < self.order_date
            for value in (self.due_date, self.actual_delivery_date, self.estimated_delivery_date)
        ):
            raise ValueError("交付日期不得早于下单日期")
        return self


class CreateOrder(OrderForm):
    # A supplied identifier is valid only as the locator of an existing order.
    order_id: None = None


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
    models = {"POST": CreateOrder, "PUT": EditedOrder, "PATCH": StarredOrder, "DELETE": ExistingOrder}
    try:
        body = models[method].model_validate_json(await request.body())
        fields = body.model_dump()
        if method == "POST" and fields.get("order_id") is None:
            fields.pop("order_id", None)
        for name in ("owner_name", "estimated_delivery_date", "customer_id", "product_id"):
            if name not in body.model_fields_set:
                fields.pop(name, None)
    except ValidationError as exc:
        if exc.errors()[0]["type"] == "value_error":
            return JSONResponse({"error": str(exc.errors()[0]["ctx"]["error"])}, status_code=422)
        field = ".".join(map(str, exc.errors()[0]["loc"]))
        return JSONResponse({"error": "订单字段无效：" + (field or "请求内容")}, status_code=422)

    try:
        rows = await run_in_threadpool(write_versioned_row, "orders", "order_id", method, fields)
    except ValueError as exc:
        return JSONResponse({"error":str(exc)},status_code=409)
    except psycopg.errors.UniqueViolation:
        return JSONResponse({"error": "订单号已存在"}, status_code=409)
    except psycopg.errors.ForeignKeyViolation:
        return JSONResponse(
            {
                "error": (
                    "该订单已有关联记录，无法删除"
                    if method == "DELETE"
                    else "关联的客户、产品档案或来源报价不存在，请重新选择"
                )
            },
            status_code=409,
        )
    except psycopg.errors.CheckViolation as exc:
        return JSONResponse({"error": business_constraint_message(exc)}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "写入失败，请检查数据库权限和迁移状态"}, status_code=503)
    if not rows:
        return JSONResponse({"error": "订单已被修改或删除，请刷新后重试"}, status_code=409)
    return JSONResponse(to_jsonable_python(rows[0]), status_code=201 if method == "POST" else 200)


@mcp.custom_route("/api/orders/pending-summary", methods=["GET"])
async def pending_order_summary(request: Request) -> JSONResponse:
    """按当前状态汇总仍需交付的订单，每行订单计为一笔。"""
    sql = """
        SELECT status AS name,
               COUNT(*) FILTER (WHERE actual_delivery_date IS NULL AND status <> '已签收') AS value,
               COUNT(*) FILTER (WHERE actual_delivery_date IS NULL AND status <> '已签收'
                                AND due_date < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS overdue,
               trim_scale((CASE WHEN COUNT(*) = 0 THEN 0 ELSE SUM(amount) END) * 0.0001)::text AS sales_amount_wan,
               COUNT(*) FILTER (WHERE amount IS NULL) AS unpriced
        FROM auth.sales_documents
        WHERE status <> '已取消'
        GROUP BY GROUPING SETS ((), (status))
        ORDER BY GROUPING(status) DESC, value DESC, status
    """
    headers = {"Cache-Control": "no-store"}
    try:
        team=request.state.user.get('sales_owners')
        if team is not None:
            sql=sql.replace('GROUP BY GROUPING','AND customer_id IN (SELECT customer_id FROM customers WHERE owner_name=ANY(%s)) GROUP BY GROUPING')
        rows = await run_in_threadpool(execute_sql, sql,(team,) if team is not None else ())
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
            "as_of": datetime.now(BUSINESS_TZ).isoformat(),
        },
        headers=headers,
    )


ORDER_STAGES = [
    ("confirmed", "订单确认"),
    ("technical", "技术确认"),
    ("materials", "物料准备"),
    ("production", "生产"),
    ("inspection", "检验"),
    ("shipping", "待发运"),
    ("delivered", "交付完成"),
]


def read_order_workspace(order_id, page, user=None):
    with get_connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        sales_access.check(conn,user,'order',order_id)
        order = conn.execute(
            """SELECT *,
            due_date - (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date AS days_until_due
            FROM auth.sales_documents WHERE order_id=public.resolve_sales_order(%s)""",
            (order_id,),
        ).fetchone()
        if order:
            order_id = order["order_id"]
        if not order:
            raise ValueError("订单不存在")
        if order["status"] == "已取消":
            state = "已取消"
        elif order["actual_delivery_date"] or order["status"] == "已交付":
            state = "已交付"
        elif order["days_until_due"] < 0:
            state = "已逾期"
        elif order["estimated_delivery_date"] and order["estimated_delivery_date"] > order["due_date"]:
            state = "预计延期"
        else:
            state = "交期正常"
        milestones = conn.execute(
            """SELECT *, xmin::text AS version FROM public.order_milestones
            WHERE order_id=%s ORDER BY position, milestone_id""",
            (order_id,),
        ).fetchall()
        for milestone in milestones:
            milestone["readonly"] = milestone["stage_code"] == "delivered"
            if milestone["readonly"]:
                milestone["planned_date"] = order["due_date"]
                milestone["actual_date"] = order["actual_delivery_date"]
                milestone["status"] = "已完成" if state == "已交付" else "不适用" if state == "已取消" else "未开始"
                milestone["remark"] = "由订单实际交付日期及状态确定"
                milestone["updated_by"] = "订单资料"
                milestone["updated_at"] = order["updated_at"]
        events = conn.execute(
            """SELECT event_id, event_type, occurred_at, source,
            COALESCE(NULLIF(btrim(remark),''), NULLIF(payload->>'title',''),source_event_id) AS title
            FROM public.production_events WHERE order_id IN (SELECT order_id FROM public.orders WHERE sales_order_id=%s) ORDER BY occurred_at DESC,event_id LIMIT 20""",
            (order_id,),
        ).fetchall()
        counts = conn.execute(
            """SELECT count(*) AS total,
            count(*) FILTER (WHERE status='待跟进') AS open,
            count(*) FILTER (WHERE status='待跟进' AND next_followup_at <= NOW()) AS due
            FROM public.order_followups WHERE order_id=%s""",
            (order_id,),
        ).fetchone()
        page = min(page, max(1, (counts["total"] + 19) // 20))
        followups = conn.execute(
            """SELECT *, xmin::text AS version,
            (status='待跟进' AND next_followup_at <= NOW()) AS is_due FROM public.order_followups
            WHERE order_id=%s ORDER BY created_at DESC,followup_id LIMIT 20 OFFSET %s""",
            (order_id, (page - 1) * 20),
        ).fetchall()
        quote = conn.execute(
            """SELECT quotation_id,quotation_number,revision,currency,shipping_fee,payment_terms,delivery_address,title
            FROM public.quotations WHERE quotation_id=%s""",
            (order["source_quotation_id"],),
        ).fetchone()
        items = conn.execute(
            "SELECT " + SALES_ORDER_ITEMS + " FROM auth.sales_documents d WHERE d.order_id=%s", (order_id,)
        ).fetchone()["items"]
        for item in items:
            item["legacy_commercial"] = (
                legacy_commercial(item.get("remark")) if order["pricing_mode"] == "legacy" else None
            )
        plans = conn.execute(
            """SELECT p.plan_id,p.plan_number,p.order_id,p.product,p.product_model,p.quantity,p.unit,
            CASE WHEN p.status='已确认' AND x.open_count=0 AND x.good_quantity>=p.quantity THEN '可关闭' ELSE p.status END status,p.start_date,p.finish_date,
            x.good_quantity,x.scrap_quantity,x.work_order_count FROM public.production_plans p JOIN public.plan_execution x USING(plan_id)
            WHERE p.order_id IN (SELECT order_id FROM public.orders WHERE sales_order_id=%s) ORDER BY p.created_at DESC LIMIT 100""",
            (order_id,),
        ).fetchall()
        work_orders = conn.execute(
            """SELECT w.work_order_id,w.work_order_number,w.order_id,w.product,w.product_model,w.quantity,w.unit,w.status,w.finish_date,t.good_quantity,t.scrap_quantity
            FROM public.production_work_orders w JOIN public.work_order_totals t USING(work_order_id)
            WHERE w.order_id IN (SELECT order_id FROM public.orders WHERE sales_order_id=%s) ORDER BY w.created_at DESC LIMIT 100""",
            (order_id,),
        ).fetchall()
        related_counts = conn.execute(
            """SELECT (SELECT count(*) FROM production_plans WHERE order_id IN(SELECT order_id FROM orders WHERE sales_order_id=%s)) AS plans,
            (SELECT count(*) FROM production_work_orders WHERE order_id IN(SELECT order_id FROM orders WHERE sales_order_id=%s)) AS work_orders""",
            (order_id, order_id),
        ).fetchone()
        return dict(
            delivery_state=state,
            days_until_due=order["days_until_due"],
            estimated_delivery_date=order["estimated_delivery_date"],
            milestones=milestones,
            items=items,
            plans=plans,
            work_orders=work_orders,
            related_counts=related_counts,
            events=events,
            followups=followups,
            followup_counts=counts,
            page=page,
            page_size=20,
            quote=quote,
        )


@mcp.custom_route("/api/orders/workspace", methods=["GET"])
async def order_workspace(request):
    try:
        page = int(request.query_params.get("page", "1"))
        if page < 1:
            raise ValueError("页码必须为正整数")
        result = await run_in_threadpool(read_order_workspace, request.query_params.get("order_id", ""), page,request.state.user)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404 if str(exc) == "订单不存在" else 422)
    except psycopg.Error:
        return JSONResponse({"error": "订单跟进数据暂时不可用，请检查迁移与连接"}, status_code=503)
    return JSONResponse(to_jsonable_python(result), headers={"Cache-Control": "no-store"})


class MilestoneEdit(OrderKey):
    milestone_id: UUID
    version: str = Field(pattern=r"^[0-9]+$")
    status: str = Field(pattern="^(未开始|进行中|已完成|不适用)$")
    planned_date: date | None = None
    actual_date: date | None = None
    remark: str = ""


class FollowupForm(OrderKey):
    followup_id: UUID
    content: str = Field(min_length=1, max_length=10000)
    issue: str = Field(default="", max_length=10000)
    owner_name: str = Field(default="", max_length=100)
    next_step: str = Field(default="", max_length=10000)
    next_followup_at: AwareDatetime | None = None
    status: str = Field(default="待跟进", pattern="^(待跟进|已完成)$")

    @field_validator("content")
    @classmethod
    def content_required(cls, value):
        if not value.strip():
            raise ValueError("请填写跟进内容")
        return value


class FollowupEdit(FollowupForm):
    version: str = Field(pattern=r"^[0-9]+$")


def save_order_activity(method, kind, body, username,user=None):
    with get_connection() as conn:
        sales_access.check(conn,user,'order',body.order_id)
        if not conn.execute(
            "SELECT 1 FROM public.sales_order_headers WHERE order_id=%s FOR UPDATE", (body.order_id,)
        ).fetchone():
            raise ValueError("订单不存在")
        if kind == "milestones" and method == "POST":
            for position, (code, name) in enumerate(ORDER_STAGES):
                conn.execute(
                    """INSERT INTO public.order_milestones(order_id,stage_code,stage_name,position,updated_by)
                    VALUES(%s,%s,%s,%s,%s) ON CONFLICT(order_id,stage_code) DO NOTHING""",
                    (body.order_id, code, name, position, username),
                )
            return
        if kind == "milestones":
            if (body.status == "已完成") != (body.actual_date is not None):
                raise ValueError("已完成节点须填写实际完成日期，其他状态须清空实际日期")
            result = conn.execute(
                """UPDATE public.order_milestones SET status=%s,planned_date=%s,
                actual_date=%s,remark=%s,updated_by=%s,updated_at=NOW()
                WHERE milestone_id=%s AND order_id=%s AND xmin::text=%s AND stage_code <> 'delivered'
                RETURNING milestone_id""",
                (
                    body.status,
                    body.planned_date,
                    body.actual_date,
                    body.remark,
                    username,
                    body.milestone_id,
                    body.order_id,
                    body.version,
                ),
            ).fetchone()
        else:
            fields = body.model_dump(exclude={"version"})
            identifier = fields.pop("followup_id")
            values = (
                fields["content"],
                fields["issue"],
                fields["owner_name"],
                fields["next_step"],
                fields["next_followup_at"],
                fields["status"],
            )
            if method == "POST":
                conn.execute(
                    """INSERT INTO public.order_followups(followup_id,order_id,content,issue,owner_name,
                    next_step,next_followup_at,status,created_by,updated_by,completed_at)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s='已完成' THEN NOW() END)
                    ON CONFLICT(followup_id) DO NOTHING""",
                    (identifier, body.order_id, *values, username, username, body.status),
                )
                result = conn.execute(
                    "SELECT followup_id FROM public.order_followups WHERE followup_id=%s AND order_id=%s",
                    (identifier, body.order_id),
                ).fetchone()
            else:
                result = conn.execute(
                    """UPDATE public.order_followups SET content=%s,issue=%s,owner_name=%s,
                    next_step=%s,next_followup_at=%s,status=%s,updated_by=%s,updated_at=NOW(),
                    completed_at=CASE WHEN %s='已完成' THEN COALESCE(completed_at,NOW()) END
                    WHERE followup_id=%s AND order_id=%s AND xmin::text=%s RETURNING followup_id""",
                    (*values, username, body.status, identifier, body.order_id, body.version),
                ).fetchone()
        if not result:
            raise ValueError("记录已变更或不存在，请刷新后重试")


@mcp.custom_route("/api/orders/milestones", methods=["POST", "PUT"])
@mcp.custom_route("/api/orders/followups", methods=["POST", "PUT"])
async def write_order_activity(request):
    kind = request.url.path.rsplit("/", 1)[-1]
    model = (
        (OrderKey if request.method == "POST" else MilestoneEdit)
        if kind == "milestones"
        else (FollowupForm if request.method == "POST" else FollowupEdit)
    )
    try:
        body = model.model_validate_json(await request.body())
        await run_in_threadpool(save_order_activity, request.method, kind, body, request.state.user["username"],request.state.user)
    except ValidationError as exc:
        return JSONResponse({"error": "跟进字段无效：" + ".".join(map(str, exc.errors()[0]["loc"]))}, status_code=422)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "保存失败，请检查数据库连接和迁移"}, status_code=503)
    return JSONResponse({"success": True})


# 8. 客户 HTTP 接口

CUSTOMER_SEARCH = (
    "c.customer_code, c.customer_name, c.short_name, c.tax_id, c.contact_name, c.phone, c.email, c.owner_name"
)
CUSTOMER_FILTERS = {"category": "c.status"}
CUSTOMER_EXPORT_FIELDS = (
    ("customer_code", "客户编号"),
    ("customer_name", "客户全称"),
    ("short_name", "客户简称"),
    ("tax_id", "统一社会信用代码 / 税号"),
    ("status", "客户阶段"),
    ("industry", "所属行业"),
    ("source", "客户来源"),
    ("owner_name", "销售负责人"),
    ("contact_name", "联系人姓名"),
    ("contact_title", "联系人职务"),
    ("phone", "联系电话"),
    ("email", "电子邮箱"),
    ("website", "企业网站"),
    ("country", "国家 / 地区"),
    ("province", "省 / 州"),
    ("city", "城市"),
    ("postal_code", "邮政编码"),
    ("address", "详细地址"),
    ("billing_address", "账单地址"),
    ("shipping_address", "收货地址"),
    ("payment_terms", "付款条件"),
    ("credit_limit", "信用额度（元）"),
    ("annual_revenue", "年营业收入（元）"),
    ("employee_count", "员工人数"),
    ("remark", "备注"),
    ("created_at", "创建时间（北京时间）"),
    ("updated_at", "更新时间（北京时间）"),
)


def csv_cell(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(BUSINESS_TZ).strftime("%Y-%m-%d %H:%M:%S")
    text = str(value)
    # Quoting alone does not stop spreadsheet software from executing formulas.
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def customer_filters(params):
    filters, values = register_filters(params, CUSTOMER_SEARCH, CUSTOMER_FILTERS)
    for param, fields in {
        "industry": ("c.industry",),
        "contact": ("c.contact_name", "c.phone"),
        "owner": ("c.owner_name",),
    }.items():
        empty = params.get(param + "_empty", "")
        if empty not in ("", "1"):
            raise ValueError("客户列筛选条件无效")
        if empty == "1":
            filters.append(" AND ".join("NULLIF(btrim(COALESCE(" + field + ",'')), '') IS NULL" for field in fields))
        elif value := params.get(param, "").strip():
            if len(value) > 200:
                raise ValueError("列筛选关键词最多200个字符")
            filters.append("strpos(lower(concat_ws(' ', " + ",".join(fields) + ")), lower(%s)) > 0")
            values.append(value)
    return filters, values


def customer_export(params,team=None):
    filters, values = customer_filters(params)
    if team is not None:
        filters=[*filters,'c.owner_name=ANY(%s)']
        values=[*values,team]
    ordering=CUSTOMER_SORTS.get(params.get('sort','updated_desc'))
    if ordering is None:raise ValueError('客户列表排序无效')
    where = " WHERE " + " AND ".join(filters) if filters else ""
    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow([label for _, label in CUSTOMER_EXPORT_FIELDS])
    fields = sql.SQL(", ").join(sql.Identifier("c", key) for key, _ in CUSTOMER_EXPORT_FIELDS)
    with get_connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        # One snapshot, no page limit and no per-page downloads or partial files.
        with conn.cursor(name="customer_export") as cursor:
            cursor.execute(
                sql.SQL(
                    "SELECT {} FROM public.customers c" + where + " ORDER BY " + ordering
                ).format(fields),
                values,
            )
            for row in cursor:
                writer.writerow([csv_cell(row[key]) for key, _ in CUSTOMER_EXPORT_FIELDS])
    return ("\ufeff" + output.getvalue()).encode("utf-8")


@mcp.custom_route("/api/customers/export", methods=["GET"])
async def export_customers(request: Request) -> Response:
    try:
        content = await run_in_threadpool(customer_export, request.query_params,request.state.user.get("sales_owners"))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except psycopg.Error:
        return JSONResponse({"error": "客户导出失败，请检查业务服务连接后重试"}, status_code=503)
    filename = "客户资料-" + datetime.now(BUSINESS_TZ).strftime("%Y%m%d-%H%M%S") + ".csv"
    return Response(
        content,
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=customers.csv; filename*=UTF-8''" + quote_url(filename),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


CUSTOMER_SORTS={
    'updated_desc':'c.updated_at DESC, c.customer_id',
    'name_asc':'c.customer_name ASC, c.customer_id',
    'name_desc':'c.customer_name DESC, c.customer_id',
}

@mcp.custom_route("/api/customers", methods=["GET"])
async def customers(request: Request) -> JSONResponse:
    try:
        size=int(request.query_params.get('page_size','50'))
        if size not in (20,50,100):raise ValueError
        ordering=CUSTOMER_SORTS[request.query_params.get('sort','updated_desc')]
    except (ValueError,KeyError):
        return JSONResponse({'error':'客户列表排序或每页数量无效'},status_code=422)
    columns = "c.*, c.xmin::text AS version"
    if request.query_params.get("recent_followup") == "1":
        columns += """, (SELECT f.note FROM auth.sales_followups f WHERE f.customer_id=c.customer_id
                         ORDER BY f.created_at DESC, f.id DESC LIMIT 1) AS recent_followup"""
    return await register_response(
        request,
        query=columns,
        source="public.customers c",
        key="c.customer_id::text",
        sort=ordering,
        page_size=size,
        detail_query="c.*,c.xmin::text AS version,(SELECT count(*) FROM public.quotations q WHERE q.customer_id=c.customer_id) AS quotation_count,(SELECT count(DISTINCT o.sales_order_id) FROM public.orders o WHERE o.customer_id=c.customer_id) AS order_count",
        search=CUSTOMER_SEARCH,
        equals=CUSTOMER_FILTERS,
        choices={"categories": "c.status"},
        filter_builder=customer_filters,
    )


class CustomerForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_code: str | None = Field(default=None, min_length=1, max_length=50)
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
        data = model.model_validate_json(await request.body())
        if sales_lite.enabled(request) and request.method in ("POST", "PUT"):
            fields = data.model_dump(include=sales_lite.CUSTOMER_FIELDS, exclude_unset=True)
            if request.method == "POST":
                fields["owner_name"] = request.state.user["username"]
        else:
            fields = data.model_dump()
    except ValidationError as exc:
        name = ".".join(map(str, exc.errors()[0]["loc"]))
        return JSONResponse({"error": "客户字段无效：" + (name or "请求内容")}, status_code=422)
    if request.method == "POST" and fields.get("customer_code") is not None:
        return JSONResponse({"error": "客户编号由系统自动生成，新增时请勿填写"}, status_code=422)
    if fields.get("customer_code") is None:
        fields.pop("customer_code", None)
    try:
        rows = await run_in_threadpool(write_versioned_row, "customers", "customer_id", request.method, fields, request.state.user)
    except ValueError as exc:
        return JSONResponse({'error':str(exc)},409)
    except psycopg.errors.UniqueViolation:
        return JSONResponse({"error": "客户名称、编号或税号已存在，请检查重复客户"}, status_code=409)
    except psycopg.errors.CheckViolation as exc:
        return JSONResponse({"error": business_constraint_message(exc)}, status_code=409)
    except psycopg.IntegrityError:
        return JSONResponse({"error": "客户资料违反数据库约束，无法保存或删除"}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "客户操作失败，请检查数据库迁移和连接"}, status_code=503)
    if not rows:
        return JSONResponse({"error": "客户已被修改或删除，请刷新后重试"}, status_code=409)
    return JSONResponse(rows[0], status_code=201 if request.method == "POST" else 200)


# 9. 报价 HTTP 接口与事务


class QuoteItem(BaseModel):
    product_id: UUID | None = None
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product: str = Field(min_length=1, max_length=100)
    product_model: str | None = Field(default=None, max_length=100)
    dn: str | None = Field(default=None, max_length=50)
    pressure: str | None = Field(default=None, max_length=50)
    material: str | None = Field(default=None, max_length=100)
    connection: str | None = Field(default=None, max_length=100)
    actuator: str | None = Field(default=None, max_length=100)
    technical_requirements: str = ""
    quantity: OrderQuantity
    unit: str = Field(default="台", min_length=1, max_length=20)
    unit_price: Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]
    discount_percent: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] = Decimal(0)
    tax_percent: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] = Decimal(0)


    @field_validator("quantity", mode="wrap")
    @classmethod
    def valid_quantity_precision(cls, value, handler):
        try:
            return handler(value)
        except ValidationError as exc:
            raise ValueError("数量须大于0且不超过2147483647，最多支持6位小数") from exc

    @model_validator(mode="after")
    def valid_quantity_unit(self):
        # Omitted units are resolved from the configured default when writing.
        if "unit" in self.model_fields_set:
            validate_order_quantity(self.quantity, self.unit)
        return self


class QuoteHeader(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    currency: str = Field(default="CNY", pattern=r"^[A-Z]{3}$")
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

    @model_validator(mode="after")
    def valid_dates(self):
        if self.valid_until < self.quote_date or self.delivery_date < self.quote_date:
            raise ValueError("有效期和计划交付日期须不早于报价日期")
        return self


class QuoteForm(QuoteHeader):
    price_reason: str = Field(default="", max_length=500)
    items: list[QuoteItem] = Field(min_length=1, max_length=100)


def business_constraint_message(exc):
    """Only expose our business messages, never raw SQL or database internals."""
    messages = {
        "orders_status_valid": "请选择待生产、生产中、待发运、已交付或已取消",
        "orders_delivery_consistent": "已交付订单须填写实际交付日期，其他状态须清空实际交付日期",
        "orders_dates_valid": "交付日期不得早于下单日期",
        "orders_customer_snapshot_valid": "客户快照无效，请重新关联客户档案",
        "quotations_delivery_date_valid": "计划交付日期不得早于报价日期",
    }
    if exc.diag.constraint_name:
        return messages.get(exc.diag.constraint_name, "字段违反业务约束，请检查状态、日期及关联资料")
    # These messages are authored by migration 008's business triggers.
    return exc.diag.message_primary or "操作违反业务规则"


def validate_table_values(schema, table, values, current=None):
    """Generic tools reuse the form validators; database triggers enforce cross-row rules.

    Only values explicitly supplied by the caller are written on PATCH. Defaults are
    validated, not blindly copied over stored data. All public aliases resolve to the
    same PostgreSQL table triggers, including direct SQL clients.
    """
    if schema != "public" or table not in (
        "inventory_items",
        "inventory_racks",
        "inventory_batches",
        "inventory_documents",
        "products",
        "orders",
        "customers",
        "quotations",
        "quotation_items",
        "product_boms",
        "production_plans",
        "production_work_orders",
        "production_reports",
    ):
        return values
    if (
        table == "products"
        and current is not None
        and (not values.get("change_reason") or not str(values["change_reason"]).strip())
    ):
        raise ValueError("请填写产品修改原因")
    number_field = BUSINESS_NUMBER_FIELDS.get(table)
    if number_field in values:
        if current is not None and values[number_field] != current[number_field]:
            raise ValueError("系统编号生成后不可修改")
        if (
            current is None
            and values[number_field] is not None
            and not (
                table in ("quotations", "product_boms")
                and str(values.get("revision", 1)).isdigit()
                and int(values.get("revision", 1)) > 1
            )
        ):
            raise ValueError("编号由系统自动生成，新增时请勿填写")
    models = {
        "inventory_items": ItemForm,
        "inventory_racks": RackForm,
        "inventory_batches": BatchForm,
        "inventory_documents": DocumentForm,
        "products": ProductForm,
        "orders": OrderForm if current is not None else CreateOrder,
        "customers": CustomerForm,
        "quotation_items": QuoteItem,
        "quotations": QuoteHeader,
        "product_boms": BomForm,
        "production_plans": PlanForm,
        "production_work_orders": WorkOrderForm,
        "production_reports": ReportForm,
    }
    model = models[table]
    combined = {**(current or {}), **values}
    fields = {key: value for key, value in combined.items() if key in model.model_fields}
    try:
        checked = model.model_validate(fields).model_dump()
    except ValidationError as exc:
        issue = exc.errors()[0]
        if issue["type"] == "value_error":
            raise ValueError(str(issue["ctx"]["error"])) from exc
        raise ValueError("字段无效：" + ".".join(map(str, issue["loc"]))) from exc
    return to_jsonable_python(
        {
            key: checked.get(key, value)
            for key, value in values.items()
            if not (table == "orders" and current is None and key == "order_id" and value is None)
        }
    )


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
) totals ON TRUE
LEFT JOIN public.customers quote_customer ON quote_customer.customer_id = q.customer_id"""
# Latest customer identity/contact data is read live. The saved snapshot and
# quotation terms remain untouched, including for accepted/converted versions.
QUOTE_COLUMNS = """q.*, q.xmin::text AS version, totals.item_count,
    (SELECT order_id FROM sales_order_headers h WHERE h.source_quotation_id=q.quotation_id) AS converted_order_id,
    CASE WHEN quote_customer.customer_id IS NOT NULL THEN jsonb_build_object(
        'customer_id', quote_customer.customer_id, 'customer_code', quote_customer.customer_code,
        'customer_name', quote_customer.customer_name, 'contact_name', quote_customer.contact_name,
        'phone', quote_customer.phone, 'email', quote_customer.email, 'address', quote_customer.address
    ) ELSE NULL END AS customer_current,
    totals.net_total::text AS net_total, totals.tax_total::text AS tax_total,
    (totals.net_total + totals.tax_total + q.shipping_fee)::text AS grand_total,
    (q.valid_until < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date) AS expired"""
QUOTE_DETAILS = QUOTE_COLUMNS + """, (SELECT jsonb_agg(to_jsonb(i) || jsonb_build_object(
    'unit_price',i.unit_price::text,'net_amount',i.net_amount::text,'tax_amount',i.tax_amount::text,
    'discount_percent',i.discount_percent::text,'tax_percent',i.tax_percent::text,
    'generated_document_id',public.resolve_sales_order(i.generated_order_id))
    ORDER BY line_number) FROM public.quotation_items i WHERE i.quotation_id=q.quotation_id) AS items"""


@mcp.custom_route("/api/quotations", methods=["GET"])
async def quotations(request):
    return await register_response(
        request,
        query=QUOTE_COLUMNS,
        detail_query=QUOTE_DETAILS,
        source=QUOTE_SOURCE,
        key="q.quotation_id::text",
        sort="q.updated_at DESC, q.quotation_id",
        search="q.quotation_number, q.title, quote_customer.customer_name, q.customer_snapshot->>'customer_name', q.owner_name",
        equals={"category": "q.status", "customer": "q.customer_id::text", "owner": "q.owner_name"},
        choices={"categories": "q.status"},
        date_ranges={"date_from": ("q.quote_date", ">="), "date_to": ("q.quote_date", "<=")},
    )


def save_quote_items(conn, quotation_id, items):
    default_unit = conn.execute("SELECT auth.base_data_default('unit') AS code").fetchone()["code"]
    for number, item in enumerate(items, 1):
        fields = item.model_dump()
        if "unit" not in item.model_fields_set:
            fields["unit"] = default_unit
        validate_order_quantity(fields["quantity"], fields["unit"])
        fields.update(quotation_id=quotation_id, line_number=number)
        names = sql.SQL(", ").join(map(sql.Identifier, fields))
        conn.execute(
            sql.SQL("INSERT INTO public.quotation_items ({}) VALUES ({})").format(
                names, sql.SQL(", ").join([sql.Placeholder()] * len(fields))
            ),
            list(fields.values()),
        )


def sync_quote_items(conn, quotation_id, items):
    """Retain row identity for unchanged historical units, including reordering."""
    previous = conn.execute(
        "SELECT * FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number FOR UPDATE", (quotation_id,)
    ).fetchall()
    default_unit = conn.execute("SELECT auth.base_data_default('unit') AS code").fetchone()["code"]
    item_values = [
        item.model_dump() | ({} if "unit" in item.model_fields_set else {"unit": default_unit}) for item in items
    ]
    for values in item_values:
        validate_order_quantity(values["quantity"], values["unit"])
    matches = []
    for item, values in zip(items, item_values):
        match = next(
            (
                row
                for row in previous
                if (
                    "product_id" not in item.model_fields_set
                    or values["product_id"] is None
                    or row["product_id"] == values["product_id"]
                )
                and (row["product"], row["product_model"] or "", row["unit"])
                == (values["product"], values["product_model"] or "", values["unit"])
            ),
            None,
        )
        if match:
            previous.remove(match)
            if "product_id" not in item.model_fields_set:
                values["product_id"] = match["product_id"]
        matches.append(match)
    # Delete unused rows before inserting replacements, including at the 100-row limit.
    for row in previous:
        conn.execute("DELETE FROM public.quotation_items WHERE item_id=%s", (row["item_id"],))
    conn.execute(
        "UPDATE public.quotation_items SET line_number=line_number+100000 WHERE quotation_id=%s", (quotation_id,)
    )
    for number, (values, match) in enumerate(zip(item_values, matches), 1):
        if match:
            values["line_number"] = number
            assignments = sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in values)
            conn.execute(
                sql.SQL("UPDATE public.quotation_items SET {} WHERE item_id=%s").format(assignments),
                [*values.values(), match["item_id"]],
            )
        else:
            values.update(quotation_id=quotation_id, line_number=number)
            conn.execute(
                sql.SQL("INSERT INTO public.quotation_items ({}) VALUES ({})").format(
                    sql.SQL(",").join(map(sql.Identifier, values)), sql.SQL(",").join([sql.Placeholder()] * len(values))
                ),
                list(values.values()),
            )


def insert_quote(conn, fields, items, number=None, revision=1, snapshot=None):
    customer = conn.execute(
        "SELECT to_jsonb(c) AS data FROM public.customers c WHERE customer_id=%s", (fields["customer_id"],)
    ).fetchone()
    if not customer:
        raise ValueError("所选客户不存在")
    fields = dict(
        fields, quotation_id=uuid4(), revision=revision, customer_snapshot=Jsonb(snapshot or customer["data"])
    )
    if number is not None:
        fields["quotation_number"] = number
    names = sql.SQL(", ").join(map(sql.Identifier, fields))
    conn.execute(
        sql.SQL("INSERT INTO public.quotations ({}) VALUES ({})").format(
            names, sql.SQL(", ").join([sql.Placeholder()] * len(fields))
        ),
        list(fields.values()),
    )
    save_quote_items(conn, fields["quotation_id"], items)
    return str(fields["quotation_id"])


class ConvertedQuote(ValueError):
    def __init__(self, order_id):
        super().__init__("此版本已转单，请查看已有订单")
        self.order_id = order_id


def mutate_quote(method, body, actor=None, light=False):
    username = (actor or {}).get("username", "系统")
    with get_connection() as conn:
        if actor:
            audit_context(conn, actor, "维护报价", "报价维护与转单")
            if method!='POST':sales_access.check(conn,actor,'quote',body.quotation_id)
            if method in ('POST','PUT'):sales_access.check(conn,actor,'customer',body.customer_id)
        if method == "PATCH" and body.action == "convert":
            sales_lite.configure(conn, light)
            conn.execute("SELECT public.inventory_lock_for_write()")
        if method in ("POST", "PUT"):
            if body.valid_until < body.quote_date or body.delivery_date < body.quote_date:
                raise ValueError("有效期和计划交付日期须不早于报价日期")
        if method == "POST":
            fields = body.model_dump(exclude={"items", "price_reason"})
            if "currency" not in body.model_fields_set:
                fields["currency"] = conn.execute("SELECT auth.base_data_default('currency') AS code").fetchone()[
                    "code"
                ]
            identifier = insert_quote(conn, fields, body.items)
            sales_flow.check_prices(conn, identifier, body.price_reason, username)
            return identifier
        row = conn.execute(
            """SELECT *, xmin::text AS version,
                valid_until < (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date AS expired
                FROM public.quotations WHERE quotation_id=%s FOR UPDATE""",
            (body.quotation_id,),
        ).fetchone()
        if row and method == "PATCH" and body.action == "convert" and row["converted_at"]:
            linked=conn.execute("SELECT order_id FROM sales_order_headers WHERE source_quotation_id=%s",(body.quotation_id,)).fetchone()
            raise ConvertedQuote(linked["order_id"])
        if not row or row["version"] != body.version:
            raise ValueError("报价已被修改或删除，请刷新后重试")
        if method == "PUT":
            if row["status"] != "草稿":
                raise ValueError("只有草稿可编辑，请通过修订生成新版本")
            fields = body.model_dump(exclude={"quotation_id", "version", "items", "price_reason"})
            if "currency" not in body.model_fields_set:
                fields.pop("currency")
            customer = conn.execute(
                "SELECT to_jsonb(c) AS data FROM public.customers c WHERE customer_id=%s", (body.customer_id,)
            ).fetchone()
            if not customer:
                raise ValueError("所选客户不存在")
            fields["customer_snapshot"] = Jsonb(customer["data"])
            assignments = sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in fields)
            conn.execute(
                sql.SQL("UPDATE public.quotations SET {},updated_at=NOW() WHERE quotation_id=%s").format(assignments),
                [*fields.values(), body.quotation_id],
            )
            sync_quote_items(conn, body.quotation_id, body.items)
            sales_flow.check_prices(conn, body.quotation_id, body.price_reason, username)
        elif method == "DELETE":
            if row["status"] != "草稿":
                raise ValueError("仅可删除草稿，正式报价可作废")
            conn.execute("DELETE FROM public.quotations WHERE quotation_id=%s", (body.quotation_id,))
        elif body.action == "revise":
            if row["status"] not in ("已报价", "已拒绝") or not body.revision_reason.strip():
                raise ValueError("已报价或已拒绝的报价可修订，请填写修订原因")
            fields = {k: row[k] for k in QuoteHeader.model_fields}
            fields["revision_reason"] = body.revision_reason
            records = conn.execute(
                "SELECT * FROM public.quotation_items WHERE quotation_id=%s ORDER BY line_number", (body.quotation_id,)
            ).fetchall()
            items = [QuoteItem(**{k: r[k] for k in QuoteItem.model_fields}) for r in records]
            new_id = insert_quote(
                conn, fields, items, row["quotation_number"], row["revision"] + 1, row["customer_snapshot"]
            )
            conn.execute(
                "UPDATE public.quotations SET status='已修订',updated_at=NOW() WHERE quotation_id=%s",
                (body.quotation_id,),
            )
            return new_id
        elif body.action == "convert":
            if row["status"] != "已接受" or row["converted_at"]:
                raise ValueError("仅已接受且未转单的报价可生成订单")
            if row["currency"] != "CNY":
                raise ValueError("销售订单当前仅支持人民币，外币报价暂不可转单")
            sales_flow.guard_quote(conn, row, convert=True, light=light)
            order = conn.execute("SELECT public.convert_quotation_to_sales_order(%s) AS id", (body.quotation_id,)).fetchone()
            sales_flow.auto_plans(conn, order["id"], actor)
            sales_flow.event(conn,"quote",body.quotation_id,"生成订单",username,order_id=order["id"])
        else:
            transitions = {
                "publish": ("草稿", "已报价"),
                "accept": ("已报价", "已接受"),
                "reject": ("已报价", "已拒绝"),
                "cancel": (row["status"], "已作废"),
            }
            source, target = transitions[body.action]
            if body.action == "accept":
                sales_flow.guard_quote(conn, row, light=light)
            if row["status"] != source or row["status"] in ("已作废", "已修订", "已接受"):
                raise ValueError("当前状态不支持此操作")
            if body.action in ("publish", "accept") and row["expired"]:
                raise ValueError("报价已过有效期，请修订有效期后继续")
            if (
                body.action == "publish"
                and not conn.execute(
                    "SELECT 1 FROM public.quotation_items WHERE quotation_id=%s LIMIT 1", (body.quotation_id,)
                ).fetchone()
            ):
                raise ValueError("请先添加产品明细")
            conn.execute(
                "UPDATE public.quotations SET status=%s,feedback=%s,updated_at=NOW() WHERE quotation_id=%s",
                (target, body.feedback, body.quotation_id),
            )
            sales_flow.event(conn,"quote",body.quotation_id,
                ("人工代录" if body.action in ("accept","reject") else "")+target,
                username,before=source,after=target,note=body.feedback)
        return str(body.quotation_id)


@mcp.custom_route("/api/quotations", methods=["POST", "PUT", "PATCH", "DELETE"])
async def write_quotation(request):
    try:
        model = {"POST": QuoteForm, "PUT": QuoteEdit, "PATCH": QuoteAction, "DELETE": QuoteKey}[request.method]
        body = model.model_validate_json(await request.body())
        identifier = await run_in_threadpool(mutate_quote, request.method, body, request.state.user, sales_lite.enabled(request))
        result = {"quotation_id": identifier}
        if request.method == "PATCH" and body.action == "convert":
            rows = await run_in_threadpool(execute_sql, "SELECT order_id FROM sales_order_headers WHERE source_quotation_id=%s", (identifier,))
            if rows: result["order_id"] = rows[0]["order_id"]
        return JSONResponse(result, status_code=201 if request.method == "POST" else 200)
    except ConvertedQuote as exc:
        return JSONResponse({"error":str(exc),"order_id":exc.order_id,"code":"ALREADY_CONVERTED"},409)
    except ValidationError as exc:
        if exc.errors()[0]["type"] == "value_error":
            return JSONResponse({"error": str(exc.errors()[0]["ctx"]["error"])}, status_code=422)
        return JSONResponse({"error": "报价字段无效：" + ".".join(map(str, exc.errors()[0]["loc"]))}, status_code=422)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except psycopg.errors.CheckViolation as exc:
        await run_in_threadpool(sales_flow.record_credit_block,get_connection,request.state.user['username'],
                                getattr(body,'quotation_id',None),exc.diag.message_primary)
        return JSONResponse(sales_flow.rejection(business_constraint_message(exc)), status_code=409)
    except psycopg.IntegrityError:
        return JSONResponse({"error": "报价与数据库记录冲突，请检查客户、产品档案、编号和关联订单"}, status_code=409)
    except psycopg.Error:
        return JSONResponse({"error": "报价操作失败，请检查迁移和数据库连接"}, status_code=503)


# 10. 生产事件 HTTP 接口


@mcp.custom_route("/api/production-event-files", methods=["GET"])
async def production_event_files(request: Request) -> JSONResponse:
    return await register_response(
        request,
        query="f.*, e.event_type, e.order_id, e.occurred_at, e.source",
        source="public.production_event_files f JOIN public.production_events e ON e.event_id = f.event_id",
        key="f.file_id::text",
        sort="e.occurred_at DESC, f.created_at DESC, f.file_id",
        search="f.file_name, f.file_category, f.file_path, f.remark, e.event_type, e.order_id, e.source, e.event_id",
        equals={"category": "e.event_type", "order": "e.order_id", "event": "e.event_id::text"},
        choices={"categories": "e.event_type", "orders": "e.order_id"},
    )


EVENT_TITLE = "COALESCE(NULLIF(btrim(e.remark), ''), NULLIF(e.payload->>'title', ''), e.source_event_id)"
EVENT_SORT = "e.occurred_at DESC, e.event_id"


@mcp.custom_route("/api/production-events", methods=["GET"])
async def production_events(request: Request) -> JSONResponse:
    # 兼容旧链接：通过附件编号定位它所属的事件。
    selected_value = (
        "(SELECT event_id::text FROM public.production_event_files WHERE file_id::text = %s)"
        if request.query_params.get("by_file") == "1"
        else "%s"
    )
    return await register_response(
        request,
        source="public.production_events e",
        key="e.event_id::text",
        sort=EVENT_SORT,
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


# 11. 服务启动与命令行入口


register_document_routes(mcp, get_connection, register_response, register_filters, csv_cell)
register_bom_routes(mcp, get_connection, register_response)
register_product_routes(mcp, get_connection, register_response, register_filters, csv_cell)
register_inventory_routes(mcp, get_connection, register_response, register_filters, csv_cell)
register_database_tool(mcp, lambda: DB_CONFIG, TableRows, readable_tables, table_columns, query_rows, session_user)
register_notification_routes(mcp, get_connection)
register_plan_routes(mcp, get_connection, register_response)
register_execution_routes(mcp, get_connection, register_response)
register_fulfillment_routes(mcp, get_connection, register_response)
register_organization_routes(mcp, get_connection, register_response)
register_user_routes(mcp, get_connection, password_hash, password_matches)
register_number_routes(mcp, get_connection)
register_settings_routes(mcp, get_connection)
register_base_data_routes(mcp, get_connection)
register_equipment_routes(mcp, get_connection, csv_cell)


sales_flow.register_sales_flow(mcp, get_connection, CustomerForm)
quote_documents.register(mcp, get_connection)


def create_app():
    app = mcp.streamable_http_app()
    app.add_middleware(SessionAuth)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="数据库服务与管理员账号维护")
    parser.add_argument("--manage-user", choices=["create", "reset-password", "disable", "enable", "grant-admin"])
    parser.add_argument("--username")
    args = parser.parse_args()
    if args.manage_user:
        if not args.username:
            parser.error("请提供 --username")
        try:
            manage_user(args.manage_user, args.username)
        except ValueError as exc:
            parser.exit(1, "账号操作失败：" + str(exc) + "\n")
        except psycopg.errors.CheckViolation as exc:
            parser.exit(1, "账号操作失败：" + exc.diag.message_primary + "\n")
        except psycopg.Error:
            parser.exit(1, "账号操作失败，请检查账号、数据库迁移和连接配置。\n")
    else:
        uvicorn.run(create_app(), host="0.0.0.0", port=8000)
