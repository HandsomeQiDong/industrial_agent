-- 新安装专用。DSH 只获得明确列出的业务写权限，不继承 ERP 的用户、会话或系统配置权限。
BEGIN;
GRANT INSERT, UPDATE, DELETE ON public.customers, public.quotations, public.quotation_items,
    public.order_milestones, public.order_followups, public.product_boms, public.products,
    public.production_plans, public.production_work_orders, public.production_reports,
    public.inventory_documents TO dsh_operator;
GRANT INSERT, UPDATE ON public.inventory_racks, public.inventory_items, public.inventory_batches,
    public.product_quality_policies, public.quality_lots, public.delivery_shipments, public.purchase_orders,
    public.technical_documents, public.work_order_costs TO dsh_operator;
GRANT UPDATE ON public.sales_order_headers TO dsh_operator;
GRANT USAGE ON SEQUENCE public.order_number_seq, public.product_bom_number_seq,
    public.production_plan_number_seq, public.production_work_order_number_seq,
    public.customer_number_seq, public.product_number_seq TO dsh_operator;
GRANT EXECUTE ON FUNCTION auth.base_data_default(TEXT), public.inventory_lock_for_write(),
    public.save_product_category(JSONB,UUID,BIGINT,UUID,TEXT,TEXT) TO dsh_operator;

-- 仅允许追加。失败事务不留下成功记录，不记录 SQL 正文、参数值或身份令牌。
CREATE TABLE public.dsh_operation_log (
    operation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    executed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    db_role NAME NOT NULL DEFAULT session_user,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    affected_id TEXT
);
REVOKE ALL ON public.dsh_operation_log FROM PUBLIC, mcp_writer, dsh_operator;
GRANT INSERT (actor, action, target, affected_id) ON public.dsh_operation_log TO dsh_operator;
COMMIT;
