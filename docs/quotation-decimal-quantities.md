# 报价小数重量：实现、升级与验收

## 根因与数量规则

本次没有调整报价布局。最终原生控件由 QuotationEditor 的 quantity 列交给 EditableDocumentTable 渲染，原先固定 type=number、step=1、min=1。实际浏览器复现：2.1 的 validity.stepMismatch 为 true；0.5 还触发 rangeUnderflow。后端 QuoteItem.quantity 及 quotation_items.quantity 也分别为 int、INTEGER，单改前端无法完整保存。

复用现有销售订单精度：orderQuantity.js、sales_orders.OrderQuantity 和迁移031均允许计量单位最多6位小数，最大2147483647，因此不降为建议的3位。单位判断使用018初始化且不可改写的 auth.base_data.code；当前这些编码恰为「千克」「克」等中文，并非按可翻译的界面标签判断。没有新增单位配置或双单位模型。

报价数量控件按单位动态使用原数量规则：千克等 min/step=0.000001；件、套、台等为1。输入以原始十进制字符串保存，切换单位只重校验、提示重新确认，保留原值。仍保留原生 required/min/max/step 校验。前端新增 quantityError，后端复用 Decimal 类型及单位校验，数据库使用无固定 scale 的 NUMERIC 加 CHECK，超精度直接拒绝，不用 NUMERIC(p,6) 静默舍入。

空白行和本地草稿规则保持；金额沿用现有 BigInt/Decimal/数据库生成列的计算和舍入，金额仍为两位。数量不使用金额格式化规则。

## 修改文件

| 文件 | 修改 |
| --- | --- |
| frontend-server/app/src/components/QuotationEditor.vue | 数量单元格使用现有插槽和动态单位规则，原始字符串输入与明确反馈；报价专用复制钩子处理重新打开的响应式产品快照 |
| frontend-server/app/src/utils/orderQuantity.js | 沿用原 quantityRules，新增不取整的十进制数量检查；其他调用方规则不变 |
| db-mcp/server.py | QuoteItem 使用现有 OrderQuantity，单位及精度校验；写入时用真实配置默认单位再检查 |
| db-server/migrations/032_quotation_decimal_quantities.sql | INTEGER扩为NUMERIC，6位精度和计件整数约束；保存并重建原金额生成表达式 |
| db-server/compose.yaml | 首次初始化按031后接入032；已有数据卷仍需手动迁移 |
| frontend-server/app/tests/quotation-quantity.test.js | 金额、精度、单位切换、打印模板回归 |
| db-mcp/tests/test_quotation_decimal_quantities.py | 新建编辑、修订、转单、默认单位、HTTP/MCP/SQL拒绝非法值 |
| frontend-server/app/UX-CONTRACT.md | 未占用的 UX-QUO-09至11及回归用例 |
| db-server/README.md | 新迁移与本文入口 |

复制验收另发现原有问题：编辑回显的产品快照含响应式对象，公共表格默认 structuredClone 无法复制。通过已有 copyRow 扩展点仅给报价提供深拷贝，保留数量字符串和独立快照，不修改公共组件默认行为。

## 已有库升级

仅修改本地源码，没有执行服务器部署。先备份并安排短暂维护窗口，确认031已执行，再执行032，最后更新后端与前端。032在事务内锁定报价明细表，保存并恢复生成表达式，不清空表、不改已有ID或报价状态。已有订单整数、历史快照及权限保留。首次创建库通过Compose初始化顺序执行。

在服务器项目根目录手动执行：

```sh
sudo docker compose -f db-server/compose.yaml exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > before-quotation-decimals.dump
# 若尚未执行031，先执行；已执行则可跳过。
sudo docker compose -f db-server/compose.yaml exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db-server/migrations/031_sales_order_decimal_quantities.sql
sudo docker compose -f db-server/compose.yaml exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db-server/migrations/032_quotation_decimal_quantities.sql
sudo docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait
sudo docker compose -f frontend-server/compose.yaml up -d --force-recreate --wait
```

代码更新不能替代数据库迁移。小数记录产生后不能直接把数量列改回INTEGER；如需回退，应使用升级前备份或另行处理小数记录，不能直接强转取整。

## 验收结果

本机隔离数据库：PostgreSQL19，127.0.0.1:55583/equipment_test；浏览器验收使用127.0.0.1:5193及本机测试后端8053。未连接ECS、DSH或现有业务库。

| 用例 | 结果与证据 |
| --- | --- |
| 2.1千克×11.50 | 通过：浏览器有效、stepMismatch=false，金额24.15，新建保存后重新编辑为2.1；API/数据库回归通过 |
| 42.4千克×11.50 | 通过：浏览器显示487.60，复制后仍42.4；自动化保存、修订、打印模板及实际转单接口保留42.4千克与487.60 |
| 0.5千克×11.50 | 通过：浏览器有效，金额5.75，保存后回显0.5；API回归通过 |
| 0.125千克×80 | 通过：浏览器金额10.00，保存后回显0.125；API回归通过 |
| 原有6位精度 | 通过：0.000001；API另验证2147483646.123456不经浮点转换或截断 |
| 超精度、零、负数 | 通过：浏览器提示数量无效；HTTP、MCP及直接SQL拒绝，原记录保持 |
| 小数切换计件、整数计件 | 通过：浏览器2.1仍保留且不合法；42.4切换件出现重新确认提示。改为2后可保存；API分别覆盖件、套、台 |
| 复制、草稿恢复、编辑 | 通过：修复已关联产品编辑后复制异常；本地草稿恢复保留42.4千克及另一行2件，保存重新打开正常 |
| 迁移兼容性 | 通过：隔离库执行两次032，历史记录及生成金额摘要、来源关联和表权限完全相同 |

前端 Node 测试40项通过，Vite正式构建通过；隔离库报价、销售订单、字典与业务完整性回归65项通过。测试依赖有一条已有Starlette/httpx弃用提示。初始原生步长故障与复制异常均已修复并复测，无遗留失败用例。

未执行：服务器迁移和部署、生产环境复验、实体打印机输出、浏览器打印对话框/PDF文件导出、浏览器界面的转单点击。打印模板内容与转单接口/数据库已自动化验证；JavaScript项目未配置独立类型检查命令。

## 实物套数与计价重量的边界

系统目前仅一个数量栏。按千克计价时直接填总重42.4，单价11.50，金额487.60；不能填单重21.2，也不能再乘2套。现有转单完整保留42.4千克及来源行，但不能结构化保存另一维度「2套」。生产计划与报工仍沿用原有整数数量流程，本次不自动从重量推算生产套数，也不扩展生产计量模型。
