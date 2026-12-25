BEGIN;
-- 凭证是订单附件，不自动创建财务收款记录。
CREATE TABLE IF NOT EXISTS auth.sales_payment_vouchers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id varchar(50) NOT NULL REFERENCES public.sales_order_headers(order_id),
  file_name varchar(200) NOT NULL CHECK (length(file_name) BETWEEN 1 AND 200),
  file_type text NOT NULL CHECK (file_type IN ('application/pdf','image/png','image/jpeg')),
  content bytea NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 5242880),
  uploaded_by text NOT NULL,
  uploaded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS sales_payment_vouchers_order ON auth.sales_payment_vouchers(order_id,uploaded_at DESC,id DESC);
GRANT SELECT, INSERT ON auth.sales_payment_vouchers TO mcp_writer;
COMMIT;
