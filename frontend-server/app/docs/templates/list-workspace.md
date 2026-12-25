# 客户管理式列表工作区模板

客户管理是列表基准，产品报价是独立详情基准；用户提供的截图确定布局与信息层级，源码确定实际尺寸、主题和交互。截图可能经过缩放，不按截图像素放大控件，也不把截图里的客户或企业数据作为默认内容。

## 何时使用

适合客户、供应商、物料等以“搜索/列筛选 → 查看列表 → 新增/编辑 → 查看详情”为主要任务的档案页面。不用于经营驾驶舱、排程、工艺画布等需要不同结构的场景。不创建额外的顶栏、侧栏、面包屑或全屏圆角容器，应用框架已提供这些区域。

## 结构与视觉

`ListWorkspace` 组织：单一页面标题 → 紧凑工具栏 → 请求反馈/业务表格 → 整行新增 → 分页；点击记录后在相同工作区切换到独立详情。

模板默认采用产品报价的圆角卡片样式。标题留在卡片外，工具栏、列表、新增和分页共用 `crm-register`，独立详情由 `DocumentWorkspace` 提供 `crm-detail`，无需额外嵌套卡片。卡片外观由 `platform.css` 控制，明细表和汇总区保留原有布局。

- 工具栏左侧为带可见标签的搜索、重置和真实结果数；导出、刷新在右侧，缺少真实导出回调时不显示导出。
- 表头使用辅助背景与次级文字。列筛选漏斗紧随列名，已应用条件高亮；输入先缓冲，确定或 Enter 后应用，取消不改变查询。
- 名称与编号双行；联系人与电话等从属信息双行；数量/金额右对齐。状态同时显示文字与语义色，不用颜色单独传达状态。
- 编辑/删除贴近对象，危险操作保留确认，写操作按现有权限控制。整行新增直接接续表格，不放在数据数组里，不参与统计、筛选、排序或分页。
- 表底是标准列表唯一新增入口。短列表紧接最后一行，长列表滚动时吸附在业务区底部。整行可点击，聚焦后按 Enter 或空格，列表中也可用 Alt + Insert。编辑输入、弹窗和隐藏列表不响应快捷键。
- 保留加载、无数据、无匹配结果、错误和重试；刷新保留数据时明确提示，不将旧数据伪装为新结果。
- 颜色/尺寸引用 tokens.css 与 sales-workspace.css，不为每个模块复制样式。现有基准为标题20px、正文13px、控件32px、表头34px、普通行38px；多行自然增高。深色与触控沿用全局变量。
- 详情采用自适应多列字段布局。700px以下取消表格右侧操作列固定以免遮挡。AI 展开后的容器宽度决定布局。

## 轻销售接入

`SalesLiteCustomers.vue` 与 `LightOrderList.vue` 示范独立布局下复用列表与详情。子路由使用 `selected` 打开单据。轻工作台沿用现有会话和草稿保护，编号预留可用 `useNumberReservation(kind, existing, close, { headers: salesLiteWriteHeaders() })`。省略第四个参数时沿用完整 ERP 行为。

`LightQuoteEditor.vue` 示范交易报价草稿接入。传给 `QuotationEditor` 的 `light` 用于固定客户并精简展示，`draftClient` 提供带请求头的 post、put 和 reservationConfig。复制时传 `copyFrom` 并留空 `quote`，保存为新的交易报价。完整 ERP 继续使用默认参数。

## 直接复用

组件：`src/components/common/ListWorkspace.vue`。

可复制的 Vue 示例：`src/templates/ListWorkspaceExample.vue`。它不注册路由、不发请求、不填充示例业务数据；父级提供真实数据及操作回调。列名与 id/name/code/status 为示例契约，接入时必须替换为实际 API 字段。

| 参数 | 约定 |
| --- | --- |
| title / registerLabel | 页面标题、列表区域可访问名称，必填 |
| hasData / loading / error | 是否已成功取得列表响应、请求中、错误字符串；不能用 items.length 判断 hasData，否则空列表会丢失反馈 |
| total / countUnit | 后端真实总数、业务计数单位，默认“条记录” |
| page / pageSize | 后端返回的当前页/页大小，超出一页时显示分页 |
| refresh | 远程列表传入刷新与失败重试回调，本地只读数据源可省略。传 `()=>refresh()`，避免把点击参数误作页码 |
| exportAction | 真实导出回调；没有则不传，模板不会模拟导出 |
| disabled / exportDisabled | 操作忙碌时禁用新增行、重置和数据按钮；仅禁用导出可使用 exportDisabled |
| filtersActive / resetFilters | 当前是否筛选、一次重置回调；没有筛选时可不传 resetFilters |
| createLabel | 新增行文案；不传则隐藏。AddRecordRow 保留全局 canWrite 权限控制；更细权限可由页面决定是否传文案 |
| initialRatio | BOM 分栏的列表初始占比，默认 40，范围 36 至 52 |
| detailActive / resizableDetail | 仅 BOM 等需要对照树节点的场景启用，分栏容器达到 1180px 时左右可调，较窄时上下排列 |
| tableHint | 窄屏滚动提示，传空字符串可隐藏 |

