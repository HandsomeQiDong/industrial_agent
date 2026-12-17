## 离散制造组织与人员（029版本）

新增组织目录、可预览组织模板、人员与可选账号、岗位、兼岗、成本中心、生产资源归属及业务责任快照。岗位授权可显式启用，按组织范围校验关键业务操作。现有环境须先完成004–028，再执行029并配套更新前后端。未部署ECS。操作说明与范围见[组织管理说明](docs/organization.md)。

## 生产到交付业务衔接（026–028版本）

新增产品可配置检验放行、成品检验与复检、工单入库进度、物流签收、采购订单与分批收货、工单缺料核对、版本化技术资料及完工成本快照。现有环境须按顺序执行026、027、028并配套同步前后端，未部署ECS。操作范围、迁移和验收见[业务衔接交付说明](docs/fulfillment-rollout.md)。


delivery-ai/
├── dsh/                  # 智能体服务
├── data-service/         # PostgreSQL 数据库
├── mcp-service/          # Python 后端开发
├── storage/              # 企业业务文件
├── docs/                 # 部署说明及测试验收记录
└── frontend-service/     # Node.js 前端开发

## 离散制造设备台账（025版本）

设备台账现支持通用设备档案、分类参数、组织位置、生产能力、状态与归属变更、运维履历、文档/备件/生产工单关联、CSV批量导入导出及设备二维码。页面复用统一列表模板，管理员和操作员维护，只读账号查看与导出；专业阀门算法服务保留，既有专业资产不自动迁移。

已有004–024环境先停写备份，再手工执行025并同步前后端及代理配置。完整范围、部署与验证见[设备台账交付说明](docs/equipment-registry.md)。本次未部署到远程环境。

## 产品管理列级筛选

复用客户页表头漏斗，将型号、分类/类型、单位、用途及状态移入列筛选；范围、工艺、交付状态和材料牌号收进更多筛选。保留搜索、重置、数量、右侧导出/刷新及原产品维护流程。列表与CSV使用相同条件，条件更改回到第一页。

本次无新增迁移或依赖，须同步前后端；当前源码挂载部署同步后执行`sudo docker restart python-dev node-dev`并强制刷新浏览器。规则、验收和可选更新通知见[产品列筛选说明](docs/product-column-filters.md)。

## 新建前分配正式编号（024版本）

新建窗口取得正式编号后再显示，编号灰色只读，保存、重试及草稿恢复保持不变。覆盖客户、报价、订单、产品/物料、BOM、计划、工单、库存及分类模板；取消允许跳号，历史编号和修订规则保留。

已有004–023环境先停写备份，再执行024并同步启动前后端，不能只更新前端。[完整部署说明](docs/number-reservations.md)包含备份、迁移、启动及可选通知命令。

## 开发与测试资料

人工验收记录集中在[界面验收记录](docs/testing/ui-acceptance.md)，不放在前端应用目录中。前端设计规范继续保留于[DESIGN.md](frontend-service/app/DESIGN.md)，作为后续界面维护依据。

| 位置 | 用途与保留原则 |
|---|---|
| `mcp-service/tests/` | 正式后端回归测试与隔离测试夹具；执行方式见[测试说明](mcp-service/tests/README.md) |
| `data-service/tests/`、`frontend-service/app/tests/` | 数据库迁移与前端地址规则回归测试，保留源码 |
| `docs/testing/` | 历次人工验收结果及验证范围，统一归档 |
| `data-service/checks/`、`data-service/maintenance/` | 部署核对与人工运维工具，按对应说明执行 |
| `data-service/migrations/`、`mcp-service/releases/` | 数据库升级脚本与正式更新通知源，保留历史文件 |

字节码、测试缓存、Vite缓存、覆盖率和浏览器测试报告属于可再生成产物，按忽略规则排除；不将业务数据、环境配置、需求表、依赖锁文件当作测试垃圾清理。

## 销售订单工作台与多产品订单（023版本）

订单详情集中展示摘要、产品明细、冻结技术资料、商务条款、真实生产履约、跟进和关联单据。已接受的人民币报价整单生成一份多产品订单，原价、折扣、税率及整单运费保持，重复或并发转单只成功一次。手工订单支持多产品及草稿保护。

新增订单表头，保留原`orders`执行ID、快照和生产/库存引用；历史货款不推断税费或运费分摊。已有004–022环境须停写备份后手动执行023、核对前后数据指纹，再同步启动前后端。完整命令、规则和恢复说明见[销售订单交付及部署说明](docs/sales-order-workspace.md)。没有连接ECS；全量后端193项、最新订单专项9项及前端构建通过。

## 客户管理列级筛选

客户阶段移至表头，行业、主要联系人/电话、销售负责人同时支持列级筛选。保留搜索、重置及右侧导出/刷新，支持组合筛选、空值和未分配；列表与全部结果CSV共用后端条件。10项客户筛选/导出测试和前端构建通过。

本次没有新增数据库迁移。源码挂载部署同步代码后执行`sudo docker restart python-dev node-dev`，浏览器强制刷新。使用说明、验收及可选更新通知命令见[客户列级筛选部署说明](docs/customer-column-filters.md)。原有022及之前迁移要求仍适用。

## 产品及物料分类标准化（022版本）

新增“系统管理 → 产品及物料分类”，复用同一产品/库存主档与分类表，提供八大通用产品体系和原材料等范围、可维护分类树、版本化分类/制造专项模板、铸造与机加工组合、待分类草稿和参数暂存。历史产品ID、报价/订单/BOM快照及库存流水保留，不把旧球阀猜成成品或阀体。

已有004–021的环境，本次仅手动执行022，检查前后数据指纹后重启前后端。完整备份、迁移、检查、初始化与恢复命令见[产品分类交付及部署说明](docs/product-classification.md)。没有新增依赖，未连接ECS；前端构建与182项后端测试通过。以下021及之前章节作为历史版本记录，以本节部署说明为准。

## 通用产品主数据（021版本）

“工艺管理 → 产品管理”现支持可配置分类层级、版本化品类属性、销售／采购／制造／库存独立用途，以及产品与库存物料统一主档。阀门字段迁入分类模板，其他离散制造产品可自行配置属性；历史报价、订单、BOM和库存资料保留。

已有004–020的环境，本次只需手动执行021，然后重启前后端。完整命令、兼容规则、使用方法和验收步骤见[通用产品主数据说明](docs/product-master.md)。以下019、020章节保留为对应版本记录，以021说明为准。

## 库存管理第一期

已实现单仓多货架、原材料/半成品/成品统一物料档案、批次及供应商批号/炉号、质保附件、期初/出入库/生产领退料、货架移位、盘点、流水与投入产出批次追溯。成品关联产品，BOM子件支持显式关联物料，工单BOM可带入顶层建议领料；历史资料不按名称猜测匹配。

保存草稿不改变库存，确认过账原子更新流水和余额；禁止负库存和重复过账。盘点在账面变化后须复核，已过账资料通过有原因冲销更正。生产入库与报工分别确认，销售出库不自动改变订单交付状态；未登记投入关系时明确显示追溯信息未完善。

已有环境确认已迁移004–019后，先同步代码，再从项目根目录手工执行：

```sh
sudo docker exec -i delivery-postgres sh -c \
'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
< data-service/migrations/020_inventory.sql

sudo docker restart python-dev node-dev

# 可选：发布本期产品更新，固定ID防止重复通知
sudo docker exec python-dev python notifications.py releases/2026-12-inventory.json
```

上述重启适用于源码挂载部署；镜像部署需先按现有Compose配置重建前后端镜像。不要重跑全部旧迁移或删除数据卷。020不清空既有业务表，不创建示例物料、批次或库存，仅创建单仓库控制记录。新数据库通过data-service/compose.yaml自动按顺序初始化。

