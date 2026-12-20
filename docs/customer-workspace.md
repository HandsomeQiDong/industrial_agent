# 客户管理工作区优化与验收

## 功能变化

- 客户列表仅保留更多菜单，编辑移入菜单，删除独立分隔并保留确认及版本约束。客户名称为键盘可达入口，整行可进入详情；交互控件和文本选择不会触发行跳转。
- 搜索、客户阶段、行业、联系人及负责人筛选保持原接口；名称可升降序排序，默认仍按最近更新排序。页码、20/50/100条每页数量与排序写入URL，返回列表保留条件及滚动。导出使用相同筛选和排序。
- 客户详情使用 DocumentWorkspace 的 customer 变体。左侧紧凑显示返回、本页相邻记录和位置，单条时隐藏切换；最大化能隐藏平台侧栏，因此保留为右侧图标。其他模块继续沿用原布局。
- 摘要只显示客户全称、阶段、编号、负责人以及有权限的编辑、新建报价按钮。概览独立展示客户资料、主要联系人、整行地址和商务信息。桌面资料/联系人按55/45排列，窄屏单列，使用既有浅色和深色变量。
- 普通空字段隐藏，数值0正常显示；整栏为空时收缩。网站、年营业收入和员工人数归入客户资料，销售负责人只在摘要出现。电话、邮箱、税号和地址支持复制；网站仅允许HTTP(S)，联系电话和邮箱分别支持tel/mailto。补充入口复用原客户编辑器并定位字段。
- 报价及销售订单标签显示真实数量。报价按版本计数，销售订单按销售单据去重，不按产品明细重复计数。记录按客户ID和分页接口读取，打开标签才加载，切换客户中止旧请求、清空旧数据。空记录为紧凑状态，失败可重新加载。
- 从客户发起报价复用原报价编辑器、编号预留、字典与保存接口，自动带入客户、负责人、付款条件和交货地点；联系人及电话仍由后端按客户关联生成快照。客户未定义专属币种和税率，沿用已有报价默认规则，不增加数据字段。新建草稿按客户隔离。
- 只读角色隐藏更多操作、编辑、新建报价及补充入口，原服务端授权保持不变。标准订单显示含税总额，历史订单保留原货款口径，不推断历史税费。

## 修改文件

| 文件 | 用途 |
|---|---|
| `frontend-server/app/src/views/operations/CustomerManagement.vue` | 列表菜单、状态保留、客户摘要、卡片及业务标签 |
| `frontend-server/app/src/components/CustomerBusinessRecords.vue` | 客户关联报价与订单的真实分页、跳转、错误和空状态 |
| `frontend-server/app/src/components/common/CopyText.vue` | 复用图标按钮的复制及联系方式链接 |
| `frontend-server/app/src/utils/customerDetails.js` | 空值、地址组合、链接协议和行点击保护 |
| `frontend-server/app/src/components/CustomerEditor.vue`、`src/config/customers.js` | 已有字段重排、补充字段定位 |
| `frontend-server/app/src/views/operations/Quotations.vue`、`src/components/QuotationEditor.vue` | 客户发起报价的预填及客户草稿隔离 |
| `frontend-server/app/src/components/common/DocumentWorkspace.vue`、`IconButton.vue`、`ListWorkspace.vue` | 客户导航变体、按下状态、滚动及可选每页数量 |
| `frontend-server/app/src/composables/useRegister.js`、`useResource.js` | 可选URL分页、边界页同步、旧请求清理和错误恢复 |
| `db-mcp/server.py` | 客户列表容量及排序白名单、详情业务计数、导出排序 |
| `frontend-server/app/tests/customer-details.test.js`、`customer-register.test.js` | 地址、零值、链接安全、分页及请求竞争回归 |
| `db-mcp/tests/test_customer_workspace.py` | 真实关联计数、分页排序、非法参数及导出一致性 |
| `frontend-server/app/DESIGN.md`、`UX-CONTRACT.md` | 客户变体、公共能力归属与交互约定 |

## 验证结果

- 前端现有及新增Node测试37项通过，Vue/Vite生产构建通过；项目采用JavaScript，目前没有独立类型检查或格式化脚本。
- 本机隔离PostgreSQL的客户工作区、客户导出、报价客户同步及销售单据回归28项通过。保留一项既有Starlette测试客户端弃用警告。Python语法检查及 `git diff --check` 通过。
- 浏览器实际验证更多菜单编辑、删除确认取消、普通行进入详情、第2页及筛选排序返回、页容量切换、相邻记录和单条边界、编辑电话定位保存、复制、真实报价/订单标签和跨客户清理、关联订单跳转、客户发起并保存报价、联系人/电话/付款/地址关联、空和无匹配状态、键盘切换标签、只读用户、最大化、390px窄屏及深色模式。
- 在本机暂停测试后端，确认关联记录显示失败及重新加载；恢复测试后端后重试成功。正常路径未发现控制台错误。文字选择保护同时有单元测试，未通过浏览器自动模拟原生拖拽选中文字。
- 额外全工程设计规则严格扫描未通过。与本次修改前源码对照均为105项既有问题，本次增量为0。主要为既有原生日期/选择控件归属、表单原生校验及textarea约定，未为本次客户优化迁移全工程表单。
- 验收使用明确命名的本地测试夹具，无模拟数据进入生产页面，未连接ECS、现有业务库或DSH，未自动提交或部署。

## 上传和部署

本次没有新增依赖、数据模型或SQL迁移。需同时上传后端 `db-mcp/server.py` 和完整前端改动，避免只上传界面造成排序、每页数量及关联数量不匹配。不要覆盖服务器 `.env` 或数据卷。

按当前容器部署方式，在服务器项目根目录执行：

```bash
sudo docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait
sudo docker compose -f frontend-server/compose.yaml up -d --force-recreate --wait
```

如果服务器尚未切换共享网络，先按 [共享网络切换说明](network-renaming.md)完成 `industrial-network` 切换。部署后由负责人使用真实账号复核业务连通性；本地通过不代表服务器已更新。
