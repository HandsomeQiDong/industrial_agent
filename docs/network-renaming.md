# 共享网络切换为 industrial-network

工程的6个服务统一使用外部共享网络 `industrial-network`。Compose 只引用这个网络，不负责创建或删除它。上传代码不会自动修改现有容器的网络，单独执行 `docker restart` 也不会应用新的 Compose 配置。

本次仅修改网络名称，不修改容器名、端口、数据卷、数据库账号或 MCP 连接地址。无需执行 SQL 或重新 build 镜像。已有服务切换时会短暂中断，请暂停业务操作。

## 1. 上传本地代码

同步6个服务目录中的 `compose.yaml`、两个 MCP 的依赖清单和 `deploy/mcp/` 共享脚本。保留服务器原有 `.env`、`storage`、数据卷及依赖目录。

## 2. 创建网络并检查配置

在服务器的项目根目录执行：

```bash
cd ~/delivery-ai
sudo docker network inspect industrial-network >/dev/null 2>&1 || sudo docker network create industrial-network

for folder in db-server db-mcp CLSP-mcp dsh frontend-server nginx-server; do
  sudo docker compose -f "$folder/compose.yaml" config --quiet || break
done
```

全部配置检查通过后再继续。数据库和 DSH 继续挂载原数据卷，尤其不要为了网络改名而修改 `POSTGRES_VOLUME_NAME`。

## 3. 按顺序重新创建容器

```bash
for folder in db-server db-mcp CLSP-mcp dsh frontend-server nginx-server; do
  sudo docker compose -f "$folder/compose.yaml" up -d --force-recreate --wait --wait-timeout 600 || break
done
```

任一步失败就停止处理，先检查对应服务日志，保留旧网络。顺序为数据库、业务服务及前端，最后重建 Nginx，使其重新解析前端容器地址。

## 4. 核对并清理旧网络

```bash
sudo docker network inspect industrial-network \
  --format '{{range .Containers}}{{println .Name}}{{end}}'
sudo docker ps
```

确认新网络包含 `postgres`、`db-mcp`、`clsp-mcp`、`dsh`、`frontend-server`、`nginx`。登录页面并核对原订单、库存数据及 MCP 连接正常后，再执行：

```bash
sudo docker network rm delivery-network
```

`delivery-network` 只作为本说明中的旧网络清理目标保留。网络仍有容器连接时，不要强制断开，先检查是否有服务遗漏。无需删除容器数据卷或执行网络全量清理。

## 回退

在6份 Compose 中将新网络名称恢复为原名称，确认原网络存在，再按第3步的顺序重新创建容器。数据库与 DSH 数据卷继续使用原配置。切换失败期间保留两个网络，直到所有服务恢复。