部署后先建立真实货架、物料、批次，再录入期初库存。详细规则、范围与验证步骤见[库存管理说明](docs/inventory-management.md)。第一期不含库存预留、成本核算、采购自动收货和检验自动放行；资料附件限5MB的PDF/PNG/JPEG。

## 产品管理第一期

“工艺管理 → 产品管理”提供具体规格的产品档案。产品名称允许相同，产品编号保存时按北京时间日期与至少6位流水自动生成、无固定字母前缀、灰色只读。标准品须填型号，定制品可暂不填型号；分类预置调节阀、球阀、蝶阀、闸阀、截止阀和其他。基本单位复用018的统一字典，提供DN、压力、材质、连接方式、驱动方式和标准技术说明。不同通径等稳定规格分别建档，不创建复杂规格组合引擎。

页面复用现有档案表单、表格、主从详情、底部新增、工具栏与输入保护。支持名称/编号/型号/关键参数搜索、分类/类型/状态筛选、重置、全部筛选结果CSV导出和分页。列表显示关键规格，操作列固定在右侧；详情包含基本资料、技术参数、关联BOM、关联报价/订单和变更记录。管理员与业务操作员维护，只读账号查看和导出。重复名称及全部关键规格相同的档案保存后给出提示，不阻断合法的不同规格建档。

`public.products` 保存档案、管理版本和引用并发标记；`public.product_changes` 追加保存创建、修改和删除的操作人、原因及前后值。报价明细、订单、BOM增加可空 `product_id` 外键与 `product_snapshot`；相关外键和历史查询均有索引。首次引用和关键规格修改通过产品行锁、引用标记串行校验，防止并发突破保护；引用活动不制造产品修改记录或改变管理版本。

关联规则：

- 报价候选改为产品档案，包含通径、压力和材质，区分同名同型号的不同规格；不要求先建BOM。选择后带入名称、型号、单位及标准参数，原单价与金额公式不变。关联状态可见，型号、单位和五项关键参数只读；技术要求可填写本次客户特殊要求。确需临时规格时，点击关联图标解除关联，保留原输入后再编辑。
- 报价转单传递产品ID及来源快照，正式报价修订保留原产品资料。产品改名或停用不改写历史单据。已停用产品或单位不用于新选品，原引用的草稿仍可维护价格等非身份资料。
- 新建BOM页面要求选择母件产品档案，编码、名称、型号、单位沿用档案；子件物料编码仍按原有方式登记。一个产品支持多个BOM版本和客户专用BOM。旧接口仍兼容原手工母件资料；历史未关联草稿可手工核对关联，正式BOM通过修订关联。
- 订单可显式选择产品；来源报价已有产品关联时沿用并冻结。来源报价为临时产品的订单，可在生产计划确认前明确关联同名、同型号、同单位的档案，原报价继续保留临时资料，关联后不能再次更换。已交付、已取消或已有确认/关闭计划的订单不得更换产品关联。
- 订单与BOM均有关联时按产品ID匹配，防止只凭同名同型号误配；产品改名后仍可按ID使用历史BOM。新旧记录一方有关联、另一方未关联时须先核对关联；两方均未关联则保留原匹配规则。
- 产品被报价、订单或BOM引用后，不可删除或更换型号、单位、DN、压力、材质、连接和驱动。名称、分类、说明可修改，仅影响后续选品。未引用产品可确认删除，变更记录继续保留。HTTP、通用MCP和直接SQL均受同一套数据库保护。

本期未自动回填旧名称，也未从BOM猜测生成产品。迁移前的客户、订单、报价、报价明细、BOM和生产计划记录原值保持不变，只增加可空关联列。新库产品表初始为空；真实产品由业务人员建档。价格表、库存、单位换算及批量导入可后续单独设计。

主要文件：

| 文件 | 职责 |
|---|---|
| `data-service/migrations/019_products.sql`、`data-service/compose.yaml` | 产品与审计表、索引、编号、快照、引用保护、计划匹配及新库初始化 |
| `mcp-service/products.py`、`server.py` | 产品CRUD、选项、关联分页、CSV、HTTP/MCP校验、报价到订单传递 |
| `mcp-service/product_bom.py`、`production_plan.py` | 母件关联、修订继承、按产品ID提供适用BOM |
| `frontend-service/app/src/views/process/Products.vue` | 列表、详情、筛选、导出、启停、删除及变更记录 |
| `frontend-service/app/src/components/ProductEditor.vue`、`ProductPicker.vue`、`src/stores/productCatalog.js` | 档案表单、草稿、通用选品和共享分类选项 |
| 报价、订单、BOM的编辑器与详情组件、`EditableDocumentTable.vue` | 关联带入、快照展示、业务跳转及只读控件的键盘导航 |
| 前端页面注册/路由/代理、后端Dockerfile、规则文案与 `releases/2026-12-products.json` | 注册新页面、接口和部署模块，提供本期产品更新说明 |
| `mcp-service/tests/test_products.py`、`docs/testing/ui-acceptance.md` | 数据完整性、权限、并发、导出、迁移与浏览器验收说明 |

