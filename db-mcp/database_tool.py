"""Single DSH tool. Only SELECT accepts SQL. All mutations use validated operations."""
import json
import logging
import os
import secrets
from typing import Any, Literal, get_args

import psycopg
from mcp.server.fastmcp import Context
from pglast import ast, parse_sql
from pglast.parser import ParseError
from pglast.visitors import Visitor
from pydantic import StrictBool, ValidationError
from pydantic_core import to_jsonable_python
from starlette.responses import JSONResponse

from inventory import DocumentAction, act_inventory, save_inventory
from products import CategoryForm, save_category

logger = logging.getLogger(__name__)
Action = Literal[
    "list_tables", "describe_table", "query_table",
    "insert_table_row", "update_table_row", "delete_table_row",
    "save_inventory_document", "post_inventory_document",
    "product_category.create", "product_category.update", "batch",
]
READ_ACTIONS = {"list_tables", "describe_table", "query_table"}
# Keep custom casts, volatile routines, catalog access and service functions out of query mode.
FUNCTIONS = frozenset("""
    count sum avg min max bool_and bool_or every string_agg array_agg json_agg jsonb_agg
    json_build_object jsonb_build_object jsonb_array_length jsonb_typeof
    lower upper length left right replace substr substring btrim concat concat_ws
    abs ceil ceiling floor round trunc power sqrt mod
    date_part date_trunc extract age now to_char timezone
    row_number rank dense_rank lag lead first_value last_value ntile
    percentile_cont percentile_disc stddev variance
""".split())
TYPES = frozenset("""
    numeric decimal float4 float8 real int2 int4 int8 integer bigint smallint
    text varchar bpchar bool boolean date time timestamp timestamptz interval uuid json jsonb
""".split())


def builtin(parts, allowed):
    names = [part.sval for part in parts]
    return bool(names) and names[:-1] in ([], ["pg_catalog"]) and names[-1] in allowed


class ReadQuery(Visitor):
    def visit(self, ancestors, node):
        if type(node).__name__.endswith("Stmt") and not isinstance(node, ast.SelectStmt):
            raise ValueError("查询中不能包含写入或管理语句")
        if isinstance(node, ast.SelectStmt) and (node.intoClause or node.lockingClause):
            raise ValueError("查询不能建表或锁定记录")
        if isinstance(node, ast.RangeVar):
            if node.catalogname or node.schemaname not in (None, "public") or node.relname.startswith("pg_"):
                raise ValueError("仅支持 public 业务表")
        if isinstance(node, ast.FuncCall) and not builtin(node.funcname, FUNCTIONS):
            raise ValueError("仅支持报表聚合、日期、文本、数字及窗口函数")
        if isinstance(node, ast.TypeName) and not builtin(node.names or (), TYPES):
            raise ValueError("查询类型转换不受支持")
        if isinstance(node, (ast.RangeFunction, ast.RangeTableSample, ast.ParamRef)):
            raise ValueError("不支持表函数、抽样或未绑定参数")


def validate_query(statement):
    if not statement or len(statement) > 16000 or "\x00" in statement:
        raise ValueError("请提供不超过 16000 字符的 SELECT")
    try:
        statements = parse_sql(statement)
    except ParseError as exc:
        raise ValueError("SQL 语法错误") from exc
    if len(statements) != 1 or not isinstance(statements[0].stmt, ast.SelectStmt):
        raise ValueError("只允许一条 SELECT 查询")
    ReadQuery()(statements[0].stmt)


def report(conn, statement, limit):
    validate_query(statement)
    # PostgreSQL named cursor bounds the returned row count even for a query without LIMIT.
    with conn.cursor(name="dsh_report") as cur:
        cur.execute(statement)
        names = [col.name for col in cur.description]
        if len(set(names)) != len(names):
            raise ValueError("查询列名重复，请用 AS 设置别名")
        rows = cur.fetchmany(limit + 1)
    return {"data": to_jsonable_python(rows[:limit]), "count": min(limit, len(rows)),
            "truncated": len(rows) > limit}


def authorize_mcp(request):
    token = os.getenv("DSH_MCP_TOKEN")
    if not token or not os.getenv("DSH_OPERATOR_PASSWORD"):
        return JSONResponse({"error": "DSH 独立凭据未配置"}, status_code=503)
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(value.encode(), token.encode()):
        return JSONResponse({"error": "需要 DSH 服务凭据"}, status_code=401,
                            headers={"WWW-Authenticate": "Bearer"})


def operator_connection(config, writing):
    password = os.getenv("DSH_OPERATOR_PASSWORD")
    if not password or password == config.get("password"):
        raise ValueError("请配置独立的 DSH 数据库密码")
    conn = psycopg.connect(**{**config, "user": "dsh_operator", "password": password,
                              "application_name": "dsh-mcp"})
    conn.read_only = not writing
    return conn


