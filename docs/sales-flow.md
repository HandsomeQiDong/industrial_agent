# 销售流程运行说明

## 独立报价单 MVP（037）

销售管理 → 产品报价使用独立文档。新单按创建人隔离，管理员可访问全部。仅支持 CNY，数量与单价最多四位小数。折扣率 15 表示减免 15%，先将行未税金额四舍五入到分，再算行税额，含税运费只加一次。明细或汇总与服务端重算结果相差一分也会拒绝。使用 `auth.sales_config.validity_days` 作为默认有效期天数。进入新建时预留单号，取消可能留下空号。

独立报价与原 `/api/quotations` 分开存储。升级后新列表只显示独立单据。客户和订单已有的历史链接按原授权读取旧报价快照。已有报价不自动转换，旧业务统计不包含新文档。升级前请处理仍需使用原编辑或转单入口的旧报价。客户发起新报价可初填资料，后续客户或产品资料变化不影响单据。没有审批、发送、转单、交期或库存检查。

### 已有数据库从 036 升级

先核对版本、备份并验证可恢复，保留旧版应用。同步本次完整源码，包括新增的 Python 模块、前端组件、工具、Vite 配置和数据库脚本。以下命令在服务器项目根目录执行。先检查 037 的表是否已存在。

```sh
sudo docker exec postgres psql -X -U postgres -d delivery_db -c "SELECT to_regclass('auth.quotes'), to_regclass('auth.quote_items'), to_regclass('auth.quote_events'), to_regclass('auth.quote_numbers');"
```

确认已完成 036 且以上四项均为空后，执行一次 037。表均已存在时核对迁移记录，跳过 SQL。部分存在时先排查数据库结构。全新数据卷由 Compose 自动初始化。

```sh
sudo docker exec -i postgres psql -X -U postgres -d delivery_db -v ON_ERROR_STOP=1 < db-server/migrations/037_quote_documents.sql
```

使用仓库的源码挂载配置时，确认迁移成功后重启服务。

```sh
sudo docker restart db-mcp frontend-server
sudo docker ps --format 'table {{.Names}}\t{{.Status}}'
```

浏览器强制刷新，登录后检查新建、保存、定稿、打印和复制。工艺资料的 UUID 兼容修复随前端更新生效。请给实际产品发布处于有效期内的工艺路线，再看订单跟踪中的工艺就绪状态。对外访问建议部署 HTTPS。

回退 037 应用时暂停录入并备份新增报价单，恢复上一个版本的前端、代理配置与 db-mcp 并重启。保留新增四表及其数据，旧应用无法展示这些独立单据。重新上线时不要重复执行已成功的迁移。

### 文档接口

- `GET /api/quotes` 支持 keyword、status、from、to、valid_from、valid_to、page、size。默认按更新时间倒序，每页 20 条。GET options 提供初始化资料，POST reserve 预留单号，POST preview 预览未保存内容。
- `POST /api/quotes` 保存新草稿，`POST /api/quotes/finalize` 直接定稿。单据路径 `/api/quotes/{id}` 支持 GET 查询与 PUT 更新。子路径 finalize、copy、void 使用 POST。更新、定稿和作废须传当前 version，冲突返回 409。
- 单据子路径 print 与 pdf 分别用 GET 打开打印视图和下载。下载事件的 file_url 是鉴权后的实时导出地址，未保存静态 PDF 文件。事件在 `auth.quote_events` 内随业务事务记录，未接外部订阅者。

## 原销售流程使用顺序（034 至 036，报价步骤仅供历史参考）

1. 管理员进入「销售管理 → 订单跟踪 → 销售规则」。先维护有效天数、计划交付天数、税率、折扣阈值、BOM 策略、行业与来源，再单独保存各业务操作员的岗位和团队。默认有效期 30 天，交期、默认税率和折扣阈值留空，缺 BOM 仅提示，自动建计划关闭。
2. 通过客户管理下载 UTF-8 CSV 模板，每次最多 500 行、500 KB。预览后确认导入，错误按行返回。客户详情可登记跟进和下次日期并发起报价。漏斗按每位客户最近一次跟进阶段统计。
3. 管理员从产品详情「销售定价」维护分币种的标准价、底价、指定客户或客户阶段的协议价及税率。报价优先使用协议价、标准价，人民币可回退到该客户该产品最近未取消订单单价。税率依次取协议、产品、系统默认。核对缺价、税率和库存提示，调价填原因，特殊报价先由主管或管理员审批。
4. 标记已报价后，在详情填接收人，生成确认链接，复制后通过可信渠道发送，按需下载 PDF。生成和复制不证明客户已收到。链接持有人可查看和回复该版本，重发使先前链接失效。确认页无需内部账号，链接使用前端当前域名，须保证客户能访问该域名。不得用内部地址向外部客户发链接。
5. 接受后生成订单，重复提交返回已有订单编号。信用检查使用未取消订单应收减实收。未设上限仍检查逾期。当前策略为超额或逾期阻断，财务核对回款或调整额度后重试。订单详情可登记合同、收款计划、回款、发票。合同按订单登记，PDF 上限 5 MiB。按各类累计金额分别校验。
6. 「订单跟踪」按阶段与交期筛选，展开查看行项目，点击订单号进入生产与履约。点击提醒销售给唯一匹配的启用账号发送站内提醒，每单每天一次。收款计划逾期会标记风险，登记回款后刷新。当前无定时催收任务。
7. 自制行生成计划草稿前须有有效 BOM、整数生产数量且无未取消计划。缺料和工艺信息由业务人员复核。订单显示最慢未取消行的阶段，全部行有依据才给出整单建议日期。草稿计入计划数，确认后的足量计划才用于推算交期。现存量未做跨行分配、锁库或 BOM 子件齐套核算，建议日期不含运输时长。
8. 产能评估将单行需求、单位工时、准备时间、每日净产能传给 CLSP。按一个资源池、零初始库存、1 至 104 个日历日计算，服务超时 12 秒。可行完工日来自求解方案，不能保证最早。仅计划员或管理员可采纳建议，生成草稿后仍需按原计划流程确认。小数重量不得推算生产件数。