已完成018的环境，同步本期全部文件后，由部署人员在项目根目录手工执行：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/019_products.sql
sudo docker restart python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-products.json
```

019仅执行一次，失败会事务回滚，不要重跑旧迁移或删除数据卷。源码挂载部署需重启前后端；镜像部署重新构建后端（增加 `products.py`）和前端。新空库已挂载019。通知须由部署人员手动发布，源码更新不会自动发送。没有新增依赖，未连接ECS、DSH或生产数据库。

本地验证：前端构建通过；隔离数据库全部130项后端测试通过；004–019全量迁移及六类旧业务记录不变验证通过。真实本机Edge/Playwright验证建档、草稿恢复、启停、失败保留、CSV、报价选品、BOM、订单及关联详情、只读账号、1280/1440/1920和390px、深色。独立界面收尾复核结论为ship。

## 报价编辑器二期：紧凑化与基础数据

原页面存在标签上下堆叠、单元格输入边框重复、固定高度留白、底栏双层占位，以及币种写死和单位自由输入的问题。本期采用可复用的Standard/Compact密度变量，仅对报价单启用紧凑模式：行内80px标签、30px基础控件、36px产品行、28px单元格、约60px单行底栏；标题及底栏固定，正文随内容收缩并可独立滚动。1280px三列、1440px和1920px四列，长文本字段适当加宽，窄屏降低列数并在表格内横向滚动。

基础数据存于 `auth.base_data`，包含类别、唯一编码、名称、分类、启用状态、排序、默认值和版本；`auth.base_data_audit`追加保存变更原因和前后值。管理员从“系统管理 → 系统配置 → 基础数据”维护预置选项的启用、排序和默认值。编码、名称不能删除或改写，每类保留一个启用默认值；未建设任意新增字典或单位换算功能。所有已登录账号可读取 `/api/base-data`，只有管理员可PATCH，仍校验CSRF、实时会话和乐观版本。前端统一缓存60秒，首次并发请求去重，管理员保存后更新缓存；服务端始终验证当前状态。

预置CNY/USD/EUR/HKD/JPY/GBP及20种常用单位。单位沿用现有中文值作为稳定编码，兼容已有数据模型。前端、HTTP、MCP和SQL新增省略选项时均使用字典默认值；旧客户端编辑省略币种时保留原币种。新建选择BOM产品优先使用其启用的默认单位；当前没有独立产品档案或产品允许单位清单，本期不虚构该能力。停用选项不用于新录入，历史报价可展示并保留原值；迁移将已有非标准报价/BOM单位补录为停用历史项，不覆盖任何业务记录。保存时保留匹配明细的ID，兼容历史单位、重排行和已有关系。HTTP、MCP和直接SQL共用数据库启用校验。

报价币种真实存储在原 `quotations.currency` 字段，历史值仍为CNY。切换已填价格或运费的币种先提示核对，仅改变币种，不换算价格、数量或运费；编辑、详情、列表和打印均显示实际币种。现有四位单价、两位金额和逐行四舍五入公式保持不变，JPY也沿用两位金额。**销售订单仍为人民币，外币报价暂不可转为订单**，HTTP/MCP/SQL均拦截，避免污染订单汇总。后续多币种订单需单独设计汇率、汇总和财务口径。

本期文件清单及职责：

| 文件（相对项目根目录） | 主要修改 |
|---|---|
| `frontend-service/app/src/components/QuotationEditor.vue`、`src/assets/styles/quotation-editor.css` | 行内基础信息、动态币种、单位选择、紧凑技术规格、备注增高、单行底栏、本地/服务端草稿状态 |
| `frontend-service/app/src/assets/styles/business-document.css` | 单据Standard/Compact变量、可复用行内字段和汇总布局 |
| `frontend-service/app/src/components/common/CompactForm.vue`、`FormField.vue`、`CompactSelect.vue`、`DictionarySelect.vue` | 单据网格、行内标签、紧凑选择、统一字典与历史选项 |
| `frontend-service/app/src/components/common/DocumentHeader.vue`、`DocumentFooter.vue`、`DocumentSummary.vue`、`IconButton.vue` | 单据标题、弹性底栏、精确字符串金额格式及通用图标操作 |
| `frontend-service/app/src/components/common/EditableDocumentTable.vue` | 轻量单元格、36px行、图标状态、下拉与键盘事件协调；保留共享表头、复制/移除/添加 |
| `frontend-service/app/src/components/CustomerPicker.vue` | 保留输入关键词，避免首次展开请求覆盖键盘搜索结果 |
| `frontend-service/app/src/stores/baseData.js` | 字典缓存、并发去重、默认值、标签与无浮点金额分组格式 |
| `frontend-service/app/src/components/BaseDataSettings.vue`、`src/views/system/SystemConfiguration.vue` | 管理员基础数据分类、维护表单和错误反馈 |
| `frontend-service/app/src/views/operations/Quotations.vue`、`src/utils/quotation.js` | 列表、详情及打印币种；外币转单边界；原金额计算函数保持不变 |
| `frontend-service/app/vite.config.js` | 基础数据接口同源代理 |
| `mcp-service/base_data.py`、`server.py`、`system_settings.py` | 统一字典API、报价币种字段、明细兼容保存和规则文案 |
| `data-service/migrations/018_quotation_base_data.sql`、`data-service/compose.yaml` | 原子兼容迁移、字典种子、数据库校验及新库自动初始化挂载 |
| `mcp-service/Dockerfile`、`releases/2026-12-quotation-compact.json` | 镜像包含基础数据模块、新的产品更新通知源 |
| `mcp-service/tests/test_quotation_base_data.py`、`mcp-service/tests/README.md`、本README、前端 `DESIGN.md` 和 `docs/testing/ui-acceptance.md` | 后端回归、交付和人工验收说明 |

已有017的环境，由部署人员同步本期全部前后端及迁移文件后，手工执行（本次未连接ECS或执行生产迁移）：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/018_quotation_base_data.sql
sudo docker restart python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-quotation-compact.json
```

018仅执行一次，失败会事务回滚；不要重跑旧迁移或清空数据库。源码挂载部署重启前后端；镜像部署需重新构建后端（包含 `base_data.py`）和前端。新空库的Compose初始化已挂载018。部署后刷新页面；只更新前端而未迁移和更新后端会导致字典读取或保存失败。

本地验证：隔离PostgreSQL测试库依序执行schema和004–018，全部116项后端回归通过；前端构建通过（沿用已有大分块提示）。浏览器检查与后续验收项目见[界面验收记录](docs/testing/ui-acceptance.md)。未连接ECS、DSH或任何生产数据库，未新增依赖。

## 统一重置筛选

所有具备筛选的业务管理页面统一使用 `src/components/common/ResetFiltersButton.vue`：32px高，16px组合FilterX图标（由现有Element Plus图标库的Filter与Close组成）、13px正常字重文字及6px间距；默认无边框、背景、阴影，悬停使用全局次级背景与文字色。默认筛选状态下禁用但不隐藏按钮或改变占位，保留各控件原有的独立清除功能。

远程分页列表复用 `useQueryFilterReset`，显式声明该页所有筛选字段，通过一次路由更新清除关键词、状态、日期及关联客户/订单/计划、负责人等条件，随后由原 `useRegister` 回到第一页并读取数据。详情选中参数和其他页面参数保持不变，不主动关闭详情；生产任务按原默认值恢复“仅看我的工单”和“仅看未结工单”，其他工单页默认不勾选。检验记录沿用本地筛选，设备台账025起使用远程分页筛选。用户管理编辑或执行账号操作时、客户导出期间，重置按钮沿用相应保护状态。

本次仅修改前端并新增产品更新日志，无接口、依赖或数据库迁移变更。源码挂载部署同步后执行 `sudo docker restart node-dev` 并刷新页面；镜像部署重新构建前端。发布通知可执行 `sudo docker exec python-dev python notifications.py releases/2026-12-reset-filters.json`。未连接ECS；本地浏览器使用拦截的测试接口，覆盖16个页面的全部条件重置、默认勾选、分页回到1、单次请求、保留详情参数、禁用占位、独立清除及浅深色/窄屏，不代表生产接口连通性验收。

## 报价单据编辑器

“新建报价”和“编辑报价草稿”采用固定标题栏、紧凑多列基础信息、共享表头的产品明细及固定底部金额/操作栏。正文独立滚动，长表格有固定表头，产品行高36px，窄屏可横向滚动。产品、型号、数量、单位、未税单价、折扣率、税率、未税金额共用一套表头，底部统一添加；复制/移除使用中性图标，删除悬停转为危险色。保留至少1行、最多100行限制。

通用组件 `src/components/common/EditableDocumentTable.vue` 通过 `v-model:rows`、`columns`、`newRow`、`minRows/maxRows` 配置，支持 `cell-字段名` 和 `details` 插槽及 `detailStatus`；组件只管理行编辑、复制、移除、展开和焦点，不承担报价金额或后端状态逻辑，不向提交数据添加UI行ID。Tab/Shift+Tab沿原生焦点切换，Enter/Shift+Enter切换编辑单元格，Alt+↑↓定位相邻行同一列；技术说明文本框中Enter仍是换行。

技术规格沿用 `dn/pressure/material/connection/actuator/technical_requirements`，默认收起，显示填写状态，复制和本标签页草稿恢复保留原值。当前产品管理尚无独立主数据接口，产品选择读取现有 `/api/boms` 的母件名称、型号与单位，允许直接输入；不会新建产品、绑定BOM或自动填写单价、税率、技术参数。BOM查询不可用时仍可手工录入。

前端金额继续调用原 `quoteAmounts` 精确十进制计算，含税总额包含运费；后端金额计算、字段校验、版本冲突和报价生命周期不变。编辑器仅保留“保存草稿”，后续“确认已报价”等操作仍在报价详情进行，不提供未实现的审批或重复创建按钮。草稿状态明确区分已保存服务端草稿与保存在当前标签页的未提交修改，沿用现有恢复与离开保护。

本次无新增依赖、接口或数据库迁移。已完成017的源码挂载部署同步代码后执行 `sudo docker restart node-dev` 并刷新浏览器；镜像部署重新构建前端。产品更新通知可执行 `sudo docker exec python-dev python notifications.py releases/2026-12-quotation-editor.json`。验收仅使用本机临时PostgreSQL及本地前后端，未连接ECS，覆盖实际POST/PUT、金额对照、技术参数保留、草稿恢复、失败保留、100行与粘性表头、键盘、浅深色和窄屏。

