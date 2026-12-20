BEGIN;
CREATE TABLE IF NOT EXISTS public.customers (
    customer_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_code VARCHAR(50) NOT NULL UNIQUE CHECK (btrim(customer_code) <> ''),
    customer_name VARCHAR(200) NOT NULL CHECK (btrim(customer_name) <> ''),
    short_name VARCHAR(100),
    tax_id VARCHAR(50) UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT '潜在客户'
        CHECK (status IN ('潜在客户', '合作客户', '暂停合作', '流失客户')),
    industry VARCHAR(100),
    source VARCHAR(100),
    owner_name VARCHAR(100),
    contact_name VARCHAR(100),
    contact_title VARCHAR(100),
    phone VARCHAR(50),
    email VARCHAR(254),
    website VARCHAR(500),
    country VARCHAR(100),
    province VARCHAR(100),
    city VARCHAR(100),
    address TEXT,
    postal_code VARCHAR(20),
    billing_address TEXT,
    shipping_address TEXT,
    payment_terms VARCHAR(100),
    credit_limit NUMERIC(18, 2) CHECK (credit_limit >= 0),
    annual_revenue NUMERIC(18, 2) CHECK (annual_revenue >= 0),
    employee_count INTEGER CHECK (employee_count >= 0),
    remark TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
COMMENT ON TABLE public.customers IS '企业客户档案，主要联系人保存在同一档案中';
COMMENT ON COLUMN public.customers.customer_code IS '客户编号';
COMMENT ON COLUMN public.customers.customer_name IS '客户企业全称';
COMMENT ON COLUMN public.customers.tax_id IS '统一社会信用代码或税号，未知时为空';
COMMENT ON COLUMN public.customers.owner_name IS '销售负责人姓名';
COMMENT ON COLUMN public.customers.credit_limit IS '信用额度，人民币元';
COMMENT ON COLUMN public.customers.annual_revenue IS '客户年度营业收入，人民币元';
CREATE INDEX IF NOT EXISTS idx_customers_status ON public.customers(status);
CREATE OR REPLACE FUNCTION public.touch_customer_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = clock_timestamp();
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS customers_updated_at ON public.customers;
CREATE TRIGGER customers_updated_at BEFORE UPDATE ON public.customers
    FOR EACH ROW EXECUTE FUNCTION public.touch_customer_updated_at();
GRANT SELECT ON public.customers TO dsh_operator;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.customers TO mcp_writer;
COMMIT;
