# 业务规则回归测试

`test_database_tool.py` 在同一台本地隔离 PostgreSQL 实例上验证 MCP 请求、角色隔离、分类、库存和整批回滚。将 `TEST_DATABASE_URL` 指向 `mcp_writer` 的本地测试库，并为测试进程单独提供该库的 `DSH_OPERATOR_PASSWORD`。未设置后者时跳过 MCP 专项，测试自己的服务令牌由夹具临时设置。

`test_product_column_filters.py`验证产品型号包含匹配、单位等值与原条件组合，列表/CSV一致、55条跨页导出、字面百分号和下划线、参数绑定及选中详情保留。

测试覆盖真实 HTTP 会话/CSRF、通用 MCP CRUD、数据库触发器、报价生命周期、转单回滚与防重复、客户历史快照、明细并发版本和明细数量限制。BOM 测试另覆盖多层结构、损耗与向上取整、末级汇总、审核冻结、修订复制、启用唯一性、有效期及订单绑定规则。通知测试覆盖账号隔离、未读计数、重复已读、发布幂等与事务回滚及认证/CSRF。生产计划另覆盖拆单数量占用、撤销取消释放、关闭保留、BOM版本/有效期、订单保护、变更历史及两种隔离级别下的并发确认。二期另覆盖工单下达、分次报工、报废补产、取消保留产出、冲销更正、计划执行保护、事件/通知原子性，以及两种隔离级别下的并发下达和报工。

在独立 PostgreSQL 测试实例创建名称以 `_test` 结尾的数据库，依序执行 `db-server/schema.sql`、角色授权初始化及迁移 004–043。不要复用业务数据库，也不要仅修改业务数据库连接字符串中的名称。测试会写入记录，拒绝连接非 localhost 或不以 `_test` 结尾的地址；不自动删除已有数据。

`test_equipment_registry.py`覆盖设备建档防重、非法状态/投用条件/报废只读、在用档案完整性、CAS及并发编辑、模板快照、设备与位置循环、停用祖先、未结运维阻断调拨、归属审计、角色/CSRF及表写保护、CSV预览与整批提交/重试/数据库冲突整批回滚、跨页导出与字面关键词、日期及链接校验、真实生产工单关联和封存前检查。用例按每次创建的分类/位置隔离，可在同一个本地隔离库重复运行。

`test_number_reservations.py`覆盖各类编号预留、草稿重开、账号/类型/权限隔离、并发分配与消费、事务回滚、各业务单据保存前后编号一致，以及产品与库存共用身份的兼容行为。

本目录保留正式后端回归测试与公共夹具；数据库回归位于`db-server/tests/`，前端地址规则回归位于`frontend-server/app/tests/`。历次人工界面验收统一存放在[界面验收记录](../../docs/testing/ui-acceptance.md)，与自动化测试源码分开管理。测试运行生成的缓存、字节码、覆盖率和浏览器报告不作为源码提交。

业务编号测试覆盖六类单据生成、HTTP/MCP/SQL手填与改号拦截、24个并发客户编号分配、税号可编辑以及报价修订沿用编号；原有BOM修订复制、订单转单与生产执行测试继续验证关联业务。

客户导出测试覆盖超过50条的全部筛选结果、忽略分页与选中记录、空结果表头、中文和CSV转义、金额精度、公式防执行、字面关键词及参数绑定、并发修改下的一次一致性快照、匿名拒绝/只读账号允许，以及数据库失败返回JSON而非部分CSV。

系统配置测试覆盖匿名品牌最小字段、PNG结构校验、企业配置CAS版本及追加审计、普通账号边界、个人偏好隔离与CSRF、两种隔离级别下首次保存竞争，以及排队请求重新核验管理员授权。

DSH地址测试覆盖管理员权限、CSRF、URL校验、CAS、审计、恢复默认、企业信息与服务地址互不覆盖、排队请求重验授权。前端地址优先级与公网主机回归可在 `frontend-server/app` 执行 `node --test tests/dsh-address.test.js`，无需网络或数据库。

用户管理测试覆盖管理员显式授权边界、固定角色、首次改密、密码空格保留、旧会话撤销、只读业务拦截、CSRF、密码与审计字段保密、并发版本、登录不干扰管理版本、排队管理请求重新核验已撤销权限，以及读已提交/可重复读下并发停用保留最后一名管理员。测试夹具显式创建已完成首次改密的内部业务账号；不使用正式账号。

```powershell
python -m pip install -r db-mcp/requirements.txt pytest httpx
$env:TEST_DATABASE_URL='postgresql://mcp_writer:<测试密码>@127.0.0.1:<测试端口>/industrial_test'
python -m pytest db-mcp/tests -q -p no:cacheprovider
```

旧数据迁移测试另外使用内存 PostgreSQL（PGlite），检查唯一客户匹配、重名与未建档保留、报价旧快照优先回填，以及历史异常的保留和修正。不修改任何已有 PostgreSQL 实例。

```powershell
$taskQa = Join-Path $env:TEMP 'industrial-agent-qa'
npm.cmd install --prefix $taskQa --registry=https://registry.npmjs.org @electric-sql/pglite
$env:PGLITE_MODULE=Join-Path $taskQa 'node_modules/@electric-sql/pglite'
node --test db-server/tests/legacy-migration.test.cjs
node --test db-server/tests/order-numbers.test.cjs
node --test db-server/tests/sales-credit-check.test.cjs
```

PGlite 可验证 SQL 规则与迁移，不能代替部署环境 PostgreSQL 16 上的多连接并发与负载验证。

报价基础数据测试覆盖目录读取和管理员维护权限、版本冲突、默认值切换、HTTP/MCP/SQL省略选项的统一默认值、旧客户端编辑保留币种、CSRF、币种保存及修订、外币转单拦截、停用币种及历史单位保留、明细重排ID保持、HTTP/MCP/SQL非法值拦截、100行替换及失败回滚。

产品管理测试覆盖自动编号、HTTP/MCP/SQL只读与字段校验、CAS和审计、重复提示、停用和单位有效性、引用后的关键规格保护、快照防伪、改名后报价/BOM修订与转单、临时报价订单后补关联、产品ID区分同名规格、生产计划兼容、CSV全部筛选结果及公式转义、只读角色和CSRF、两种隔离级别下引用与关键规格修改的并发互斥。


库存测试覆盖单仓多货架与三类物料、自动编号/CAS、成品产品关联、草稿不记账、正式单据只读/有原因冲销、同请求UUID幂等、负库存与整单原子回滚、两种隔离级别并发出库、货架移位、盘点ABA版本冲突、批次与基本单位精度、BOM显式物料链接与建议领料、生产领退料和投入分配限额、跨工单拦截、正反向追溯及冲销后关系、销售出库限额、生产入库与报工冲销并发、只读权限/认证、附件格式与下载、CSV全部筛选结果及公式转义。测试仅连接本地临时 *_test 数据库。