## 客户管理数据导出

客户管理工具栏提供真实的“导出数据”图标，位于刷新左侧。`GET /api/customers/export` 复用列表相同的关键词和客户阶段条件，按更新时间倒序及客户ID排序，从一次只读一致性快照导出所有匹配客户，不按列表50条分页截断，也不因选中某个客户而缩小范围。按钮点击时固定本次筛选条件，导出期间禁用重复操作，离开页面取消请求；失败不产生下载文件并显示错误。

下载文件为 `客户资料-北京时间日期-时间.csv`，UTF-8 BOM编码、中文表头，包含客户档案25项业务字段和创建/更新时间，不导出内部UUID或版本号。金额按数据库十进制值输出，空值为空，逗号、引号、换行按CSV标准转义；可能触发电子表格公式的文本前加单引号。无匹配客户时仅导出表头。接口沿用现有会话和读取权限，内部管理员、操作员及只读账号均可导出本人当前可查阅的客户；不新增数据范围权限或修改业务记录。

本次无新增依赖、数据库表或迁移。已完成017的环境同步前后端代码后，源码挂载部署执行 `sudo docker restart python-dev node-dev`；镜像部署须重新构建前后端。Vite代理已包含新导出路径，不能只更新前端。需要发布产品更新通知时执行 `sudo docker exec python-dev python notifications.py releases/2026-12-customer-export.json`。开发与验收仅使用本机隔离数据库，未连接ECS。

## 数据工具栏与刷新图标统一

数据管理列表将刷新入口统一移到搜索筛选工具栏右端，移除标题区域的文字刷新按钮。公共组件为 `src/components/common/TableToolbar.vue` 和 `DataActionButton.vue`，采用 Flex 布局，32×32px按钮、16px图标、8px间距及4px圆角，提供Tooltip、无障碍名称、键盘焦点、加载旋转和重复触发保护。驾驶舱、订单详情、报工、通知及配置变更记录沿用同一图标按钮。减少动态效果偏好下停止旋转，保留禁用与忙碌状态。

客户档案和BOM物料结构/用料汇总提供CSV导出；其他列表不展示无功能导出按钮。搜索筛选、表格字段、新增入口、异常重试和DSH重新加载逻辑保持原样。工具栏样式调整本身仅修改前端及产品更新日志，无新增迁移或依赖；客户导出须按上文同时更新后端。

已完成017的源码挂载环境，同步代码后执行 `sudo docker restart node-dev` 并刷新浏览器；镜像部署重新构建前端。需要发布产品更新通知时，由部署人员执行 `sudo docker exec python-dev python notifications.py releases/2026-12-table-toolbars.json`。本次开发未连接ECS，浏览器验收采用本地拦截的测试接口，覆盖12个列表路由及关联刷新入口、加载防重、失败恢复、筛选保留、BOM CSV、浅深色和窄屏；不代表生产接口连通性验证。

## 业务编号自动生成（迁移 017）

客户、销售订单、报价、BOM、生产计划和生产工单的编号在数据库插入记录时统一生成。表单使用灰色只读输入框，新增时显示“保存后自动生成”，保存后显示实际编号并支持选中复制，不显示必填星号。客户旧草稿中的手填编号不再恢复或提交。税号、产品型号、产品编码、物料编码及阀门位号仍由业务人员维护。

客户与订单采用北京时间 `YYYYMMDD-至少6位流水号`，分别使用各自的全局序列、不按日重置；报价沿用 `QUO-16位随机大写十六进制`，BOM 沿用 `BOM-流水号`，计划与工单保留 `PP-日期-流水号`、`WO-日期-流水号`。不同业务类型的编号不保证互不相同。已有编号不改写，编号生成后不可修改；报价和 BOM 修订沿用原编号、递增版本，复制 BOM 生成新编号。序列允许因失败事务产生空号，不承诺连续。唯一约束与序列保障并发，历史重号候选自动跳过。

HTTP 与 MCP 新建时应省略编号字段；更新时省略编号或保持原值，不允许改号。MCP `describe_table` 的编号字段新增 `system_generated`、`readonly_after_create` 标记。迁移将原有编号默认值改为插入触发器分配，直接 SQL 同样执行自动生成和只读约束，禁止手工指定新单号。UUID 行主键、请求幂等标识及关联外键维持原机制。

已有数据库先备份，确认已完成004–016，在项目根目录手动执行一次（本次开发不连接 ECS）：

```sh
sudo docker stop python-dev node-dev
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/017_business_numbers.sql
# 确认出现 COMMIT 后再继续；失败先排查，不要重复执行已成功的迁移。
sudo docker start python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-business-numbers.json
```

同步迁移、后端及前端代码后再开放业务写入；源码挂载部署重启即可，镜像部署须重新构建。新数据库通过 Compose 自动执行到017。不需要清库、删除数据卷或重启 DSH。

## 服务配置与连接状态界面优化

“系统配置 → 服务接入”现更名为“服务配置”，原 `tab=services` 地址保持兼容；该页是DSH地址编辑、配置来源及应用操作的唯一入口。“服务连接状态”只展示验证结果与依据，提供前往配置链接，不重复提供配置表单。

服务状态统一为已验证、检查中、检查失败、未确认、未检测。前端已验证仅表示当前页面可访问；后端与数据库已验证仅表示本次订单统计接口和间接数据库读取成功。业务请求失败时数据库显示未确认；DSH始终显示未检测，不因已填地址推断其在线。展开详情固定为服务内容、访问入口、状态依据；数据库未提供浏览器入口，保持空白。服务列表移除设备诊断API条目，不停用设备诊断模块或接口。

本次仅前端布局与文案调整及更新通知，无新增数据库迁移或依赖。已部署到016的环境同步代码后执行 `sudo docker restart node-dev`，刷新浏览器即可。发布通知使用 `sudo docker exec python-dev python notifications.py releases/2026-12-service-pages.json`。尚未完成016的环境仍须先按下文完成DSH地址功能的升级。

## DSH 服务地址设置（迁移 016）

管理员进入“系统管理 → 系统配置 → 服务配置”，填写浏览器可访问的DSH Web地址和变更说明，点击“保存并应用”。例如本项目ECS入口为 `http://47.102.49.127:3080/`。地址保存在现有企业配置表的 `dsh_web_url` 字段，沿用管理员权限、版本冲突保护和变更审计，不保存账号、密码、查询参数或令牌。此功能不修改DSH认证、MCP连接、信任主机配置或Docker配置，也不从后端请求所填URL。

地址统一由共享配置源提供给iframe、服务配置和服务连接状态。优先级为：系统配置中保存的地址 → `VITE_DSH_WEB_URL` 部署环境值 → 当前浏览器访问主机的3080端口（沿用当前http/https协议）。留空恢复后两项优先级；公网部署不再默认访问每位用户自己的127.0.0.1。显式配置回环地址时会提示其含义，HTTPS平台应用HTTP入口时提示浏览器混合内容限制。

页面显示“当前工作区地址”和保存配置来源，保存失败或旧版本冲突保留输入和原iframe地址。保存时若目标变化，须确认重新载入DSH；切换页面、主题、收起或展开不重建iframe。其他管理员更新地址后，本页面重新读取或窗口再次聚焦（30秒节流）只提示有新地址待应用，当前会话不自动跳转。首次打开先读取服务配置再创建iframe；接口失败会说明当前采用了回退配置，不能将此视为成功读取或服务已连通。真实DSH的登录、配对和请求来源限制仍需按部署环境验收。

在ECS手动同步代码，确认迁移004–015已完成，在项目根目录执行一次：

