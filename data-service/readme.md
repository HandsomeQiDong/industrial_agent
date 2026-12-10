data-service/
├── compose.yaml    # PostgreSQL 容器部署配置
├── .env            # 环境变量及密码
├── schema.sql      # 数据库表结构、约束及索引
└── init.sh         # 数据库用户及权限初始化

已有数据库在项目根目录执行以下迁移，再重启更新后的 Python 后端。新建数据库会通过 schema.sql 创建相同的金额列。

```sh
sudo docker exec -i delivery-postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < data-service/migrations/001_order_amount.sql
sudo docker restart python-dev
```

`public.orders.amount` 的单位是元。数据库按数量乘单价逐笔四舍五入到分，修改数量或单价后自动重算。单价为空表示未报价，金额也为空。
