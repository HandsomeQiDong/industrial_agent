# MCP 服务 Python 脚本说明

本目录是平台的 Python 后端，同时向智能体提供 MCP 数据库工具，向前端提供 HTTP 业务接口。常驻服务由 `server.py` 启动，其余业务模块在同一进程中注册接口。

本版 DSH 仅提供 `execute_database`。首次部署需准备服务令牌及独立数据库密码，详见[部署与调用说明](../docs/dsh-database.md)。

## 1. 先了解如何运行

| 使用场景 | 入口 | 行为 |
|---|---|---|
| 启动后端服务 | `python server.py` | 启动 MCP 和 HTTP 服务，进程内监听 `0.0.0.0:8000` |
| 运维维护登录账号 | `python server.py --manage-user <操作> --username '<账号>'` | 执行账号维护后退出，不启动常驻服务 |
| 发布产品更新或业务通知 | `python notifications.py releases/<通知文件>.json` | 读取 JSON，将通知写入数据库后退出 |
| 运行业务回归 | `python -m pytest db-mcp/tests` | 通过 pytest 调用测试脚本，需要独立测试数据库 |
| 使用产品、库存、组织等模块 | 由 `server.py` 导入对应模块 | 模块通常提供模型、业务函数和 `register_*_routes()`，不需要逐个启动 |

`compose.yaml` 中的 `db-mcp` 容器会自动执行 `python server.py`，工作目录是 `/workspace`。8000 是后端进程端口，当前 Compose 没有将它单独映射到宿主机，前端通过代理访问业务接口。

服务读取本目录 `.env` 和进程环境变量。主要配置如下，本文不记录真实密码或令牌。

| 配置项 | 用途 | 源码默认值 |
|---|---|---|
| `DB_HOST` | PostgreSQL 主机 | `postgres` |
| `DB_PORT` | PostgreSQL 端口 | `5432` |
| `DB_NAME` | 业务数据库名称 | `delivery_db` |
| `DB_USER` | 数据库连接账号 | `mcp_writer` |
| `DB_PASSWORD` | ERP 连接密码 | 由 db-server/.env.writer 注入 |
| `DSH_OPERATOR_PASSWORD` | 仅供 MCP 工具连接 dsh_operator | 由 db-server/.env.dsh 注入 |
| `DSH_MCP_TOKEN` | MCP 独立 Bearer 令牌 | 由 db-mcp/.env.dsh 注入 |
| `DATABASE_API_TOKEN` | 通用数据库 HTTP 接口的调用令牌 | 未配置时该接口不可用 |
| `AUTH_COOKIE_SECURE` | 是否只通过 HTTPS 发送登录 Cookie | `false` |

## 2. 每个业务脚本的作用

