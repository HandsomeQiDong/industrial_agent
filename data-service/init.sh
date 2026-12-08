#!/bin/bash
set -e

psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    -v reader_password="$MCP_DB_PASSWORD" <<'SQL'

CREATE TABLE orders (
    order_id VARCHAR(50) PRIMARY KEY,
    customer VARCHAR(100) NOT NULL,
    product VARCHAR(100) NOT NULL,
    quantity INTEGER NOT NULL,
    due_date DATE NOT NULL,
    status VARCHAR(50) NOT NULL
);

INSERT INTO orders VALUES
('SO-001', '客户A', '球阀', 100, CURRENT_DATE - 2, '生产中'),
('SO-002', '客户B', '蝶阀', 200, CURRENT_DATE + 5, '待生产'),
('SO-003', '客户C', '闸阀', 50, CURRENT_DATE - 1, '已交付');

CREATE ROLE mcp_reader LOGIN PASSWORD :'reader_password';

GRANT CONNECT ON DATABASE delivery_db TO mcp_reader;
GRANT USAGE ON SCHEMA public TO mcp_reader;
GRANT SELECT ON orders TO mcp_reader;

ALTER ROLE mcp_reader SET default_transaction_read_only = on;

SQL
