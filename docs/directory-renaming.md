# 目录与容器重命名部署

> 历史版本说明。033 三角色空库重建使用新的外部卷和独立令牌，详见[当前部署步骤](dsh-database.md)。

本次统一目录和容器名称。已有环境需要重新创建相关容器，单独执行 `docker restart` 不会更新容器名称和代码挂载路径。目录更名不需要执行新的 SQL。

| 原目录 | 当前目录 | 当前容器 |
|---|---|---|
| data-service | db-server | postgres |
| mcp-service | db-mcp | db-mcp |
| frontend-service | frontend-server | frontend-server |
| nginx-service | nginx-server | nginx |
| CLSP | CLSP-mcp | clsp-mcp |

## 已有 ECS 环境

以下命令在同一个 ECS 终端、项目根目录执行。先完成备份，再停止旧服务、同步代码和启动新容器。部署期间暂停业务操作。

### 1. 在旧容器仍运行时确认实际数据卷并备份

```bash
cd ~/delivery-ai
mkdir -p backups
export POSTGRES_VOLUME_NAME="$(sudo docker inspect delivery-postgres --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}')"
test -n "$POSTGRES_VOLUME_NAME" || { echo '未识别到原数据库命名卷，请核对原挂载方式'; exit 1; }
sudo docker volume inspect "$POSTGRES_VOLUME_NAME" >/dev/null
backup_file="backups/before-directory-renaming-$(date +%Y%m%d-%H%M%S).dump"
sudo docker exec delivery-postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "$backup_file"
test -s "$backup_file" || exit 1
printf '原数据库卷：%s\n' "$POSTGRES_VOLUME_NAME"
```

旧容器名只在本节切换命令中使用。如果原部署使用绑定目录而非命名卷，应保留原绑定目录，不能套用命名卷配置。

### 2. 停止旧服务并同步代码

```bash
sudo docker stop nginx node-dev python-dev delivery-postgres
```

同步最新代码与目录。保留各服务的 `.env`、前端 `app/node_modules`、`storage` 和数据库卷。不要将本地环境文件覆盖到 ECS。

将上一步确认的实际卷名写入 `db-server/.env` 的 `POSTGRES_VOLUME_NAME`。Compose 默认兼容原目录生成的 `data-service_postgres-data`，如原部署使用了 `-p` 或自定义卷名，必须使用实际卷名。

`postgres-data` 现声明为外部卷。配置的卷不存在时，启动会直接失败，不会悄悄创建空库。此声明也避免 Compose 的 `down -v` 管理该卷。

### 3. 重新创建服务

旧 Nginx 容器名仍为 `nginx`，先将已停止的旧容器改名，保留用于回退。下列改名仅执行一次。

```bash
sudo docker rename nginx nginx-before-directory-renaming
sudo docker network inspect industrial-network >/dev/null 2>&1 || sudo docker network create industrial-network
sudo env POSTGRES_VOLUME_NAME="$POSTGRES_VOLUME_NAME" \
  docker compose -f db-server/compose.yaml up -d
sudo docker exec postgres sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

确认数据库就绪、原有表和业务记录存在，再继续启动业务服务。

```bash
sudo docker compose -f db-mcp/compose.yaml up -d --build
sudo docker compose -f frontend-server/compose.yaml up -d
sudo docker compose -f nginx-server/compose.yaml up -d
sudo docker logs --tail 50 db-mcp
sudo docker logs --tail 50 frontend-server
```

旧容器保持停止状态，避免旧数据库和新数据库同时使用同一个数据卷，也避免前端争用 5173 端口。不要用旧 Compose 目录启动旧服务。确认新环境稳定前保留备份和旧容器；回退时必须先停止新服务，再恢复旧代码路径及旧容器，不能同时运行两个数据库实例。

DSH 中的数据库 MCP 连接地址改为 `http://db-mcp:8000/mcp`，原 `http://python-dev:8000/mcp` 不再适用。DSH 自身和 CLSP 的容器名、数据卷保持原值。如果原数据库主机配置为 `delivery-postgres`，将 `db-mcp/.env` 的 `DB_HOST` 改为 `postgres`。

### 4. 部署核对

```bash
sudo docker inspect postgres --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
sudo docker ps
```

数据库挂载卷必须与切换前一致。登录后核对原账号、订单和库存记录，再恢复业务操作。

## 全新安装

确认是全新环境后，显式创建新卷，并在 `db-server/.env` 设置对应名称。

```bash
sudo docker volume create industrial-agent-postgres
# db-server/.env 中设置 POSTGRES_VOLUME_NAME=industrial-agent-postgres
sudo docker network inspect industrial-network >/dev/null 2>&1 || sudo docker network create industrial-network
sudo docker compose -f db-server/compose.yaml up -d
```

外部卷首次初始化时自动执行 Compose 挂载的初始化脚本和迁移。已有数据库不应重跑全部迁移，也不应通过创建新卷完成重命名。