## 原销售流程上线前检查（033 至 036）

- 现有数据库应已完成 033。核对当前数据库、应用版本与备份，安排停写窗口，暂停后台任务和 DSH 写入。对原库做完整备份并在独立库验证可恢复，保留旧应用。035 需要独占锁，有冲突应先核查历史字段。各脚本各自提交，已成功的脚本不可直接重跑。
- 空库使用 db-server/compose.yaml 的初始化挂载。现有数据卷不会自动执行新初始化脚本。以下为现有库在仓库根目录的 Linux 示例，先确认容器名和库名一致。勿删除数据卷。

```sh
set -e
for migration in 034_sales_flow 035_sales_parameters 036_sales_access
do
  sudo docker exec -i postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d delivery_db < "db-server/migrations/$migration.sql"
done
```

- 034 新增跟踪、报价回执、定价、信用检查和事件。035 备份受影响的参数定义并合并同键字段，统一历史已知别名。036 增加操作员岗位。可用管理员查询 `SELECT relation_name,count(*) FROM auth.sales_schema_backup GROUP BY 1` 核对清理范围。应用账号不应读取该备份。
- 升级 db-mcp、前端和 Nginx 配置。原服务网络需能解析 clsp-mcp。CLSP 启用鉴权时在 db-mcp/.env 设置匹配的 CLSP_MCP_TOKEN 并重建对应容器。禁止将令牌写入版本库。核对网关 8 MiB 销售请求上限、HTTPS、站点可达性以及受信代理链。回执记录服务收到的请求地址和浏览器标识，经过代理可能只记录代理地址。
- **岗位分配必须在开放访问前核对。** 未分配岗位的操作员和只读账号保留原平台权限。销售、主管按团队启用账号的用户名匹配客户负责人，先处理空值、旧姓名和重名。财务与计划员沿用全局可读范围并限制写入。DSH 数据库角色不受网页岗位控制。核对各岗位和历史账号权限后再结束维护。
- 回退整版时先停写，备份升级后的数据库并记录新增单据，在独立库还原升级前备份并核对数量、权限、快照，切回旧版应用和匹配的库。升级后若已有交易须先核对并补录差异，不能直接覆盖业务库。仅需撤回参数清理时，管理员在停写且做好备份后用同一 psql 命令执行 db-server/rollback/035_sales_parameters.sql。脚本校验清理后的值与版本，发现后续改动会中止。它不回退 034、036 或应用。

## 接口和运维

内部接口沿用登录会话，写请求带 X-CSRF-Token。查询将 op 放入查询参数，提交将 op 放入 JSON。服务端校验岗位与当前版本，失败时核对响应中的 code 和 error。回执令牌只放在链接片段和 POST 请求体内，数据库保存摘要。禁止记录请求体、完整分享链接或附件。

| 路径 | 方法 | 操作 |
| --- | --- | --- |
| /api/sales-flow | GET | settings、tracking、product、prices、quote、pdf、customer、funnel、finance、contract |
| /api/sales-flow | POST | config、assign、price、approve、send、delivery、import、follow、credit、entry、commitment、remind、suggest、adopt、plan |
| /api/sales-flow/receipt | POST | 提交 token 读取快照，附 reply 和 note 提交客户意见 |

跟踪查询支持 q、owner、start、end、phase、page，按 id 获取单据与来源。审核与生成链接使用报价 id、version。原客户、报价、订单写入接口继续使用原路径。履约阶段与回执事件可在 auth.sales_events 按 entity、ref 和 id 追查。

上线后应跟踪接口耗时、失败率及 sales.capacity.unavailable、sales.storage.failed、sales.quote.clipboard_failed 日志，检查 AI 工作区在终端浏览器的加载与重试。跨域嵌入可能被浏览器或目标站点禁止。需在部署环境配置监控采集、告警接收人和阈值。回归场景见 [UX-SAL-01 至 09](../frontend-server/app/UX-CONTRACT.md#销售流程)。