| 脚本 | 主要职责 | 主要接口或入口 |
|---|---|---|
| [database_tool.py](database_tool.py) | DSH 认证、SQL 语法检查、事务、业务动作及审计 | `execute_database` |
| [server.py](server.py) | 服务总入口。创建 FastMCP 应用，通过 Starlette 中间件处理登录会话、CSRF 和只读角色限制，使用 Uvicorn 启动服务。提供数据库连接、通用列表查询、CSV 公共处理和 MCP 表结构及增删改查工具。客户、报价、原订单明细、订单跟进与节点、生产事件和附件索引接口目前也在此文件中。负责注册其他业务模块。 | 登录 `/api/auth/*`；通用数据库 `/api/database/{schema}/{table}`；客户 `/api/customers`；报价 `/api/quotations`；原订单与跟进 `/api/orders*`；生产事件 `/api/production-events*`、`/api/production-event-files*`；账号维护 CLI |
| [products.py](products.py) | 产品主档、分类树、参数模板和制造专项模板管理。处理属性类型、模板组合预览、版本、分类调整、重复检查、批量新增或编辑、CSV 导出及跨业务引用查询。产品的销售、采购、制造、库存用途由同一主档管理。 | `/api/products`、`/api/products/options`、`/api/products/template-preview`、`/api/products/categories`、`/api/products/templates`、`/api/products/reclassify`、`/api/products/batch`、`/api/products/workspace`、`/api/products/export` |
| [casting_workspace.py](casting_workspace.py) | 为管理员提供分类级阀门铸件简洁参数选择，核对配置版本和当前管理员会话，保留旧产品模板及原有必填规则。新建或明确升级模板的产品使用精简字段。 | `/api/products/casting-profile` |
| [product_bom.py](product_bom.py) | 产品 BOM 文档与版本生命周期管理。校验母件及物料结构，处理审核、启用、修订和订单绑定，提供多层 BOM 展开、损耗、数量取整和用料汇总。库存建议领料也会调用其中的 `expand_bom()`。 | `/api/boms`、`/api/boms/workspace`、`/api/boms/orders` |
| [sales_orders.py](sales_orders.py) | 管理一张销售订单的表头和多条产品明细，处理金额、税率、折扣、运费、版本冲突及整单保存。保留原 `orders` 明细 ID，供生产和库存继续引用，并兼容历史单据的商务口径。 | `/api/sales-orders` |
| [production_plan.py](production_plan.py) | 将销售订单明细转为生产计划，提供计划新增、编辑、确认、撤销、取消和关闭等操作。核对计划数量占用、负责人、订单状态、BOM 版本及有效期，提供计划用料展开。 | `/api/production-plans`、`/api/production-plans/options`、`/api/production-plans/materials` |
| [production_execution.py](production_execution.py) | 执行生产计划，维护生产工单、下达、开工、暂停、恢复、完工、取消和重开更正。保存分次报工、合格数量、报废数量、工时及冲销记录，读取工单执行进度和相关事件。 | `/api/work-orders`、`/api/work-orders/reports` |
| [inventory.py](inventory.py) | 管理库存物料扩展、货架、批次、余额、流水和库存单据。处理领料、退料、生产入库、采购入库、销售出库、货架移位、盘点、过账和冲销。提供 BOM 建议领料、采购在途与缺口核对、投入产出批次追溯、附件及 CSV 导出。 | `/api/inventory/{资源}`，资源包括 `items`、`racks`、`batches`、`documents`、`balances`、`ledger`；另有 `/api/inventory/requirements`、`/api/inventory/workspace`、`/api/inventory/attachments`、`/api/inventory/export` |
| [fulfillment.py](fulfillment.py) | 衔接生产完成后的检验、入库和交付，并承载采购、技术资料及成本功能。包括检验与复检、产品检验策略、工单放行和入库进度、物流与签收、采购订单、版本化图纸及工艺文件、技术附件下载、工单技术版本引用、实际用料读取和成本核算快照。 | `/api/fulfillment/inspections`、`shipments`、`purchases`、`technical`、`costs`；辅助接口包括同前缀下的 `policy`、`progress`、`history`、`technical-file`、`work-documents`、`cost-inputs` |
| [organization.py](organization.py) | 离散制造组织和人员管理。提供公司、部门、车间、班组目录，员工、可选登录账号、岗位、任职与兼岗、成本中心和资源归属。管理业务责任分配及其历史快照，提供组织模板预览与幂等创建、岗位授权开关、组织变更记录和成本中心汇总。 | `/api/organization/{资源}`，资源包括 `units`、`employees`、`positions`、`memberships`、`centers`、`resources`、`responsibilities`；另有同前缀下的 `options`、`template`、`policy`、`history`、`center-costs` |
| [equipment_registry.py](equipment_registry.py) | 通用离散制造设备台账。维护设备分类、分类参数、生产位置、能力和档案，处理设备状态、归属调拨、维护履历和关联业务，提供 CSV 导入预览、提交和导出。保留专业阀门诊断资产的独立身份。 | `/api/equipment`、`/api/equipment/options`、`/api/equipment/workspace`、`/api/equipment/references`、`/api/equipment/import`、`/api/equipment/export` |
| [user_management.py](user_management.py) | 登录账号生命周期和管理权限。管理账号创建、姓名及角色修改、启停、密码重置、首次改密、登录会话撤销和账号审计，提供排队操作时重新核验管理员身份等公共函数。员工档案由 `organization.py` 管理。 | `/api/users`、`/api/users/audit`、`/api/auth/password` |
| [system_settings.py](system_settings.py) | 企业展示配置和个人工作台偏好。处理公司及平台展示信息、Logo 校验与输出、主题及导航等账号偏好、默认页面、DSH 地址、配置版本冲突和审计。DSH 地址配置用于前端连接设置，不会启动或部署 DSH 容器。 | `/api/settings`、`/api/settings/dsh`、`/api/settings/audit`、`/api/settings/rules`、`/api/branding`、`/api/branding/logo`、`/api/preferences` |
| [base_data.py](base_data.py) | 币种与计量单位基础目录。普通业务账号读取选项，管理员维护名称、符号、小数位、默认值和启用状态，并进行版本检查与审计。产品、报价和订单复用这些配置。 | `/api/base-data` |
| [number_reservations.py](number_reservations.py) | 新建前预留正式业务编号。编号令牌绑定账号和业务类型，保存时由数据库原子消费，取消或失败可按规则重开。通过 `ContextVar` 把请求的编号信息传给数据库连接，供 `server.py` 的中间件和写入流程使用。 | `POST /api/number-reservations` |
| [notifications.py](notifications.py) | 账号通知收件箱、未读统计、分页及已读状态。提供通知发布函数和命令行入口，读取 `releases/` JSON 生成产品更新或指定账号通知，固定通知 ID 用于避免重复发布和覆盖历史内容。 | `/api/notifications`、`/api/notifications/read`；`python notifications.py <JSON文件>` |

