BEGIN;
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS owner_name VARCHAR(100);
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS estimated_delivery_date DATE;

CREATE TABLE IF NOT EXISTS public.order_milestones (
    milestone_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id VARCHAR(50) NOT NULL REFERENCES public.orders(order_id),
    stage_code VARCHAR(30) NOT NULL,
    stage_name VARCHAR(100) NOT NULL,
    position INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT '未开始'
        CHECK (status IN ('未开始','进行中','已完成','不适用')),
    planned_date DATE,
    actual_date DATE,
    remark TEXT NOT NULL DEFAULT '',
    updated_by VARCHAR(100) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(order_id, stage_code),
    CHECK ((status = '已完成' AND actual_date IS NOT NULL) OR
           (status <> '已完成' AND actual_date IS NULL))
);
CREATE TABLE IF NOT EXISTS public.order_followups (
    followup_id UUID PRIMARY KEY,
    order_id VARCHAR(50) NOT NULL REFERENCES public.orders(order_id),
    content TEXT NOT NULL CHECK (btrim(content) <> ''),
    issue TEXT NOT NULL DEFAULT '',
    owner_name VARCHAR(100) NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    next_followup_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT '待跟进' CHECK (status IN ('待跟进','已完成')),
    created_by VARCHAR(100) NOT NULL,
    updated_by VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    CHECK ((status = '已完成' AND completed_at IS NOT NULL) OR
           (status = '待跟进' AND completed_at IS NULL))
);
CREATE INDEX IF NOT EXISTS order_followups_order_time ON public.order_followups(order_id, created_at DESC);
CREATE INDEX IF NOT EXISTS order_followups_due ON public.order_followups(next_followup_at) WHERE status='待跟进';
GRANT SELECT ON public.order_milestones, public.order_followups TO dsh_operator;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.order_milestones, public.order_followups TO mcp_writer;
COMMIT;
