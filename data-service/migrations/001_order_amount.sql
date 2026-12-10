-- 已有订单通过存储生成列自动计算金额，未报价订单保留 NULL。
ALTER TABLE public.orders
    ADD COLUMN IF NOT EXISTS amount NUMERIC(24, 2)
    GENERATED ALWAYS AS (round(quantity * unit_price, 2)) STORED;
