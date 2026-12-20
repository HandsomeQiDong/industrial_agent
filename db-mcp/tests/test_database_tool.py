"""Real MCP transport, independent roles and transactions on the migrated local test database."""
import json
import os
from uuid import uuid4

import pytest
from test_business_integrity import TODAY, read
from test_product_master import administrator
from test_inventory import stock, balance
from test_user_management import create, session

pytestmark = pytest.mark.skipif(not os.environ.get("DSH_OPERATOR_PASSWORD"),
                                reason="DSH_OPERATOR_PASSWORD for the isolated test role required")


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setenv("DSH_MCP_TOKEN", "test-service-only")


def rpc(http, method, params=None):
    response = http.post("/mcp", headers={"Host": "db-mcp:8000",
        "Accept": "application/json, text/event-stream", "Authorization": "Bearer test-service-only"},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    assert response.status_code == 200, response.text
    if response.headers["content-type"].startswith("text/event-stream"):
        return json.loads(next(line[5:] for line in response.text.splitlines() if line.startswith("data:")))["result"]
    return response.json()["result"]


def run(http, expected_error=False, **args):
    result = rpc(http, "tools/call", {"name": "execute_database", "arguments": args})
    assert result.get("isError", False) == expected_error, result
    if not expected_error:
        return result["structuredContent"]


def action(http, name, params, confirm=False, error=False):
    return run(http, error, mode="action", action=name, params=params, confirm=confirm)


def test_mcp_identity_and_catalog(http, service, monkeypatch):
    assert http.post("/mcp").status_code == 401
    assert http.post("/mcp/", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert [tool["name"] for tool in rpc(http, "tools/list")["tools"]] == ["execute_database"]
    assert read("SELECT current_user AS role")[0]["role"] == "mcp_writer"
    role = read("""SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
                   has_table_privilege(rolname,'auth.users','SELECT') AS users,
                   has_table_privilege(rolname,'public.product_categories','INSERT') AS categories,
                   has_table_privilege(rolname,'public.dsh_operation_log','DELETE') AS audit,
                   has_schema_privilege(rolname,'public','CREATE') AS ddl
                   FROM pg_roles WHERE rolname='dsh_operator'""")[0]
    assert not any(role.values())
    assert run(http, mode="query", sql="SELECT current_user AS role")["data"] == [{"role": "dsh_operator"}]
    tables = action(http, "list_tables", {})["tables"]
    assert "customers" in tables and "users" not in tables and "dsh_operation_log" not in tables
    fields = action(http, "describe_table", {"table": "product_categories"})["columns"]
    assert next(f for f in fields if f["name"] == "category_code")["system_generated"]
    monkeypatch.delenv("DSH_OPERATOR_PASSWORD")
    assert http.post("/mcp").status_code == 503
    assert read("SELECT current_user AS role")[0]["role"] == "mcp_writer"
    role = read("""SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
                   has_table_privilege(rolname,'auth.users','SELECT') AS users,
                   has_table_privilege(rolname,'public.product_categories','INSERT') AS categories,
                   has_table_privilege(rolname,'public.dsh_operation_log','DELETE') AS audit,
                   has_schema_privilege(rolname,'public','CREATE') AS ddl
                   FROM pg_roles WHERE rolname='dsh_operator'""")[0]
    assert not any(role.values())


def test_mcp_sql(http):
    report = run(http, mode="query", limit=1, sql="""
        WITH counts AS (
            SELECT c.category_id, count(p.product_id) AS n FROM public.product_categories c
            LEFT JOIN products p USING (category_id) GROUP BY c.category_id
        ) SELECT n, row_number() OVER (ORDER BY n) AS position FROM counts ORDER BY n;
    """)
    assert report["count"] == 1 and report["truncated"]
    assert run(http, mode="query", sql="SELECT '文本;保留' AS value;")["data"][0]["value"] == "文本;保留"


@pytest.mark.parametrize("statement", [
    "DELETE FROM customers", "SELECT 1; SELECT 2", "SELECT * FROM auth.users",
    "WITH x AS (DELETE FROM customers RETURNING *) SELECT * FROM x",
    "SELECT * FROM pg_roles", "SELECT * FROM public.products FOR UPDATE",
    "SELECT set_config('app.actor','bad',true)", "SELECT 1 INTO x", "SELECT pg_sleep(1)",
])
def test_mcp_rejects_non_report_sql(http, statement):
    run(http, True, mode="query", sql=statement)


def test_mcp_customer_crud(http):
    http.cookies.clear()
    name = "DSH测试-" + uuid4().hex
    args = {"table":"customers", "values":{"customer_name": name}}
    action(http, "insert_table_row", args, error=True)
    assert not read("SELECT 1 FROM customers WHERE customer_name=%s", (name,))
    customer = action(http, "insert_table_row", args, True)
    target = {"table":"customers", "filters":{"customer_id": customer["customer_id"]}}
    action(http, "update_table_row", {**target, "values":{"customer_name": name + "A"}}, True)
    assert action(http, "query_table", target)["data"][0]["customer_name"] == name + "A"
    preview = run(http, mode="preview", action="delete_table_row", params=target)
    assert preview["operations"][0]["current"]["customer_name"] == name + "A"
    action(http, "delete_table_row", target, error=True)
    action(http, "delete_table_row", target, True)
    assert action(http, "query_table", target)["count"] == 0
    action(http, "insert_table_row", {"table":"product_categories", "values":{"name":"test"}}, True, True)


def test_mcp_category(administrator):
    params = {"name":"铸造件-" + uuid4().hex, "reason":"通过管理员授权建立分类"}
    result = action(administrator, "product_category.create", params, True)
    row = read("SELECT category_code, version FROM product_categories WHERE category_id=%s",
               (result["category_id"],))[0]
    assert row["category_code"]
    params.update(result, version=str(row["version"]), description="适用于铸造类产品", parent_id=None,
                  sort_order=0, is_active=True, is_selectable=None, model_required=True, template_ids=[],
                  applicable_scopes=["product"], attribute_schema=[])
    action(administrator, "product_category.update", params, True)
    action(administrator, "product_category.update", params, True, True)


def test_mcp_category_needs_admin(client, service):
    params = {"name":"无权限-" + uuid4().hex, "reason":"权限测试"}
    action(client, "product_category.create", params, True, True)
    session(client, service, create(service, "viewer"))
    action(client, "insert_table_row", {"table":"customers","values":{"customer_name":params["name"]}}, True, True)
    client.cookies.clear()
    action(client, "product_category.create", params, True, True)
    assert not read("SELECT 1 FROM product_categories WHERE name=%s", (params["name"],))


def test_mcp_inventory(client, stock):
    line = {"item_id":stock["item"]["item_id"], "rack_id":stock["rack"]["rack_id"],
            "batch_id":stock["batch"]["batch_id"], "quantity":"2"}
    body = {"kind":"期初入库", "business_date":TODAY.isoformat(), "lines":[line]}
    draft = action(client, "save_inventory_document", {"document":body}, True)
    key = {"document_id":draft["document_id"], "version":draft["version"]}
    posted = action(client, "post_inventory_document", key, True)
    assert balance(stock) == 2
    action(client, "post_inventory_document", key, True, True)
    action(client, "post_inventory_document", dict(key, version=posted["version"],
            action_name="reverse", reason="测试冲销"), True)
    assert balance(stock) == 0


def test_batch_is_atomic(http):
    http.cookies.clear()
    name = "批量回滚-" + uuid4().hex
    first = {"action":"insert_table_row", "params":{"table":"customers", "values":{"customer_name":name}}}
    missing = {"action":"delete_table_row", "params":{"table":"customers", "filters":{"customer_id":str(uuid4())}}}
    batch = {"operations":[first, missing]}
    preview = run(http, mode="preview", action="batch", params=batch)
    assert not preview["executed"] and preview["operations"][0]["target"] == "customers"
    assert preview["operations"][1]["match"] == "未找到"
    assert not read("SELECT 1 FROM customers WHERE customer_name=%s", (name,))
    action(http, "batch", batch, True, True)
    assert not read("SELECT 1 FROM customers WHERE customer_name=%s", (name,))
    second = {"action":"insert_table_row", "params":{"table":"customers", "values":{"customer_name":name+"B"}}}
    result = action(http, "batch", {"operations":[first, second]}, True)
    assert result["count"] == 2
    assert len(read("SELECT 1 FROM customers WHERE customer_name IN (%s,%s)", (name, name+"B"))) == 2
    action(http, "batch", {"operations":[first] * 21}, True, True)