```sh
sudo docker stop python-dev node-dev
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/016_dsh_connection.sql
# 确认出现COMMIT后再继续；不要重复执行已成功的迁移。
sudo docker start python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-dsh-connection.json
```

刷新平台后由管理员设置地址，无需再手工创建 `.env.local` 或每次改地址重启前端。新数据库通过Compose自动初始化到016。此部署不需要重启DSH或删除数据卷。

## 系统配置一期（迁移 015）

“系统管理 → 系统配置”提供企业信息、我的偏好、只读业务规则、服务配置和企业配置变更记录。企业信息与记录仅管理员可访问；普通内部账号可维护自己的偏好并查看规则。企业全称、平台名称与变更说明必填，标识仅支持64KB以内、长边不超过512像素的PNG，不接受外部图片URL或SVG。

新增 `auth.platform_settings` 单行企业配置、`auth.settings_audit` 追加式变更记录和 `auth.user_preferences` 账号偏好表，不插入业务示例记录。企业配置采用版本校验，审计包含操作人、北京时间、原因、修改前后文字及标识指纹，图片二进制不进入审计。无实际内容变化不新增记录。匿名接口只返回登录页必要的企业展示信息，不返回管理员、审计或连接凭据。通用MCP/数据库HTTP接口继续禁止访问auth表。

个人偏好修改即时生效，约800毫秒后同步；只读账号也可维护本人偏好，不能替别人修改。主题、导航显示/展开分组、AI首选宽度、登录默认页面按账号保存；云端失败显示真实错误，本机副本按用户UUID隔离，存储不可用会提示。重试遇到云端新版本时需选择“采用云端设置”或明确保留本机。旧版浏览器共用的主题/导航键不会自动导入账号，避免将上一使用者的习惯带给其他账号。DSH仍默认展开，关闭状态不持久化；宽度、主题、页面切换不重建已有iframe。窄屏沿用原AI覆盖布局，关闭AI后可编辑配置。

企业标识保存后立即更新当前页面，其他已打开的页面在下次聚焦（30秒节流）或刷新后读取；服务不可用时沿用已有标识。新建报价默认使用新的企业全称，已保存的报价、订单快照及正在编辑的表单不自动改写。业务规则只作现有规则说明，不提供绕过校验的开关。服务配置复用“服务连接状态”，不将入口配置冒充连通性检查。

部署由负责人手动执行；本次开发不连接ECS。在项目根目录同步代码，确认已有迁移004–014，然后执行：

```sh
sudo docker stop python-dev node-dev
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/015_system_settings.sql
# 确认出现 COMMIT 后继续；迁移只执行一次，失败时先排查，不要重复执行已成功的迁移。
sudo docker start python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-system-settings.json
```

随后刷新前端并分别用管理员、业务操作员或只读账号验收。无需重启DSH、清库或删除数据卷。新数据库通过Compose自动初始化到015。当前为源码挂载部署；镜像部署须重新构建包含 `system_settings.py` 的后端及新版前端。发布命令可重复执行，相同更新不会重复通知。

## 内部用户管理（迁移 014）

“系统管理 → 用户管理”供系统管理员创建内部员工账号、编辑姓名/固定角色、启停账号、重置密码及分页查看账号操作记录。提供系统管理员（`admin`）、业务操作员（`operator`）、只读用户（`viewer`）三个固定角色，登录账号创建后不变，不提供删除。客户档案与登录账号保持分离，本期不开放外部客户门户，也不承诺按部门、负责人隔离内部业务资料。

界面复用全局主题、表格、主从布局、底部新增入口及红色必填星号。账号元数据提供标签页草稿和离开保护；所有密码仅在当前表单内存中使用，不写入浏览器草稿、管理列表或操作记录。新建账号/管理员重置密码后须先修改密码才能进入业务页面；本人可从右上角用户设置修改密码，成功后重新登录。密码为10–128位，保留首尾空格。连续5次本人密码验证失败会撤销会话并暂时锁定登录。账号登录行为仅记录最近登录时间，不冒充完整登录日志。

迁移扩展现有 `auth.users`（姓名、角色、首次改密标志、最近登录、管理版本），新增 `auth.user_audit` 追加式管理记录及 `auth.user_admin_guard` 单行并发锁；不插入业务示例。启停、角色及密码变更由数据库触发器撤销旧会话，后续请求重新登录；已受理的在途请求不保证被中止。编辑校验独立管理版本，正常登录或失败计数不会使管理员表单无故过期。当前账号不可自行停用、重置自己的密码或降低自己的角色；最后一名启用管理员的降权/停用受到数据库并发保护。

后台逐请求检查身份和角色：只有管理员可调用账号管理与审计接口；只读角色不能写入已接入的制造业务接口，但可维护本人密码和通知已读。菜单、路由、业务写入入口同步按角色显示。角色不是按用户名推断，迁移后所有已有账号默认保留为业务操作员、沿用密码，不会把名为 `admin` 的账号自动升级。

DSH 原生认证及独立服务身份保持不变，本期不是 DSH 单点登录或按平台账号委派 MCP 权限。平台内 DSH/智能体入口、专业设备/算法页面，以及前端 `/api` 的专业服务兜底代理暂仅管理员可访问；兜底代理在服务端核验平台会话，写入也校验CSRF，不能只靠隐藏按钮。通用 MCP/数据库HTTP接口仍为独立服务凭证，不映射平台账号，继续禁止读取或写入 `auth` 表。已经持有独立 DSH 登录凭证的人仍可直接访问 DSH；不要将平台隐藏入口视为撤销 DSH 授权，也不要向只读或外部客户共享该凭证。专业后端若另行直出公网，仍须在对应服务或网关单独鉴权。

部署仅由管理员在服务器手动完成，开发验证不连接 ECS。同步代码后，确认已有迁移004–013，在项目根目录执行：

```sh
sudo docker stop python-dev node-dev
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/014_user_management.sql
# 上一步成功出现 COMMIT 后继续；迁移只执行一次。
sudo docker start python-dev node-dev
# 显式将已有、启用的账号授予管理员角色；按实际用户名替换 admin。
sudo docker exec -it python-dev python server.py --manage-user grant-admin --username admin
sudo docker exec python-dev python notifications.py releases/2026-12-user-management.json
```

授权后该账号旧会话失效，重新登录即可进入用户管理。新建数据库按Compose初始化到014；若尚无账号，先执行 `sudo docker exec -it python-dev python server.py --manage-user create --username admin` 交互设置初始密码，再执行上述显式授权命令，首次登录仍须改密。停用账号先用 `--manage-user enable` 启用后再授权。其他运维命令保留 `create`、`reset-password`、`disable`、`enable`，统一记录操作；不得为升级删除数据库卷。当前为源码挂载部署；若使用镜像部署，应构建包含 `user_management.py` 的新版后端镜像。

## 生产执行二期（迁移 013）

二期将“计划管理 → 生产工单”“生产管理 → 生产任务 / 生产报工 / 生产进度”接入真实执行数据。工单为产品批次执行单，来源于已确认计划，自动继承订单、产品、单位及固定 BOM 版本；工序级拆分、库存领退料、齐套、产能和智能排程留待对应业务接入。生产任务默认筛选当前账号负责的未结工单，可取消“仅看未结工单”查看已完工/已取消历史；这只是工作列表筛选，沿用当前所有启用账号均可维护业务的权限模型。

新增 `production_work_orders`、`production_reports` 两张表及 `work_order_totals`、`plan_execution` 统计视图。工单支持草稿编制、删除草稿、下达、开工、暂停、恢复、完工、取消及重开更正。下达后的产品、来源、数量、负责人和计划日期冻结；需换人或调整未完成目标时，保留已报工产出，取消剩余任务后另建工单。工单编号自动生成，负责账号必须启用。工单计划日期可独立登记，晚于来源计划完工日期显示风险。

