#!/usr/bin/env bash
# Run explicitly on the ECS host, never from an application startup command.
set -euo pipefail
umask 077

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd -- "$script_dir/../.." && pwd)"
backup_dir="$(dirname -- "$project_dir")/delivery-ai-backups"
mkdir -p -- "$backup_dir"
backup_file="$backup_dir/public-before-clear-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
paused_services=()

restore_services() {
    if ((${#paused_services[@]})); then
        sudo docker start "${paused_services[@]}" >/dev/null || {
            printf '请手工启动服务：%s\n' "${paused_services[*]}" >&2
            return 1
        }
    fi
}
trap restore_services EXIT

# Stop only services which were running, and restore their original running state.
for service in python-dev node-dev; do
    running="$(sudo docker inspect --format '{{.State.Running}}' "$service")"
    if [[ "$running" == true ]]; then
        paused_services+=("$service")
        sudo docker stop "$service" >/dev/null
    fi
done

printf '正在备份 public 到：%s\n' "$backup_file"
sudo docker exec delivery-postgres sh -eu -c \
    'exec pg_dump --format=custom --schema=public --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
    > "$backup_file"
test -s "$backup_file"

# ON_ERROR_STOP aborts the transaction on any error. No CASCADE or identity reset.
sudo docker exec -i delivery-postgres sh -eu -c \
    'exec psql -X -v ON_ERROR_STOP=1 --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
    < "$script_dir/clear_public_records.sql"

printf 'public 业务记录已清空。auth、DSH 卷与编号序列保持原样。备份：%s\n' "$backup_file"