def verified_user(request, session_user):
    # A service credential never supplies an ERP user id, role or CSRF value in model arguments.
    cookie = request.cookies.get("delivery_session")
    if not cookie:
        return None
    user = session_user(cookie)
    csrf = request.headers.get("x-csrf-token", "")
    if (not user or user["must_change_password"] or user["role"] == "viewer"
            or not secrets.compare_digest(csrf.encode(), user["csrf_token"].encode())):
        raise ValueError("ERP 会话无效或无写入权限")
    return user


def require_fields(params, required, optional=()):
    if params.keys() - set(required) - set(optional) or set(required) - params.keys():
        raise ValueError("请核对操作参数，需要 " + "、".join(required))
    for key in ("values", "filters", "document"):
        if key in params and not isinstance(params[key], dict):
            raise ValueError(key + " 必须是对象")
    if "table" in params and not isinstance(params["table"], str):
        raise ValueError("请提供业务表名")


def register_database_tool(mcp, erp_config, table_rows, readable_tables, table_columns, query_rows, session_user):
    def perform(conn, operation, p, limit, confirmed, user):
        actor = "DSH/" + user["username"] if user else "DSH"
        table = p.get("table")
        identifier = None
        if operation == "list_tables":
            require_fields(p, ())
            return readable_tables(conn, "public")
        if operation == "describe_table":
            require_fields(p, ("table",))
            return {"columns": list(table_columns(conn, "public", table).values())}
        if operation == "query_table":
            require_fields(p, ("table",), ("filters", "offset"))
            offset = p.get("offset", 0)
            if type(offset) is not int or offset < 0:
                raise ValueError("offset 必须是非负整数")
            return query_rows(conn, table, p.get("filters"), limit, offset)

        if not confirmed:
            raise ValueError("写入前请向用户核对操作对象和内容，确认后传 confirm=true")
        conn.execute("SELECT set_config('app.actor', %s, true)", (actor,))
        if operation in ("product_category.create", "product_category.update"):
            if not user or user["role"] != "admin":
                raise ValueError("分类维护需要有效的 ERP 管理员会话和 CSRF 校验")
            if operation == "product_category.update":
                require_fields(p, CategoryForm.model_fields)
            body = CategoryForm.model_validate(p)
            create = operation == "product_category.create"
            if (body.category_id is None) != create or (body.version is None) != create:
                raise ValueError("新增请省略分类 ID 和版本，更新须同时提供二者")
            table = "product_categories"
            result = save_category(conn, body, user)
            identifier = result["category_id"]
        elif operation == "save_inventory_document":
            require_fields(p, ("document",), ("document_id", "version"))
            if {"document_id", "version"} & p["document"].keys() or ("document_id" in p) != ("version" in p):
                raise ValueError("编辑库存单据须在 document 外提供单据 ID 和版本")
            table = "inventory_documents"
            payload = p["document"].copy()
            if "document_id" in p:
                payload.update(document_id=p["document_id"], version=p["version"])
            result = save_inventory(conn, "documents", "PUT" if "document_id" in p else "POST", payload, actor)
            identifier = result["document_id"]
        elif operation == "post_inventory_document":
            require_fields(p, ("document_id", "version"), ("action_name", "reason"))
            table = "inventory_documents"
            body = DocumentAction(document_id=p["document_id"], version=p["version"],
                                  action=p.get("action_name", "post"), reason=p.get("reason", ""))
            result = act_inventory(conn, body, actor)
            operation = "inventory." + body.action
            identifier = body.document_id
        else:
            fields = {"insert_table_row": ("table", "values"),
                      "update_table_row": ("table", "filters", "values"),
                      "delete_table_row": ("table", "filters")}[operation]
            require_fields(p, fields)
            if table in ("inventory_documents", "product_categories"):
                raise ValueError("请使用库存单据或产品分类专用 action")
            rows = table_rows(conn, "public", table)
            if operation == "insert_table_row":
                result = rows.insert(p["values"])
            elif operation == "update_table_row":
                result = rows.update(p["filters"], p["values"])
            else:
                result = rows.delete(p["filters"])
            identifier = next((result.get(k) for k, col in rows.columns.items() if col["primary_key"]), None)
        conn.execute("""INSERT INTO public.dsh_operation_log (actor, action, target, affected_id)
                        VALUES (%s,%s,%s,%s)""", (actor, operation, table, str(identifier) if identifier else None))
        return to_jsonable_python(result)

    def preview(conn, name, fields):
        # A read-only snapshot. Never consume an automatic number or run business triggers.
        result = {"action": name, "params": fields}
        if name.startswith("product_category."):
            table = "product_categories"
            filters = {"category_id": fields.get("category_id")} if name.endswith("update") else None
        elif name in ("save_inventory_document", "post_inventory_document"):
            table = "inventory_documents"
            filters = {"document_id": fields["document_id"]} if "document_id" in fields else None
        else:
            table = fields.get("table")
            if not isinstance(table, str):
                raise ValueError("请提供业务表名")
            filters = fields.get("filters") if name != "insert_table_row" else None
            if name != "insert_table_row" and (not isinstance(filters, dict) or not filters):
                raise ValueError("修改或删除需要定位一行")
        result["target"] = table
        if filters:
            matches = query_rows(conn, table, filters, 2)["data"]
            result["match"] = ("未找到", "唯一匹配", "匹配多条")[len(matches)]
            if len(matches) == 1:
                result["current"] = matches[0]
        else:
            table_columns(conn, "public", table)
        return result

    def operations(action, params):
        if action != "batch":
            return [(action, params)]
        require_fields(params, ("operations",))
        items = params["operations"]
        if not isinstance(items, list) or not 1 <= len(items) <= 20:
            raise ValueError("批量操作须包含 1 至 20 项写入")
        result = []
        for item in items:
            if not isinstance(item, dict) or set(item) != {"action", "params"}:
                raise ValueError("批量操作每项须包含 action 和 params")
            name = item["action"]
            if name not in get_args(Action) or name in READ_ACTIONS or name == "batch" or not isinstance(item["params"], dict):
                raise ValueError("批量操作仅支持单项业务写入")
            result.append((name, item["params"]))
        return result

    @mcp.tool()
    def execute_database(ctx: Context, mode: Literal["query", "preview", "action"], sql: str | None = None,
                         action: Action | None = None, params: dict | None = None,
                         limit: int = 100, confirm: StrictBool = False) -> dict[str, Any]:
        """DSH 唯一数据库工具。query 传单条 public 只读 SELECT（支持多表、CTE、聚合），limit 1–500。
        action 的 params：list_tables {}，describe_table {table}，query_table {table,filters?,offset?}。
        写入必须先向用户确认并传 confirm=true。insert_table_row {table,values}，update_table_row
        {table,filters,values}，delete_table_row {table,filters}，更新和删除须精确匹配一条。
        save_inventory_document {document,document_id?,version?}，post_inventory_document
        {document_id,version,action_name?:post/reverse/delete,reason?}。product_category.create
        {name,reason,...}，product_category.update 传完整分类表单含 category_id、version 和 reason，
        需客户端附带管理员会话及 CSRF。batch {operations:[{action,params},...]} 最多 20 项写入，失败整批回滚。
        preview 使用相同的 action 和 params，展示拟提交内容，不执行写入。禁止传递密码、令牌、身份或系统生成编号。"""
        if not 1 <= limit <= 500:
            raise ValueError("limit 范围为 1 至 500")
        if mode == "query":
            if action or params is not None or confirm:
                raise ValueError("query 只接受 sql 与 limit")
        elif not action or sql is not None:
            raise ValueError("action 模式须指定操作且不能传 SQL")
        items = operations(action, params or {})
        if mode == "preview":
            if confirm or action in READ_ACTIONS:
                raise ValueError("预览仅接受尚未确认的写入操作")
        writing = mode == "action" and action not in READ_ACTIONS
        try:
            user = verified_user(ctx.request_context.request, session_user) if writing else None
            with operator_connection(erp_config(), writing) as conn:
                conn.execute("SET LOCAL statement_timeout = '8s'")
                conn.execute("SET LOCAL lock_timeout = '2s'")
                if mode == "query":
                    conn.execute("SET LOCAL search_path = pg_catalog, public")
                    result = report(conn, sql, limit)
                elif mode == "preview":
                    result = {"executed": False, "operations": [preview(conn, name, fields) for name, fields in items]}
                else:
                    results = [perform(conn, name, fields, limit, confirm, user) for name, fields in items]
                    result = {"results": results, "count": len(results)} if action == "batch" else results[0]
                if len(json.dumps(result, ensure_ascii=False).encode()) > 1_000_000:
                    raise ValueError("结果过大，请缩小范围或减少返回字段")
                return result
        except ValidationError as exc:
            raise ValueError("字段无效：" + ".".join(map(str, exc.errors()[0]["loc"]))) from exc
        except psycopg.errors.CheckViolation as exc:
            raise ValueError(exc.diag.message_primary or "违反业务规则") from exc
        except psycopg.errors.InsufficientPrivilege as exc:
            raise ValueError("DSH 无此权限，请使用授权业务操作") from exc
        except psycopg.Error as exc:
            logger.warning("DSH database operation failed: %s (%s)", action or mode, exc.sqlstate)
            raise ValueError("数据库操作未完成，请检查字段、引用、权限及超时情况") from exc