分次报工登记合格数量、报废数量、人工分钟及异常说明；0分钟表示未登记，未提供自动计时或OEE。报工合格是现场人工记录，不等同终检或成品入库。普通生产中才能新增产出，暂停时可冲销错误记录但不能继续生产报工。每张工单的有效合格＋报废数量不超过本批数量，正常完工前须全部处理；部分完成可带原因取消剩余任务。报工不允许覆盖或删除，只能追加有原因、只能执行一次的整条冲销，再追加正确数据；工时同时冲销。

计划完成率＝累计有效合格报工÷计划数量。已完工、已取消工单的有效合格仍计入计划。数量控制按“已产生的合格数量＋有效未结工单的剩余合格目标”计算，不能简单累计历次工单数量：例如计划10件，首批10件报工8合格2报废并完工，之后可另建2件补产；原报废不计入完成率，但保留记录。工单草稿不占用目标，下达时重新校验；取消剩余任务释放未完成目标。订单锁与版本更新使前端、MCP、直接SQL在读已提交/可重复读事务下均不能并发超发或超报，冲突时应刷新重试。

终态工单发现错报时：若计划已关闭，先填写原因“重新打开”计划（原订单数量占用保持），再“重开更正”工单。工单进入独立更正模式，只能冲销、追加有原因的更正、再结案，不能恢复生产，也不占用新的未结目标。更正后计划进度重新计算；若新增合格将挤占其他已下达目标，必须先调整相关未结工单。更正不自动改写订单交付状态，也不删除已经送达的异常通知。

有有效工单或任何报工记录的计划不可直接撤销确认、取消或改量；关闭计划前须先结清全部未结工单。计划单据状态与实际执行进度分别展示，“关闭计划”不代表生产完工，“生产完工”不自动代表销售交付。新旧资料、操作人、时间、原因保存在工单及计划历史中；报工与状态变更追加现有 `production_events` 记录，可在事件中心追溯，原事件附件登记机制继续使用。下达/暂停通知工单负责人，异常/冲销通知工单及计划负责人并去重；事件、通知与业务写入处于同一事务，失败全部回滚。通知支持跳转计划、工单。常规新增与报工前端使用稳定UUID防重复，MCP重试也应复用同一个记录UUID。

本次仅提供本地代码、迁移与验收，不连接 ECS。已有数据库在同步本次代码且已完成 004–012 后，从项目根目录手动执行一次迁移：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/013_production_execution.sql
sudo docker restart python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-production-execution.json
```

迁移 013 前向扩展一期函数，请勿重复执行或修改已经执行过的迁移 012。新数据库按 Compose 初始化同一结构，无示例业务记录；产品更新说明需显式发布，重复发布不会重复发送。`production_execution.py` 须与后端入口一起部署，镜像和前端代理已包含新模块。

## 生产计划一期（迁移 012）

“计划管理 → 生产计划”提供订单驱动的单产品计划：自动编号、列表检索与状态/负责人/开工日期筛选、内嵌新增、详情、草稿编辑删除、确认、撤销确认、取消及关闭。同一订单可拆为多份计划。订单详情可进入该订单计划列表，计划可返回来源订单和固定 BOM 版本；理论用料复用已有 BOM 展开规则，不扣减库存，不生成工单或冒充实际进度。

仅新增 `public.production_plans` 一张业务表，外键关联 `orders`、`product_boms` 和 `auth.users` 负责账号，客户沿用来源订单。订单派生的产品、规格、单位及客户/数量/交期快照由数据库填入。BOM 可在草稿阶段留空，确认前必须选择；确认时校验启用状态、计划开工日有效性及产品、规格、单位、客户匹配。订单已指定 BOM 时须沿用该版本；已确认计划保留原版，后续停用不改写历史。

草稿不占用订单数量。已确认、已关闭计划累计数量不得超过订单数量；取消或撤销确认后释放占用；关闭仅结束计划管理，仍保留原数量占用，绝不等同报工完成或订单交付。已确认关键资料冻结，先撤销确认并填写原因再编辑；取消、关闭也须填原因，终态不可再编辑。只能删除草稿，任何来源订单有计划引用时不能直接删除。计划完工不得早于开工；晚于订单当前交期时，确认须填写延期风险原因，不改变订单交期。确认后的订单交期变化仍在列表/详情显示风险，原参考交期保留在计划快照/变更记录中。

数据库触发器共享前端、MCP 与直接 SQL 的业务规则。数量占用变化会锁定并更新来源订单的并发版本，常规事务串行检查剩余数量；可重复读事务冲突时要求重试，避免使用旧快照超排。订单有有效计划时不允许减少至累计安排量以下或更换产品、规格、单位、客户/BOM；取消订单前须先取消尚未关闭的已确认计划。负责人须为启用账号；后续停用账号不阻止历史计划关闭。每次变更追加保存前后资料、操作者、时间与原因，不能通过 MCP 覆盖变更历史。前端草稿按账号和标签页保存，并提供离开提醒、并发校验和新增请求去重。

新建数据库由 Compose 初始化 012，无示例记录。已有数据库先同步本次代码，确认已执行 004–011，然后在项目根目录手动执行一次：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/012_production_plans.sql
sudo docker restart python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-production-plans.json
```

`production_plan.py` 必须与 `server.py` 一起部署，Dockerfile 和前端同源代理已包含相应模块。通知发布命令可重复执行，不重复发送同一更新。本次开发及验证仅使用本地工程和独立测试库，未连接 ECS。

## 消息通知中心（迁移 011）

右上角铃铛提供产品更新、系统通知、业务通知三个分类及各类未读数量。登录后读取未读状态，页面可见时每分钟刷新摘要，返回窗口时也会刷新；点击消息查看完整正文并标记已读，也可将当前分类全部标记为已读。已读状态保存在数据库，按账号隔离，刷新、重新登录或更换浏览器不会重置。没有通知时显示空状态，不生成虚构业务提醒。

`auth.notifications` 保存发布内容，`auth.notification_reads` 保存账号阅读记录；两表不向通用业务 MCP/HTTP CRUD 开放。通知接口沿用登录会话、CSRF 校验和同源代理，只返回公开通知与发送给当前账号的通知。业务通知必须指定接收账号。当前仅实现通知投递和展示，不会自动产生订单预警或推送邮件。