| 插槽/事件 | 用法 |
| --- | --- |
| selection | 已选条件之后、表格之前的批量操作区。没有选中项时隐藏 |
| filters | 搜索、业务筛选控件；模板自动追加重置、数量和数据操作，不要重复添加 |
| default | 原生 el-table 和 el-table-column，保留树表、排序、选择及各列的自定义能力，不转成固定列 schema |
| detail | 仅用于 BOM 等分栏工作台，普通详情放在外层 DocumentWorkspace 的 document 插槽 |
| dialogs | 页面原有编辑器/对话框；不放到 RequestState 内，避免加载时销毁未保存表单 |
| heading-actions | 确有必要的页面级操作，不重复放新增/刷新 |
| toolbar-actions | 列设置、导入等列表操作，位于导出和刷新之前 |
| create | 由表底整行新增触发，仅可写账号显示 |
| page-change | 新页码，连接现有 refresh(page) |

示例通过 selectedId 接收选择，select 事件提供记录，返回时传 null。父级用 `usePageQuery('record', { record:true })` 绑定选择标识。详情数据来自 data.selected，按 id 验证后才显示。

## 接入步骤

1. 保留原有 useRegister/useResource、usePageQuery、Pinia、权限和 API。仅将页面容器换为 ListWorkspace，查询数据通过上述参数传入。
2. 用 filters 插槽放搜索；用现有 ColumnFilter 放表头筛选。通过 useQueryFilterReset 声明全部关键词、列条件和空值标记，一次重置并由原查询机制回到第一页，保留详情选择等无关参数。
3. 保留表格 row-key、选中样式、行点击和键盘可达的名称按钮。列筛选刷新若需保留表头焦点，沿用 useRegister 的 retainData 配置，不由模板擅自决定缓存策略。
4. 将新增、分页、导出分别连接真实回调；异步回调需正确返回 Promise。删除确认、取消处理、版本参数、错误消息和导出取消仍由业务页面负责。
5. 将列表和 #document 放进 DocumentWorkspace，编辑器放在外侧，不复制客户专属联系人、阶段、接口或固定 URL；不得新增无真实能力的按钮。
6. 删除已被模板替代的标题/工具栏/计数/请求反馈/新增/分页 DOM，以及未使用的 import；业务字段、校验、权限与确认机制保持完整。

## 验证

静态检查 SFC 编译、引用和 diff；本轮不启动应用、不访问远程服务。部署后由负责人验证深浅主题、长文本、窄屏/AI 展开、键盘、请求状态、查询重置、导出、权限、创建和详情。静态通过不代表视觉或真实业务验收通过。

## 已接入的产品管理

`src/views/process/Products.vue` 使用与客户管理相同的 ListWorkspace：搜索、更多筛选、重置和数量在左，真实 CSV 导出和刷新在右；名称/编号双行，表头复用 ColumnFilter，表底新增和分页由模板提供。

产品特有的分类/类型、型号、单位、用途、启用状态及高级筛选保留原 URL 查询与缓冲应用机制。独立详情展示产品资料、库存资料与技术参数，关联业务和变更记录通过抽屉查看。详情加载、失败重试和未找到记录均有反馈，编辑入口沿用 canWrite。列表中已有的停用原因、引用后禁止删除和确认保护不变。详情导航、搜索尺寸与标题字级直接继承模板，不复制客户页 CSS。

部署后重点验证：高级筛选应用/取消、重置回到第一页、只读账号不出现新增/编辑/删除、详情空/错/加载、详情编辑、抽屉切换及关联业务分页、AI 展开后的窄容器适配。以上仍需人工运行验收。

## 已接入的产品 BOM

`src/views/process/ProductBoms.vue` 使用 ListWorkspace 管理标题、搜索、重置、计数、刷新、请求状态、表底新增与列表分页。单据状态移到表头 ColumnFilter，URL 的 category 查询保持原有语义；重置同时清除 keyword/category/customer，保留 BOM 选择。刷新保留表头和旧数据，并显示正在刷新提示，以保持列筛选焦点。

