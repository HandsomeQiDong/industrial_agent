# 数据库目录说明

本目录负责 PostgreSQL 部署、初始化、升级、核对和维护。以下路径均相对于 `db-server/`。

## 根目录

| 文件 | 作用 |
|---|---|
| `.env` | 数据库名称和管理员账号，密码由 `prepare_dsh.py` 另行生成。 |
| `compose.yaml` | 部署 PostgreSQL 16，配置数据卷、网络、健康检查和首次初始化顺序。 |
| `schema.sql` | 创建基础订单、生产事件、事件附件表及约束、索引。 |
| `init.sh` | 创建 `mcp_writer` 与 `dsh_operator`，后者默认事务只读，写权限单独授予。 |
| `readme.md` | 本目录文件用途与执行原则说明。 |

## migrations/：数据库升级

按编号描述各次升级；后续脚本可能扩展或替换早期规则。

| 文件 | 作用 |
|---|---|
| `migrations/001_order_amount.sql` | 为旧订单补充自动计算的金额列。 |
| `migrations/002_key_orders.sql` | 增加重点订单标记，并授予订单删除权限。 |
| `migrations/003_database_service_crud.sql` | 授予业务账号对订单、生产事件及附件记录的增删改查权限。 |
| `migrations/004_user_auth.sql` | 创建登录账号与会话表，建立身份认证基础。 |
| `migrations/005_customers.sql` | 创建客户档案及客户更新时间维护规则。 |
| `migrations/006_quotations.sql` | 创建报价单、产品明细及报价版本、金额等约束。 |
| `migrations/007_order_workspace.sql` | 增加订单负责人、预计交期、履约节点和跟进记录。 |
| `migrations/008_business_integrity.sql` | 关联客户、报价与订单，保存历史快照，统一订单状态和交付日期约束。 |
| `migrations/009_order_numbers.sql` | 增加订单编号序列及自动生成函数。 |
| `migrations/010_product_boms.sql` | 创建产品 BOM，管理版本、审核、启停及订单关联。 |
| `migrations/011_notifications.sql` | 创建三类通知及按账号记录的已读状态。 |
| `migrations/012_production_plans.sql` | 创建生产计划，校验订单数量占用、BOM及计划状态。 |
| `migrations/013_production_execution.sql` | 创建生产工单、报工和执行汇总，管理产出、冲销及计划执行约束。 |
| `migrations/014_user_management.sql` | 增加用户角色、显示名称、首次改密、管理审计及最后管理员保护。 |
| `migrations/015_system_settings.sql` | 创建企业与平台配置、个人偏好及配置变更审计。 |
| `migrations/016_dsh_connection.sql` | 增加 DSH 服务地址配置、地址校验和变更审计。 |
| `migrations/017_business_numbers.sql` | 统一客户及业务单据自动编号，禁止手填或修改系统编号。 |
| `migrations/018_quotation_base_data.sql` | 创建币种、计量单位字典，管理默认值、启停及报价选项校验。 |
| `migrations/019_products.sql` | 创建产品档案和变更记录，关联报价、订单、BOM并保护成交快照。 |
| `migrations/020_inventory.sql` | 创建仓库、货架、物料、批次、库存单据、余额、流水和追溯关系。 |
| `migrations/021_product_master.sql` | 建立通用产品分类、动态属性及用途规则，统一产品与库存物料主档。 |
| `migrations/022_product_classification.sql` | 扩展分类树、适用范围、制造工艺和版本化参数模板，初始化通用分类。 |
| `migrations/023_sales_order_documents.sql` | 增加销售订单表头和多产品明细，支持整份报价转单并保留原执行关联。 |
| `migrations/024_number_reservations.sql` | 新建前预留正式编号，绑定账号和业务类型，保存时在同一事务中消费。 |
| `migrations/031_sales_order_decimal_quantities.sql` | 销售订单计量单位支持最多6位小数，保留金额生成列、订单关联及视图权限。已有库需手动执行，见[升级步骤](../docs/sales-order-decimal-quantities.md)。 |
| `migrations/032_quotation_decimal_quantities.sql` | 报价计量单位数量支持6位小数，保留历史金额、来源关联和权限；配合031保证转单精度。见[报价小数数量升级](../docs/quotation-decimal-quantities.md)。 |
| `migrations/033_dsh_operator.sql` | 为独立 DSH 角色授权并创建写入审计表，适用于新库初始化。 |

## checks/：只读核对

| 文件 | 作用 |
|---|---|
| `checks/business_integrity.sql` | 检查订单状态、交付日期及客户名称匹配异常，供008升级前后核对。 |
| `checks/product_classification_fingerprint.sql` | 对比022升级前后的记录数量与摘要，核对历史资料是否保持。 |
| `checks/product_classification.sql` | 检查022升级后的分类、模板、产品及物料关联。 |
| `checks/sales_order_documents_fingerprint.sql` | 对比023升级前后的原订单、报价、生产和库存资料，排除本次新增列。 |
| `checks/sales_order_documents.sql` | 检查023升级后的表头明细、公共资料及报价金额一致性，列出历史异常。 |

## maintenance/：手动维护

| 文件 | 作用 |
|---|---|
| `maintenance/README.md` | 说明清空业务记录的范围、备份位置和操作步骤。 |
| `maintenance/clear_public_records.sh` | 暂停业务服务、备份 `public`、调用清空脚本，再恢复原服务状态。 |
| `maintenance/clear_public_records.sql` | 清空 `public` 业务记录，保留表结构、编号序列及 `auth` 数据；遇到不安全关联时拒绝执行。 |
| `maintenance/initialize_product_classification.sql` | 在022升级后补初始化分类参考数据，保留管理员调整，不创建业务记录。 |

**清空脚本会删除业务记录，仅在明确需要时手动执行，不属于初始化或升级步骤。**

## tests/：回归测试

| 文件 | 作用 |
|---|---|
| `tests/legacy-migration.test.cjs` | 使用内存 PGlite 验证008升级的客户匹配、历史快照及异常记录保留。 |
| `tests/order-numbers.test.cjs` | 使用内存 PGlite 验证009的编号唯一性、回滚不复用及超过六位不截断。 |

测试运行方法见[项目测试说明](../db-mcp/tests/README.md)。测试数据仅在内存中创建，不操作业务数据库。

## 执行原则

- **新库：** 空数据卷首次启动时，Compose依次执行 `schema.sql`、`init.sh` 和004–033；001–003的能力已包含在基础初始化中。
- **已有库：** 本次三角色改造使用新空卷，旧数据库不执行 033。
- **维护与核对：** `maintenance/` 需人工调用，`checks/` 只读；不会随服务启动自动执行。
- **数据存储：** 业务记录保存在外部数据卷。Compose 内部键为 `postgres-data`，实际卷名由 `POSTGRES_VOLUME_NAME` 指定，默认 `industrial-postgres-033`。首次部署先执行 `python3 db-server/prepare_dsh.py` 并创建外部卷，详见[部署说明](../docs/dsh-database.md)。