表中的接口列用于定位代码，未列出全部 HTTP 方法和字段。`inventory.py`、`fulfillment.py` 和 `organization.py` 的部分接口通过资源配置循环注册，因此不能只搜索固定字符串形式的路由装饰器。

## 3. 模块之间如何配合

```mermaid
flowchart TD
    frontend[前端业务页面] -->|HTTP| entry[server.py]
    agent[智能体] -->|MCP| tool[execute_database]
    tool -->|dsh_operator| database
    entry --> modules[产品、订单、生产、库存、质量、组织等模块]
    modules --> database[(PostgreSQL)]
    entry -->|mcp_writer| database
    migrations[db-server/migrations 中的 SQL] --> database
    release[notifications.py 通知命令] --> database
```

业务模块通过 `register_*_routes()` 接收服务实例、数据库连接函数以及需要的列表、筛选或导出公共函数。它们复用 `server.py` 的基础能力，同一服务进程即可提供全部已注册接口。

几个容易混淆的职责如下。

- **销售订单表头与执行明细**。`sales_orders.py` 提供整单接口，`server.py` 仍保留原订单明细、跟进和节点接口。生产计划与库存引用稳定的订单明细 ID。
- **生产计划与生产执行**。`production_plan.py` 决定计划生产多少，`production_execution.py` 记录实际工单、报工和更正。
- **报工、检验和入库**。报工在 `production_execution.py`，检验放行在 `fulfillment.py`，实物库存变化在 `inventory.py`。三者有各自的数量和状态。
- **员工与登录账号**。`organization.py` 保存员工和任职，`user_management.py` 保存系统账号及登录权限。员工可以没有账号。
- **组织职责与生产位置**。行政组织在 `organization.py`，设备位置目录在 `equipment_registry.py`。资源归属通过 ID 显式关联，原部门文字不会自动变成组织档案。
- **展示配置与业务规则**。`system_settings.py` 管理展示和偏好，产品检验策略在 `fulfillment.py`，岗位授权策略在 `organization.py`。

多项关键业务规则还由 SQL 约束、触发器或函数执行，包括库存过账、正式单据保护、报工数量、检验放行和组织操作权限。修改这些规则时，需要同时检查对应 Python 模块和 `../db-server/migrations/`，仅修改页面或请求模型可能无法改变最终写入结果。

## 4. 每个测试脚本的作用

测试通过 pytest 加载，不随 `python server.py` 自动运行。以下覆盖 `tests/` 中全部 Python 文件。

