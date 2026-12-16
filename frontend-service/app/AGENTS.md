# 前端复用规范

新增或调整与客户管理类似的档案/列表页面时，默认复用
`src/components/common/ListWorkspace.vue`，接入说明和示例见
`docs/templates/list-workspace.md` 与 `src/templates/ListWorkspaceExample.vue`。
产品管理是该模板的复杂交互基准，客户管理是轻量档案示例，截图仅作为视觉参考，不能照搬其中的企业和客户数据。

- 模板负责标题、工具栏、可移除筛选条件、重置、数量、请求反馈、表底新增、分页和可选主从布局。复用 AddRecordRow、AppliedFilters、RowActions 与 SplitPane，批量能力按真实接口接入。
- 报价、订单、计划、工单和库存单据等详情较长的页面复用 `DocumentWorkspace` 与 `DocumentDrawer`。列表和单据分开显示，辅助信息放到右侧抽屉，技术参数使用 `DocumentSpecs`。具体接入见列表模板文档。
- 普通业务列表只保留表底 AddRecordRow，标题区不重复提供相同新增操作。导入和列设置使用工具栏右侧 toolbar-actions，特殊页面保留独有的创建入口。
- 页面负责真实 API、URL 查询、筛选声明、列定义、状态语义、权限、导出、详情和编辑器。
- 列筛选、重置、导出/刷新、状态和新增复用已有公共组件；不要复制客户页的整份 CSS 或另造相同控件。
- 导出必须接入真实能力才能显示；新增、编辑、删除保留原有权限和确认保护。
- 不将分析驾驶舱、排程等强制套入此模板；BOM 档案列表使用 ListWorkspace 的 resizable-detail，详情继续使用原 BomWorkspace 树形工作台和 SplitPane，不压缩成普通360px详情。
- 本目录约定不授予安装依赖、启动服务、访问远程环境或部署的权限，执行范围以用户当次授权及已有约束为准。
