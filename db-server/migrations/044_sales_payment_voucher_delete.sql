BEGIN;
ALTER TABLE auth.sales_payment_vouchers
  ADD COLUMN IF NOT EXISTS deleted_at timestamptz,
  ADD COLUMN IF NOT EXISTS deleted_by text;
GRANT UPDATE (deleted_at, deleted_by) ON auth.sales_payment_vouchers TO mcp_writer;
COMMIT;