| 测试脚本 | 验证内容 |
|---|---|
| [tests/conftest.py](tests/conftest.py) | 公共测试夹具，共用应用生命周期及 HTTP 客户端，为用例建立客户、登录账号、会话和 CSRF 请求头。 |
| [tests/test_business_integrity.py](tests/test_business_integrity.py) | 建立隔离测试数据库连接和服务实例，验证订单、客户、报价生命周期、转单、快照、HTTP/MCP/SQL 共同约束、认证及事务回滚。其他测试也导入其公共辅助函数。 |
| [tests/test_business_numbers.py](tests/test_business_numbers.py) | 验证业务编号自动生成、不可手填及修改、并发唯一性和报价修订沿用编号。 |
| [tests/test_casting_workspace.py](tests/test_casting_workspace.py) | 验证铸件简洁参数、旧产品快照、显式升级后的参数暂存、必填依赖保留、版本冲突、停用恢复和管理员权限。 |
| [tests/test_customer_export.py](tests/test_customer_export.py) | 验证客户列表与导出筛选一致、跨页全量 CSV、中文与公式转义、列级筛选、登录权限和数据库失败时的错误响应。 |
| [tests/test_dsh_settings.py](tests/test_dsh_settings.py) | 验证 DSH 地址保存、格式校验、管理员权限、CSRF、版本冲突、审计和排队请求的身份复核。 |
| [tests/test_equipment_registry.py](tests/test_equipment_registry.py) | 验证设备档案、状态生命周期、位置与设备层级、调拨、维护阻断、参数快照、角色权限、批量导入回滚、并发修改及导出。 |
| [tests/test_fulfillment.py](tests/test_fulfillment.py) | 验证强制检验和提示模式、首检与复检数量、并发确认、入库及冲销保护、物流签收、签收差异和策略权限。 |
| [tests/test_inventory.py](tests/test_inventory.py) | 验证物料、货架、批次、库存过账、禁止负库存、移位与盘点、并发出库、领退料限额、批次追溯、销售出库限额、附件、导出和报工冲销保护。 |
| [tests/test_notifications.py](tests/test_notifications.py) | 验证通知按账号隔离、未读统计、已读操作、分页、定时可见性、发布幂等、事务回滚及认证。 |
| [tests/test_number_reservations.py](tests/test_number_reservations.py) | 验证各类编号预留、账号与类型绑定、草稿重开、并发分配、令牌只能消费一次和保存失败时的编号一致性。 |
| [tests/test_organization.py](tests/test_organization.py) | 验证组织模板、循环和版本冲突、无账号员工、兼岗日期、责任快照、岗位操作范围、离职撤权、资源保护及成本中心归集。 |
| [tests/test_product_bom.py](tests/test_product_bom.py) | 验证多层 BOM 展开、损耗及取整、单位分离、结构校验、版本冲突、生命周期、有效期和订单绑定。 |
| [tests/test_product_classification.py](tests/test_product_classification.py) | 验证分类树、待分类产品、祖先停用、组合模板、参数暂存和恢复、历史快照及整批分类调整的原子性。 |
| [tests/test_product_column_filters.py](tests/test_product_column_filters.py) | 验证产品列级筛选、组合条件、选中详情保留、列表与 CSV 条件一致和跨页导出。 |
| [tests/test_product_master.py](tests/test_product_master.py) | 验证分类模板、类型化参数、模板冻结及升级、产品与库存身份、业务用途、属性搜索、条件必填及数值条件比较。 |
| [tests/test_product_workspace.py](tests/test_product_workspace.py) | 验证产品批量导入预览与提交、重复保护、批量编辑字段及失败回滚。 |
| [tests/test_production_execution.py](tests/test_production_execution.py) | 验证分次报工、报废补产、取消释放、更正冲销、计划保护、事件与通知、个人待办及并发下达和报工限额。 |
| [tests/test_production_plans.py](tests/test_production_plans.py) | 验证计划拆单及数量占用、确认与撤销、日期和 BOM 匹配、关闭保护、幂等、负责人状态及并发超量拦截。 |
| [tests/test_products.py](tests/test_products.py) | 验证产品建档、编号、版本和审计、重复检查、规格身份及引用保护、历史报价/BOM 快照、停用、导出、权限和并发规格修改。 |
| [tests/test_purchase_flow.py](tests/test_purchase_flow.py) | 验证采购确认、分批收货、累计数量限制、已收货订单的取消保护，以及入库冲销后的取消。 |
| [tests/test_quotation_base_data.py](tests/test_quotation_base_data.py) | 验证币种与单位配置、默认值、权限、外币报价及转单限制、停用选项的历史保留和整单明细替换回滚。 |
| [tests/test_quotation_customer_sync.py](tests/test_quotation_customer_sync.py) | 验证已有报价读取客户当前资料，同时保留成交技术和单据快照。 |
| [tests/test_sales_order_documents.py](tests/test_sales_order_documents.py) | 验证多产品订单表头及明细、报价整单转单、防重复、金额与快照、版本冲突、历史兼容、状态汇总及生产引用。 |
| [tests/test_system_settings.py](tests/test_system_settings.py) | 验证公开品牌最小信息、Logo、企业配置审计与版本、个人偏好隔离、并发保存、首次改密和管理员权限。 |
| [tests/test_technical_costs.py](tests/test_technical_costs.py) | 验证技术文件下载、版本冻结和有效期冲突、工单下达时绑定的版本，以及净领料成本计算和已确认快照保护。 |
| [tests/test_user_management.py](tests/test_user_management.py) | 验证账号增改启停、角色、首次改密、密码重置、会话撤销、CSRF、并发及过期操作、登录失败限制、审计和最后一名管理员保护。 |

