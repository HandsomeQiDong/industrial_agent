
delivery-ai/
├── dsh/                  # 智能体服务
├── data-service/         # PostgreSQL 数据库
├── mcp-service/          # Python 后端开发
├── storage/              # 企业业务文件
└── frontend-service/     # Node.js 前端开发

## 通用数据库服务

`mcp-service/server.py` 是单文件服务入口，向 DSH 提供 MCP 工具，也向应用提供按 schema 和表名调用的 HTTP 接口。原订单、驾驶舱和事件中心沿用原有地址及认证方式。

`list_tables` 列出当前数据库角色可读的业务表，`describe_table` 查看字段。各工具的 `schema` 默认是 `public`，可显式指定其他业务 schema。现有订单专用工具仍可使用。

| MCP 工具 | 参数示例 |
| --- | --- |
| `query_table` | `{"table":"orders","filters":{"status":"生产中"},"limit":20,"offset":0}` |
| `insert_table_row` | `{"table":"orders","values":{"order_id":"SO-NEW","customer":"客户名称","product":"球阀","quantity":1,"due_date":"2027-01-31"}}` |
| `update_table_row` | `{"table":"orders","filters":{"order_id":"SO-NEW"},"values":{"unit_price":"125.5000"}}` |
| `delete_table_row` | `{"table":"orders","filters":{"order_id":"SO-NEW"},"confirm":true}` |

查询每次返回 1–500 条以内的数据（默认上限 100），支持多个字段同时精确匹配。更新和删除按条件定位单条记录，多个条件可用于复合主键；多个匹配时不提交修改。插入时省略的字段由 PostgreSQL 应用默认值。JSONB 字段可以直接传 JSON 对象。

操作使用 `python-dev` 已配置的数据库角色，受 PostgreSQL 授权、外键、生成列及其他约束限制。已有数据库执行 `data-service/migrations/003_database_service_crud.sql` 后，`mcp_writer` 对订单、生产事件和事件附件均可增删改查。其他业务表在授予该角色相应权限后即可调用。

### 通用 HTTP 接口

容器内部地址为 `http://python-dev:8000/api/database/{schema}/{table}`。在后端配置独立的 `DATABASE_API_TOKEN` 后，每个请求使用 `Authorization: Bearer <token>`。带请求体的操作使用 `Content-Type: application/json`。DSH 通过现有 MCP 连接调用工具。

| 方法 | 对 `/api/database/public/orders` 的操作 |
| --- | --- |
| GET | 查询。可选参数 `filters` 为 URL 编码的 JSON 对象，另可传 `limit` 和 `offset`。 |
| POST | 新增。请求体为 `{"values":{"order_id":"SO-NEW","customer":"客户名称","product":"球阀","quantity":1,"due_date":"2027-01-31"}}`。 |
| PATCH | 修改。请求体为 `{"filters":{"order_id":"SO-NEW"},"values":{"quantity":2}}`。 |
| DELETE | 删除。请求体为 `{"filters":{"order_id":"SO-NEW"},"confirm":true}`。 |
