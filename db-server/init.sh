#!/bin/bash
# 在 schema.sql 之后、业务迁移之前执行。两个应用账户互不继承。
set -eu
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${DB_PASSWORD:?DB_PASSWORD is required}"
: "${DSH_OPERATOR_PASSWORD:?DSH_OPERATOR_PASSWORD is required}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
if [ "$POSTGRES_PASSWORD" = "$DB_PASSWORD" ] || [ "$DSH_OPERATOR_PASSWORD" = "$DB_PASSWORD" ] || [ "$DSH_OPERATOR_PASSWORD" = "$POSTGRES_PASSWORD" ]; then
    echo "Database roles require distinct passwords" >&2
    exit 1
fi

psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v database_name="$POSTGRES_DB" <<'SQL'
\getenv writer_password DB_PASSWORD
\getenv operator_password DSH_OPERATOR_PASSWORD
BEGIN;
CREATE ROLE mcp_writer LOGIN PASSWORD :'writer_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE dsh_operator LOGIN PASSWORD :'operator_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE :"database_name" TO mcp_writer, dsh_operator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO mcp_writer, dsh_operator;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.orders, public.production_events,
    public.production_event_files TO mcp_writer, dsh_operator;
ALTER ROLE mcp_writer SET default_transaction_read_only = off;
ALTER ROLE dsh_operator SET default_transaction_read_only = on;
COMMIT;
SQL