测试连接由 `TEST_DATABASE_URL` 指定。公共测试基础会拒绝非本机地址，且数据库名称必须以 `_test` 结尾。测试会写入数据，需要单独建立并迁移测试库。当前全量测试需包含迁移 004–030。

从项目根目录运行已有测试环境中的用例，可使用以下命令。连接字符串中的占位内容应替换为测试实例配置。

```powershell
$env:TEST_DATABASE_URL='postgresql://mcp_writer:<测试密码>@127.0.0.1:<测试端口>/industrial_test'
python -m pytest db-mcp/tests -q -p no:cacheprovider

# 只验证组织模块
python -m pytest db-mcp/tests/test_organization.py -q -p no:cacheprovider
```

测试依赖和建库说明另见 [tests/README.md](tests/README.md)。运行当前全量测试前，应完成004–030及测试角色授权。

## 5. 常见维护操作

使用当前源码挂载的容器部署，Python 代码同步后可重启后端。

```bash
sudo docker restart db-mcp
sudo docker logs --tail 50 db-mcp
```

涉及数据库迁移时，先按对应交付文档完成备份和迁移，再启动配套代码。涉及前端页面或代理时，还需同步前端并重启 `frontend-server`。

`server.py` 的账号维护支持以下操作，命令会修改账号资料。将账号占位内容替换为真实账号后执行，创建或重置密码时通过终端交互输入密码。

```bash
sudo docker exec -it db-mcp python server.py --manage-user create --username '<新账号>'
sudo docker exec -it db-mcp python server.py --manage-user reset-password --username '<账号>'
sudo docker exec db-mcp python server.py --manage-user disable --username '<账号>'
sudo docker exec db-mcp python server.py --manage-user enable --username '<账号>'
sudo docker exec db-mcp python server.py --manage-user grant-admin --username '<账号>'
```

如需发布组织模块更新通知，可显式运行以下命令。服务正常启动不会自动发布 `releases/` 下的全部通知。

```bash
sudo docker exec db-mcp python notifications.py releases/2026-12-organization.json
```

通知使用稳定的 `id` 去重。相同 ID 的不同内容不能覆盖已发布通知，需要使用新的 ID。

## 6. 配置文件和数据库脚本的位置

| 位置 | 用途 |
|---|---|
| [requirements.txt](requirements.txt) | Python 直接依赖清单。当前包括 MCP、psycopg、pglast 和 dotenv，相关 Web 运行组件随现有依赖安装。 |
| [compose.yaml](compose.yaml) | `db-mcp` 的启动命令、环境文件、源码和存储挂载、Docker 网络配置。 |
| [Dockerfile](Dockerfile) | 构建 Python 镜像、安装依赖并复制后端文件及通知 JSON。 |
| `.env` | 部署环境的数据库连接等配置，不在本文列出真实内容。 |
| [releases/](releases/) | 供 `notifications.py` 发布的通知 JSON，作为源文件保留。 |
| [../db-server/migrations/](../db-server/migrations/) | 数据库结构、约束、函数、触发器和权限的版本化 SQL。业务 Python 服务启动不会自动执行这些迁移。 |
| [../docs/](../docs/) | 各业务模块交付、部署及人工验收说明。 |

当前 Dockerfile 已复制全部16个业务 Python 模块，包括 `fulfillment.py`、`organization.py` 和 `casting_workspace.py`。当前 Compose 另将本目录完整挂载到 `/workspace`，源码挂载部署和镜像文件清单均应随新增模块同步维护。

## 7. 修改代码时如何定位

- 页面请求失败时，先根据接口前缀定位上面的业务模块，再查看 `db-mcp` 日志。
- 客户、报价、认证、原订单明细问题先看 `server.py`，DSH 工具问题先看 `database_tool.py`。
- 多产品整单保存、订单表头或明细身份问题，先看 `sales_orders.py`，再核对 `server.py` 中的原明细接口。
- 正式单据不能修改、数量超限或库存不能过账时，同时检查 Python 表单和对应 SQL 迁移中的约束。
- 组织岗位权限问题，检查 `organization.py`、029 迁移，以及业务模块返回的权限错误。
- 新增独立业务模块时，需要在 `server.py` 注册路由，并核对前端代理和 Dockerfile 的文件清单。
- 新增或修改业务规则后，选择对应 `tests/test_*.py` 验证，涉及公共规则时再运行全量回归。
