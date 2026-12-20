# Python 服务部署

`db-mcp` 和 `clsp-mcp` 共用 `python:3.11-slim`，各自只读挂载源码，分别使用 `db-python`、`clsp-python` 命名卷。其他四个服务沿用原镜像。此次切换不执行 SQL，不修改 PostgreSQL 数据卷、DSH 令牌、端口或网络。

## 已有 033 环境首次切换

同步 `db-mcp/`、`CLSP-mcp/` 和 **`deploy/mcp/`**，保留服务器上的环境文件、凭据和业务数据。CLSP 的 UID 10001 需要能读取启动脚本及 CLSP 源码。请勿放宽凭据文件权限。首次建库按 [033 初始化说明](dsh-database.md) 准备数据库和账号。

以下命令在 Linux 服务器项目根目录执行。先检查配置和下载镜像。可先在临时容器中准备依赖，避免下载期间中断旧服务。任一步失败，先排查该步，再继续。

```bash
test -f deploy/mcp/start.py
sudo docker compose -f db-mcp/compose.yaml config --quiet
sudo docker compose -f CLSP-mcp/compose.yaml config --quiet
sudo docker pull python:3.11-slim

# 首次切换可选。只初始化新依赖卷，检查导入后自动移除临时容器。
sudo docker compose -f db-mcp/compose.yaml run --rm --no-deps db-mcp \
  /usr/local/bin/python -I /opt/mcp/start.py -c 'import mcp, psycopg, pglast, dotenv'
sudo docker compose -f CLSP-mcp/compose.yaml run --rm --no-deps clsp-mcp \
  /usr/local/bin/python -I /opt/mcp/start.py -c 'import mcp, pyomo.environ, highspy, pandas, matplotlib'
```

确认当前无运行中的业务操作和求解任务，再依次切换。旧镜像可保留用于回退。

```bash
sudo docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait --wait-timeout 600
sudo docker compose -f CLSP-mcp/compose.yaml up -d --force-recreate --wait --wait-timeout 600
sudo docker exec db-mcp python server.py --help
sudo docker exec clsp-mcp python -c 'import os,sys; print(os.getuid(), sys.prefix)'
sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
```

两行镜像均应为 `python:3.11-slim`，状态为 healthy。CLSP 应显示 UID 10001 和卷内环境路径。db-mcp 探针检查 8000 端口，CLSP 检查 `/health`。还应在 DSH 中测试原连接，并从 ERP 打开一个业务列表核对数据库访问。

## 日常更新与恢复

- 只改源码或 `requirements.txt`，同步完整文件后执行 `sudo docker restart db-mcp` 或 `sudo docker restart clsp-mcp`。不要在同一卷上并发运行多个安装进程。
- 修改 Compose、环境变量或更新基础镜像后，重新执行对应服务的 `up` 命令。更新基础镜像前先执行上面的 `docker pull`。
- 若安装失败，查看 `sudo docker logs --tail 100 db-mcp` 或 `sudo docker logs --tail 100 clsp-mcp`，检查网络、磁盘和包源。db-mcp 默认使用清华镜像，CLSP 使用 PyPI。可通过各自 Compose 的 `PIP_INDEX_URL` 覆盖。例如镜像站尚未同步时，使用 `sudo env PIP_INDEX_URL=https://pypi.org/simple docker compose -f db-mcp/compose.yaml up -d --force-recreate --wait --wait-timeout 600`。
- 恢复上一个版本时一并恢复源码和锁定清单，再重启。安装中断不会覆盖当前环境。启动脚本不会用不匹配的旧依赖运行新代码。无需删除数据卷。

## 依赖维护

[启动脚本](../deploy/mcp/start.py) 对锁定清单、Python 版本、平台和 Debian 系统包信息计算指纹。相同时直接复用，变化时在另一个目录全新安装二进制包，`pip check` 通过后切换 `current` 链接。卷最多保留两套环境，安装时请预留临时空间。容器里的 `python` 命令也使用已切换的环境。

每个服务使用独立的 [Docker 命名卷](https://docs.docker.com/engine/storage/volumes/) 挂载到镜像已有的 `/var/tmp`。保留 Docker 的空卷初始化行为，让 CLSP 的普通用户能创建私有目录。请勿指定 `nocopy` 或以空的 root 专属目录替换挂载点。CLSP 的运行期 `/tmp` 仍为 128 MiB 内存文件系统。

直接依赖维护在各自的 `requirements.in` 中。在开发机使用 uv 生成 Linux x86_64、Python 3.11 的 `requirements.txt` 并一同提交。服务器只需 pip，无需安装 uv。其他平台应先验证二进制包兼容性。

```bash
for service in db-mcp CLSP-mcp; do
  uv pip compile "$service/requirements.in" --python-version 3.11 \
    --python-platform x86_64-manylinux_2_36 --only-binary :all: \
    --no-annotate --no-header --no-strip-extras -o "$service/requirements.txt" || break
done
```

审查版本差异后再发布。普通重启不主动升级版本。需要升级时可在生成命令中添加 `--upgrade-package 包名`。