BOM 启用 resizable-detail，保留原 SplitPane 的拖动、方向键/Home/End 调整和窄容器上下适配；详情保留编号、版本、状态、产品档案跳转、编辑/审核/启用/停用/复制/修订/删除及原确认提示。BomWorkspace 的物料树、用料汇总、历史版本、关联订单及 CSV 导出不变；列表没有真实导出接口，因此不添加列表导出按钮。

部署后人工检查：状态筛选确定/取消/重置、客户限定条件、分页、URL直达详情、空/错/加载状态、分栏拖动与键盘、AI展开适配、只读权限及全部状态操作，核对四个标签页和明细CSV。此轮仅完成静态检查，不代表上述运行验收已通过。

## 独立详情与辅助抽屉

档案传入 `record`，导航显示上一条、下一条。单据默认显示上一单、下一单。打开记录新增浏览历史，同页连续浏览替换当前记录。返回时优先回到原列表历史项，外部直达则清除选择并留在本模块。关联标识可通过 `clear:['line','tab']` 同步清理。

`DocumentWorkspace` 的默认插槽放列表（含标题、筛选和分页），`#document` 放单据正文。编辑器留在组件外，列表隐藏时仍可打开。沿用 URL 的选择字段，切换单据只替换选择值，关闭时清除当前单据专属的行号及抽屉参数。传入本页 `rows` 和 `id-key`，仅在能定位当前记录时显示本页相邻单据。外部链接可以直接打开不在本页的单据。

报价与销售订单分别传入 `variant="quotation"` 和 `variant="sales-order"`，正文由业务页面组织同级卡片；未传 `variant` 的调用方仍使用默认单卡片，客户继续使用 `customer` 变体。

```vue
<DocumentWorkspace label="产品报价" :selected="selectedId" id-key="quotation_id"
  :rows="data?.items" :ready="Boolean(detail)" :busy="busy"
  :loading="loading" :error="error" @select="selectedId=$event" @retry="refresh()">
  <ListWorkspace ... />
  <template #document>
    <!-- 主信息、明细与汇总直接呈现 -->
    <DocumentDrawer :open="historyOpen" title="报价历史版本" @close="historyOpen=false">
      <!-- 历史版本读独立资源，不能重写主表筛选 -->
    </DocumentDrawer>
  </template>
</DocumentWorkspace>
```

保留列表数据时，`ready` 必须检查已返回的单据 ID 与当前选择一致。切换时关闭原抽屉，忽略已取消的请求。宽表格抽屉使用 `wide`。抽屉触发的编辑窗口挂到 body，保留权限和未保存保护。采购订单通过 `orders` 接收只读数据，缺少数据源时明确提示待接入，不展示虚构记录。

## 报价列表与详情

产品报价使用 DocumentWorkspace 包裹 ListWorkspace，顶部仅保留搜索、重置、结果数和刷新。客户/负责人、状态、报价日期在对应表头通过 ColumnFilter 筛选；客户与日期使用缓冲值，应用后更新原 URL 条件，取消不提交。日期允许单边范围，原生日期约束保留，重置全部条件但保留详情选择。

标题区展示主题、状态、操作、客户、单号、版本与含税总额。商务条款与反馈只显示已填写内容。历史版本在独立抽屉按单号精确匹配，按版本倒序排列。DocumentSpecs 对短规格直接展示，长规格及说明放入抽屉，保留数值 0 和布尔值 false，跳过空字段。所有操作沿用原有状态与权限条件。

金额直接读取原未税/税额/运费/总额字段，产品明细后紧接汇总；桌面汇总使用底部 sticky、窄容器恢复普通文档流。打印使用原 printQuotation，不因屏幕收起字段而删减打印数据。部署后需人工验证长表、深浅主题、AI展开、筛选键盘焦点、客户选项加载失败、金额栏不遮挡滚动末行和六种报价状态下的原操作。

## 产品及物料分类工作台

在基础数据中按需挂载 `ProductClassifications`。目录保留树形选择，用 `RowActions` 触发编辑、启停、调类和版本记录，引用与历史使用 `DocumentDrawer`。新增时传入可用上级的 `parentId`，编辑时传入完整 `category`。仅启停入口传 `toggleStatus`，它只预选相反状态，未传时沿用原值。普通编辑和启停都需通过原表单保存。示例见 [分类工作台](../../src/views/system/ProductClassifications.vue)。

```vue
<ProductCategoryEditor v-if="editing" :category="selected" :toggle-status="changingStatus"
  @close="editing=false" @saved="saved" />
```