本次仅在本地提供代码及迁移，部署由管理员手动完成。已完成迁移 004–010 的数据库在项目根目录执行一次：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/011_notifications.sql
sudo docker restart python-dev node-dev
sudo docker exec python-dev python notifications.py releases/2026-12-notifications.json
```

先同步本次代码（含 `notifications.py` 和 `releases` 目录），再执行以上命令。新建数据库由 Compose 初始化迁移 011；发布内容需显式执行发布命令。容器绑定源目录时可直接使用 `releases`；镜像部署也已包含首批发布文件，后续通知文件可同步到容器或另行挂载。首次发布后，每个账号都会收到“消息通知中心上线”的产品更新。

以后每次发布功能更新，在 `mcp-service/releases/` 新增一个 JSON 数组文件，使用新的稳定 `id`，部署时执行 `python notifications.py releases/<文件名>.json`。发布是一个事务，重复发布相同编号及内容不会重复通知；同一编号及接收范围的内容不得覆盖旧通知，更正内容须用新编号。发布命令仅由持有容器运维权限的管理员使用，不提供普通用户网页发布入口。

```json
[
  {"id":"release-2026-12-bom","category":"product","title":"产品BOM管理上线","body":"支持母子件明细、审核修订和用料展开。","page_name":"process.bom","record_id":"<真实BOM编号UUID>"},
  {"id":"maintenance-2026-12","category":"system","title":"计划维护通知","body":"填写真实维护时间、影响范围和恢复安排。"},
  {"id":"order-followup-001","category":"business","recipient":"zhangsan","title":"请跟进订单","body":"填写该账号负责的真实事项。","page_name":"sales.orders","record_id":"<真实订单号>"}
]
```

上方仅为格式示例，不会自动发布。`product`/`system` 默认面向全部账号，也可指定单个 `recipient`；`business` 必须指定现有启用账号。页面跳转只允许销售订单、产品报价、生产事件、产品 BOM、生产计划及生产工单，页面和记录编号须同时填写；使用 `page_name` / `record_id` 生成站内地址，不允许任意外部链接。消息正文按纯文本展示。

## 通用数据库服务

`mcp-service/server.py` 是服务入口，向 DSH 提供 MCP 工具，也向应用提供按 schema 和表名调用的 HTTP 接口；BOM 业务实现在 `product_bom.py`。工作台业务接口使用用户登录会话。

## 产品 BOM（迁移 010）

工艺管理的产品 BOM 使用“母件资料＋子件明细”的单据方式，参考 [Odoo 的 BOM 配置](https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/manufacturing/basic_setup/bill_configuration.html) 和 [Dynamics 365 的审核、启用与版本规则](https://learn.microsoft.com/en-us/dynamics365/supply-chain/production-control/bill-of-material-bom)。列表支持搜索、状态筛选和分页，表格下方新增；详情提供物料结构、用料汇总、历史版本和关联订单。

仅新增一张 `public.product_boms` 表：一行保存一个 BOM 版本，`components` JSONB 保存该版本的全部子件明细，整单原子保存。`customer_id` 外键关联客户档案，空值表示通用 BOM；`previous_version_id` 关联前版；订单新增 `orders.bom_id` 外键绑定具体版本。相关外键均有索引。现有产品管理仍未接入物料主数据，母件和子件沿用企业物料编码手工登记，不创建虚构产品或示例记录。

使用流程：新增草稿 → 编辑母件及子件 → 审核 → 启用。BOM 编号自动分配；审核后内容冻结，变更须填写原因修订为新草稿，旧版及其订单关联保持不变。复制会生成独立 BOM 编号。只允许删除草稿；停用版本可重新启用。同一母件编码（不区分大小写）、规格和适用客户只允许一个启用版本，须先停用旧版再启用新版；启用及订单新关联均检查北京时间的有效期。当前审核操作沿用平台现有登录权限，不新增岗位审批流。

支持最多 10 层、200 行子件，自制件在审核前须维护下级组成，禁止循环引用。顶层标准用量对应母件基准产量，下级标准用量对应 1 单位上级自制件。生产数量可独立展开：净用量＝上级需求倍数 × 标准用量；含损耗需求＝净用量 ×（1＋损耗率/100）＋固定损耗。固定损耗按每行每批计入，用量逐层向上取整至 6 位小数。汇总只计算末级物料，编码、名称、规格、类型、单位相同时合并，避免自制组件与其下级重复计数。可导出物料结构或汇总 CSV；不包含库存扣减、采购建议、单位换算或成本核算。

关联订单时校验未完成状态、产品名称、规格、单位和适用客户；已交付、已取消订单不可更换或解除 BOM。订单详情可返回关联版本，BOM 可打开销售订单。HTTP 业务接口、通用 MCP CRUD 和直接 SQL 共享数据库生命周期及关联约束；前端编辑保留现有草稿恢复、离开提醒与并发版本校验。

新数据库由 Compose 自动初始化此结构，不插入记录。已有数据库在项目根目录执行一次（须已完成迁移 004–009），随后部署本次代码并重启前后端，保留账号、DSH 配置和现有记录：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/010_product_boms.sql
sudo docker restart python-dev node-dev
```

`product_bom.py` 必须和 `server.py` 一起部署；Dockerfile 已包含该模块，Vite 增加 `/api/boms` 同源代理。迁移文件只执行一次，不应重复执行，也不应为升级删除数据卷。

## 业务数据一致性与编辑保护（迁移 008）

已有数据库必须先执行迁移，再部署新版后端与前端。先备份数据库，使用以下只读检查列出历史矛盾记录及不能唯一匹配的客户；检查脚本不会修改数据。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/checks/business_integrity.sql
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/008_business_integrity.sql
sudo docker restart python-dev node-dev
```

迁移新增订单的 `customer_id`、`customer_snapshot` 和 `source_quotation_item_id`。来源报价优先确定客户与成交时快照，其余历史订单仅按去除首尾空格后的企业全称唯一匹配；重名或未建档的订单保留原文、保持未关联，随后可在编辑订单中人工选择客户。不会自动创建客户或猜测交付日期。人工更换关联客户时，原始名称另存于快照并在订单详情中展示。新增订单必须选择客户档案，客户名称和快照由数据库生成；客户改名不改写历史订单。报价转单保留已接受版本的客户快照、负责人和每条产品来源，下单日期沿用报价日期，计划交付日期沿用报价交付日期。客户详情可跳转关联报价及订单，订单可返回客户档案和来源报价。

订单状态固定为待生产、生产中、待发运、已交付、已取消。已交付必须有实际交付日期，其他状态必须为空；计划、实际及预计交付日期不得早于下单日期。已交付或已取消订单若需恢复，须先保存为待生产。状态与日期约束使用 `NOT VALID` 保留原有矛盾记录，但新增和修改均受约束；历史数据须按真实情况人工核对后修正，不会由迁移静默改变业务状态。

报价规则下沉为数据库触发器：正式报价的内容与产品明细冻结，只能按合法状态流转；修订保留原版本，转单必须在同一事务中生成全部订单、双向来源关联和转单标记。通用 MCP 六工具保持不变，普通 CRUD 不能伪造转单或部分转单。多行事务由原业务报价接口执行。报价明细变化也更新主记录版本，防止旧表单覆盖 MCP 刚修改的产品。通用工具复用业务表单的字段验证，HTTP、MCP 与直接 SQL 均受数据库业务约束。

驾驶舱和工业大屏在生产指标及趋势旁标注“示例数据 · 非实时生产数据”；数据库订单指标显示读取时间（北京时间）和刷新/失败状态。全局底部不再固定显示“服务待接入”。示例数值未冒充真实生产数据。

客户、报价、订单、履约节点与跟进表单提供关闭、路由切换及浏览器离开保护。未提交内容保存在当前标签页的 `sessionStorage`，按账号和记录隔离，只有用户点击“恢复草稿”才会填回，保存成功即清除。基于旧记录版本的草稿不允许覆盖新版本。关闭标签页会失去该标签页草稿，浏览器存储不可用时仍可编辑并显示真实的丢失提示。AI 宽度、导航紧凑模式及展开分组保存到 `localStorage`；DSH 每次打开平台仍默认展开。列表原条件刷新保留上次内容并注明刷新或失败状态，切换条件会清空旧数据，避免错认记录。

人工修正历史数据后，可由管理员使用 `ALTER TABLE ... VALIDATE CONSTRAINT ...` 验证迁移中命名的约束；检查未通过前不应把历史数据视为已完成清洗。

回归测试见 [业务一致性测试说明](mcp-service/tests/README.md)。测试使用独立数据库，不连接运行中的业务库。

## 订单自动编号（迁移 009）

新建销售订单无需填写编号，数据库在实际保存时分配无字母前缀的 `年月日-流水号`（如 `20261211-000001`）。日期使用北京时间，流水号全局递增；回滚可能产生跳号，不会复用号码。前端新建请求省略 `order_id`，保存成功后显示返回编号；编辑订单时编号只读且保持不变。MCP 插入省略 `order_id`、报价转单使用同一数据库默认规则。

新建数据库通过 Compose 自动执行 `009_order_numbers.sql`。仅更新代码不会自动改变已有数据卷中的表默认值；运行中的数据库可执行下面的结构更新，不涉及历史数据清洗：

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/009_order_numbers.sql
sudo docker restart python-dev node-dev
```

