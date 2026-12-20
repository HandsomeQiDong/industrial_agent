# 销售订单小数数量升级

销售订单的新增和编辑支持计量单位小数数量，最多6位小数，数量必须大于0，最大2147483647。重量单位包括克、千克、吨，也支持长度、面积和体积单位；件、套、箱等仍使用整数。切换单位不会自动截断或换算数量。报价来源订单继续保留成交快照和原有只读限制。

编辑窗口使用基础信息、产品明细、商务条款三张圆角卡片。数量与金额使用精确十进制计算，按原规则逐行四舍五入到分。

本次调整销售订单数量，不改变生产计划及报工的整数数量规则。需要按小数重量安排生产时，须另外扩展生产计量流程。

## 已有服务器升级

在项目根目录执行，前提是数据库已完成023及当前环境的后续升级。先备份数据库，再执行031，随后更新服务。031在事务内保留原订单编号、关联、金额表达式和销售视图权限，不会清空数据。此操作会短暂锁定订单表。

```sh
sudo docker compose -f db-server/compose.yaml exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > before-sales-decimals.dump
sudo docker compose -f db-server/compose.yaml exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db-server/migrations/031_sales_order_decimal_quantities.sql
sudo docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait
sudo docker compose -f frontend-server/compose.yaml up -d --force-recreate --wait
```

本地验收使用隔离数据库。源码修改不会自动更新服务器；只有重新构建容器而没有执行031时，小数数量仍无法保存。
