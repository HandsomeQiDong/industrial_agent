# 提前分配正式编号

## 使用规则

- 新建窗口先向服务端申请正式编号，再显示表单；不展示“正在生成”或“保存后生成”。失败时提示重试，窗口不打开。
- 编号灰色只读、可复制；保存和重试沿用同一编号。编号预留随本标签页草稿保存，恢复草稿不会换号。
- 取消新增允许跳号，编号不回收、不分配给其他记录。不承诺流水连续，也不改变现有编号格式。
- 编号日期取申请时的北京时间，跨天继续编辑保留原编号。编辑原记录不申请新编号；报价和BOM修订沿用原编号及版本规则。
- 草稿编号若已经使用或失效，先提示核对是否保存成功。用户可保留草稿，或明确确认清除草稿后重新新增，不自动丢弃输入或替换编号。

覆盖客户、销售订单、报价、BOM、产品/物料、生产计划、工单、货架、批次、库存单据、产品分类和参数模板。产品与库存物料继续共用身份及编号。

## 实现边界

`auth.number_reservations`单独保存编号、所属账号和消费状态，申请编号不新增空业务记录。预留不会自动到期，以便未保存草稿长期恢复；取消留下的号码允许空缺。

`POST /api/number-reservations`负责申请或核验已有预留。保存时通过`X-Number-Reservation`传递令牌，后端核对账号和业务类型；数据库触发器在原业务校验后采用预留编号，并在同一事务中标记已使用。保存事务失败会同时撤回消费状态，同一令牌不能重复建档。

保留原有业务约束、自动编号生成器及历史编号。没有表单预留的既有MCP/SQL创建方式继续自动编号，仍禁止手填或改号。只读用户不能申请编号，分类和模板预留仍限管理员。令牌保存在当前标签页草稿，不作为普通业务字段提交。

## 手动部署

仅在已完成004–023的环境执行024一次。同步前后端代码、迁移和发布文件，保留原环境配置；本次未连接ECS或执行生产迁移。

在ECS项目根目录安排停写，先备份：

```sh
sudo docker stop python-dev node-dev
sudo docker exec delivery-postgres sh -c \
'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
> before-number-reservations.dump
test -s before-number-reservations.dump
```

备份成功且非空再继续；已有同名备份时更换文件名。执行迁移：

```sh
sudo docker exec -i delivery-postgres sh -c \
'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
< data-service/migrations/024_number_reservations.sql
```

迁移成功后，当前源码挂载部署启动前后端：

```sh
sudo docker start python-dev node-dev
```

浏览器强制刷新，验证新增客户打开即有编号、保存编号相同、取消允许跳号和草稿恢复。镜像部署须按原Compose方式重建后端及前端，后端镜像须包含`number_reservations.py`；本次已同步Docker复制与忽略名单，无新增依赖或端口。

可选发布更新通知：

```sh
sudo docker exec python-dev python notifications.py releases/2026-12-reserved-numbers.json
```

新空库由Compose自动执行024。不要对已有库重复运行全部初始化或删除数据卷；升级失败时保持停写排查。需要回退时配套恢复已核验的部署前数据库备份与代码，先保留并核对升级后的新增业务记录。

## 本地验证

后端全量211项及最终编号专项22项通过；023→024升级比对42张既有表，数据保持。真实浏览器验证全部新建入口、初始只读编号、保存及恢复同号、延迟与失败时不打开窗口、已用草稿明确确认后处理；前端构建通过。独立界面收尾复核为ship，范围限于桌面浅/深色、移动截图及编号展示和预留交互组件。
