BEGIN;
-- 客户档案的企业全称最长 200 字符，转单时完整保存客户名称。
ALTER TABLE public.orders ALTER COLUMN customer TYPE VARCHAR(200);
CREATE TABLE IF NOT EXISTS public.quotations (
    quotation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    quotation_number VARCHAR(40) NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
    title VARCHAR(200) NOT NULL,
    customer_id UUID NOT NULL REFERENCES public.customers(customer_id),
    customer_snapshot JSONB NOT NULL CHECK (jsonb_typeof(customer_snapshot) = 'object'),
    seller_name VARCHAR(200) NOT NULL,
    owner_name VARCHAR(100) NOT NULL,
    quote_date DATE NOT NULL,
    valid_until DATE NOT NULL CHECK (valid_until >= quote_date),
    delivery_date DATE NOT NULL,
    delivery_address TEXT NOT NULL DEFAULT '',
    payment_terms TEXT NOT NULL DEFAULT '',
    currency VARCHAR(3) NOT NULL DEFAULT 'CNY' CHECK (currency = 'CNY'),
    shipping_fee NUMERIC(16,2) NOT NULL DEFAULT 0 CHECK (shipping_fee >= 0),
    remark TEXT NOT NULL DEFAULT '',
    revision_reason TEXT NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT '草稿'
        CHECK (status IN ('草稿','已报价','已接受','已拒绝','已作废','已修订')),
    feedback TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    converted_at TIMESTAMPTZ,
    UNIQUE (quotation_number, revision)
);
CREATE TABLE IF NOT EXISTS public.quotation_items (
    item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    quotation_id UUID NOT NULL REFERENCES public.quotations(quotation_id) ON DELETE CASCADE,
    line_number INTEGER NOT NULL CHECK (line_number > 0),
    product VARCHAR(100) NOT NULL,
    product_model VARCHAR(100),
    dn VARCHAR(50),
    pressure VARCHAR(50),
    material VARCHAR(100),
    connection VARCHAR(100),
    actuator VARCHAR(100),
    technical_requirements TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit VARCHAR(20) NOT NULL DEFAULT '台',
    unit_price NUMERIC(16,4) NOT NULL CHECK (unit_price >= 0),
    discount_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (discount_percent BETWEEN 0 AND 100),
    tax_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (tax_percent BETWEEN 0 AND 100),
    net_amount NUMERIC(24,2) GENERATED ALWAYS AS
        (round(quantity * round(unit_price * (1 - discount_percent / 100), 4), 2)) STORED,
    tax_amount NUMERIC(24,2) GENERATED ALWAYS AS
        (round(round(quantity * round(unit_price * (1 - discount_percent / 100), 4), 2) * tax_percent / 100, 2)) STORED,
    generated_order_id VARCHAR(50) UNIQUE REFERENCES public.orders(order_id),
    UNIQUE (quotation_id, line_number)
);
CREATE INDEX IF NOT EXISTS quotations_customer ON public.quotations(customer_id, quote_date DESC);
GRANT SELECT ON public.quotations, public.quotation_items TO dsh_operator;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.quotations, public.quotation_items TO mcp_writer;
COMMIT;