## 销售订单详情与跟进

销售订单详情提供订单资料、履约进展、跟进记录三个页签。负责人和预计交期保存在原 orders 表，节点与跟进记录通过 order_id 关联。履约页按北京时间计算逾期天数及预计延期，展示来源报价和最近 20 条生产事件。业务人员可建立七个标准节点并登记计划与实际完成日期；交付完成节点直接使用订单实际交付日期和状态。

跟进记录保存沟通内容、当前问题、处理负责人、下一步和下次跟进时间。登录账号自动记录为操作人，支持编辑及完成跟进，已到期的待办显示提醒。跟进列表按 20 条分页。并发修改校验版本，新增重试采用同一个记录编号避免重复写入。

在项目根目录执行以下迁移后重启服务，新建数据库通过 Compose 初始化同一结构。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/007_order_workspace.sql
sudo docker restart python-dev node-dev
```

## 产品报价

报价功能使用 `quotations` 和 `quotation_items`，在项目根目录执行下列迁移后重启前后端服务。首次部署须已完成客户表迁移。新数据库通过 Compose 挂载同一迁移文件初始化。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/006_quotations.sql
sudo docker restart python-dev node-dev
```

报价流程为草稿、已报价、已接受或已拒绝，支持作废、创建修订版本和从已接受报价转订单。列表按客户、负责人、日期或状态筛选，可搜索主题与单号。报价保存客户资料快照。已报价版本保留当时内容，议价通过新草稿继续。

本期报价支持启用的币种及未税单价，不自动换汇。折后单价先保留四位小数，逐行未税金额、税额分别四舍五入到分，总额加上含税运费。打印按钮打开正式报价打印版，可在浏览器打印窗口保存为 PDF。

现有订单以一种产品一行保存，转单为每条报价明细生成一笔订单。订单金额保存折后未税商品金额；税额、运费及商务条款由原报价保留，生成订单的备注同时保存税率、交货地点、付款和技术要求。订单可通过报价明细关联查看。转单使用数据库事务和行锁，重复提交不会重复生成订单。为完整保存企业客户名称，迁移将订单的 customer 字段长度扩展为 200。

## 客户管理

客户管理使用独立的 `public.customers` 表。字段参考 [Dynamics 365 企业客户表](https://learn.microsoft.com/power-apps/developer/data-platform/reference/entities/account) 和 [HubSpot 企业资料字段](https://knowledge.hubspot.com/records/enrich-your-contact-and-company-data?project=cloud-farm-listed)，使用企业客户加主要联系人的单表结构。

| 字段范围 | 数据列 |
| --- | --- |
| 身份与分类 | customer_id、customer_code、customer_name、short_name、tax_id、status、industry、source、owner_name |
| 主要联系人 | contact_name、contact_title、phone、email、website |
| 地址 | country、province、city、address、postal_code、billing_address、shipping_address |
| 商务与维护 | payment_terms、credit_limit、annual_revenue、employee_count、remark、created_at、updated_at |

客户编号唯一，税号填写后也须唯一。金额字段单位为人民币元。页面支持分页、搜索、客户阶段筛选、新增、编辑、详情和确认删除。首次新增客户时只需填写客户编号与全称。已有订单中的客户名称字段继续按现有方式保存。

在项目根目录执行迁移后重启服务，再刷新前端。新建数据库会通过 Compose 初始化同一张表。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/005_customers.sql
sudo docker restart python-dev node-dev
```

## 登录与管理员分配账号

在已有 delivery_db 上执行认证表迁移，然后启动更新后的服务。新建数据库的 Compose 初始化流程会创建相同的表。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/004_user_auth.sql
sudo docker restart python-dev node-dev
sudo docker exec -it python-dev python server.py --manage-user create --username admin
```

命令会交互式要求输入两遍密码，密码至少 10 位。账号由持有服务器运维权限的管理员分配。当前所有启用账号具有工作台业务访问和订单维护权限。

```sh
sudo docker exec -it python-dev python server.py --manage-user create --username zhangsan
sudo docker exec -it python-dev python server.py --manage-user reset-password --username zhangsan
sudo docker exec -it python-dev python server.py --manage-user disable --username zhangsan
sudo docker exec -it python-dev python server.py --manage-user enable --username zhangsan
```

auth.users 保存 scrypt 密码哈希，auth.sessions 保存会话令牌哈希及 8 小时有效期。连续 5 次密码错误锁定 15 分钟。认证表由账号维护命令管理。浏览器会话通过 HttpOnly Cookie 传递，写操作校验 CSRF 令牌。

公网部署使用 HTTPS，并在 mcp-service/.env 中设置 `AUTH_COOKIE_SECURE=true` 后重新创建 python-dev。HTTP 本地或 SSH 隧道调试可使用默认值 false。前端通过同源 `/api/auth` 代理登录，DSH 的 MCP 连接继续使用现有容器内部地址。

`server.py` 对 DSH 注册六个通用工具：`list_tables`、`describe_table`、`query_table`、`insert_table_row`、`update_table_row`、`delete_table_row`。各工具的 `schema` 默认是 `public`，可显式指定其他业务 schema。`describe_table` 返回字段类型、主键、默认值和生成列信息。订单操作也通过这套工具执行。

| MCP 工具 | 参数示例 |
| --- | --- |
| `query_table` | `{"table":"orders","filters":{"status":"生产中"},"limit":20,"offset":0}` |
| `insert_table_row` | `{"table":"orders","values":{"customer_id":"<已存在的客户 UUID>","product":"球阀","quantity":1,"due_date":"2027-01-31"}}` |
| `update_table_row` | `{"table":"orders","filters":{"order_id":"<返回的订单编号>"},"values":{"unit_price":"125.5000"}}` |
| `delete_table_row` | `{"table":"orders","filters":{"order_id":"<返回的订单编号>"},"confirm":true}` |

查询每次返回 1–500 条以内的数据（默认上限 100），支持多个字段同时精确匹配。更新和删除按条件定位单条记录，多个条件可用于复合主键；多个匹配时不提交修改。插入时省略的字段由 PostgreSQL 应用默认值。JSONB 字段可以直接传 JSON 对象。

操作使用 `python-dev` 已配置的数据库角色，受 PostgreSQL 授权、外键、生成列及其他约束限制。已有数据库执行 `data-service/migrations/003_database_service_crud.sql` 后，`mcp_writer` 对订单、生产事件和事件附件均可增删改查。其他业务表在授予该角色相应权限后即可调用。

### 通用 HTTP 接口

容器内部地址为 `http://python-dev:8000/api/database/{schema}/{table}`。在后端配置独立的 `DATABASE_API_TOKEN` 后，每个请求使用 `Authorization: Bearer <token>`。带请求体的操作使用 `Content-Type: application/json`。DSH 通过现有 MCP 连接调用工具。

| 方法 | 对 `/api/database/public/orders` 的操作 |
| --- | --- |
| GET | 查询。可选参数 `filters` 为 URL 编码的 JSON 对象，另可传 `limit` 和 `offset`。 |
| POST | 新增。请求体为 `{"values":{"customer_id":"<已存在的客户 UUID>","product":"球阀","quantity":1,"due_date":"2027-01-31"}}`。 |
| PATCH | 修改。请求体为 `{"filters":{"order_id":"<返回的订单编号>"},"values":{"quantity":2}}`。 |
| DELETE | 删除。请求体为 `{"filters":{"order_id":"<返回的订单编号>"},"confirm":true}`。 |
