# DSH 统一数据库工具（033，空库安装）

本版从空数据卷初始化。没有将旧数据库升级至本版的脚本。新卷不会带入旧用户、产品、订单与库存。不要对旧库单独执行 033，也不要将新版本直接接到旧卷。原卷可保留作回退，回退时须同时恢复原版服务与配置。

## 安装

先同步 [共享启动脚本与依赖清单](mcp-runtime.md)，在服务器项目根目录执行。已有部署先停止原业务写入，确认 PostgreSQL 容器归属和挂载卷。检查 `db-server/.env` 中的 `POSTGRES_USER=postgres`、`POSTGRES_DB=delivery_db` 以及 `db-mcp/.env` 中的 `DB_USER=mcp_writer`，本版不使用旧 .env 中的数据库密码。清理旧的 `POSTGRES_VOLUME_NAME` 覆盖值，或将其设置为新的空卷名并同步调整下方创建命令。共享网络按[网络说明](network-renaming.md)准备。

```bash
python3 db-server/prepare_dsh.py
sudo docker volume create industrial-postgres-033
sudo docker compose -f db-server/compose.yaml up -d --wait
sudo docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait --wait-timeout 600
sudo docker exec -it db-mcp python server.py --manage-user create --username admin
sudo docker exec -it db-mcp python server.py --manage-user grant-admin --username admin
```

仅首次建库需要创建管理员，首次登录按提示修改密码。已有同名卷时 `docker volume create` 会复用它，换用未使用的卷名才能重新初始化。Compose 启动成功后核实角色和审计表。

```bash
sudo docker exec -i postgres psql -X -U postgres -d delivery_db -v ON_ERROR_STOP=1 <<'SQL'
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole
FROM pg_roles WHERE rolcanlogin ORDER BY rolname;
SELECT to_regclass('public.dsh_operation_log');
SQL
```

初始化脚本生成四份不入库的文件，重复执行保留现有值。上传源码时不要把本机的凭据文件覆盖到其他环境。旧版密码曾保存在仓库中，仍在使用这些密码的其他系统也应更换。保留服务器文件并限制读取权限。已建库后如果要更换数据库密码，需要先同步修改数据库角色凭据。

| 文件 | 用途 |
|---|---|
| `db-server/.env.admin` | `POSTGRES_PASSWORD` 仅注入 postgres 容器 |
| `db-server/.env.writer` | `DB_PASSWORD` 由 PostgreSQL 初始化和 ERP 后端共同使用 |
| `db-server/.env.dsh` | `DSH_OPERATOR_PASSWORD` 由 PostgreSQL 初始化和 db-mcp 连接共同使用，不放入 DSH 客户端 |
| `db-mcp/.env.dsh` | `DSH_MCP_TOKEN` 用于 MCP 服务认证，独立于通用 HTTP 接口令牌 |

在 DSH 的 MCP 连接配置中使用 Streamable HTTP 地址 `http://db-mcp:8000/mcp`，通过受保护的请求头配置 `Authorization: Bearer <DSH_MCP_TOKEN 的值>`。重新连接刷新工具列表，只应看到 `execute_database`。不要在提示词、工具参数、截图或仓库中保存令牌。未配置服务凭据返回 503，令牌不匹配返回 401。完整连接只提供给授权操作人员，服务令牌持有者可以独立执行普通业务写入。若客户端无法设置请求头，须先配置可信网关转发。

## 权限与调用

- `postgres` 负责运维。ERP HTTP 服务继续使用 `mcp_writer`。MCP 工具业务连接固定使用 `dsh_operator`，默认只读，业务写入单独开启事务，连接失败不给予备用账号。
- MCP 使用独立服务身份。ERP 只读账号不能通过已携带该账号会话的请求写入。仅服务令牌不代表某个 ERP 用户。产品分类维护还要求受信调用端传递有效的 ERP 管理员会话 Cookie 和对应的 `X-CSRF-Token`。后端复用 ERP 会话检查及分类保存函数。未接通会话委派时通过 ERP 页面维护，禁止把用户凭据交给模型。
- 业务操作受表授权、表单校验和触发器约束。禁止直接写分类表、库存单据，不能通过查询执行任意写入、建表或管理角色。身份、权限和组织管理继续使用 ERP 管理界面。
- 每次成功写入在同一事务追加 `public.dsh_operation_log`，记录角色、操作人、动作、对象及可用的主键。该表由运维人员查询。批量失败时整批业务数据与成功日志一起回滚。数据库序列允许跳号。
- `mode=query` 仅接受单条 SELECT。允许 public 业务表、联表、只读 CTE、常用聚合和窗口函数。默认 100 行，最多 500 行，查询文本上限 16000 字符，单条语句超时 8 秒，锁等待 2 秒，结果上限 1 MB。重复列名请设置别名。
- `mode=preview` 使用写入的 action 和 params，返回拟提交内容及可定位的当前记录。它不锁定数据，也不预测业务校验结果。先向用户展示影响，再由客户端确认并以 `mode=action` 和 `confirm=true` 提交。布尔参数只表达调用方确认，不能独立证明真人审批。

| action | params |
|---|---|
| list_tables / describe_table | `{}` / `{"table":"customers"}` |
| query_table | table、可选 filters 和 offset，limit 放在顶层 |
| insert_table_row | table、values，省略系统编号 |
| update_table_row / delete_table_row | table、唯一定位的 filters，更新还需 values |
| save_inventory_document | document，编辑还需 document_id 与 version |
| post_inventory_document | document_id、version、action_name（post / reverse / delete）、reason |
| product_category.create | name、reason，可传 parent_id、attribute_schema 等分类表单字段 |
| product_category.update | 完整分类表单，含 category_id、version、reason，省略只读编号 |
| batch | operations 数组，每项为 action 与 params，1–20 项写入，不嵌套 |

示例为同一个工具的参数。最后一个示例仅预览。

```json
{"mode":"query","sql":"SELECT c.name, count(p.product_id) AS products FROM product_categories c LEFT JOIN products p USING (category_id) GROUP BY c.category_id, c.name ORDER BY products DESC","limit":20}
```

```json
{"mode":"action","action":"describe_table","params":{"table":"product_categories"}}
```

```json
{"mode":"preview","action":"product_category.create","params":{"name":"铸造件","reason":"建立产品分类","applicable_scopes":["product"]}}
```
