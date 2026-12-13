-- Run with all business writers stopped, before AND after migration 023.
-- Ignore only the eight new association/pricing columns; compare every old order value.
BEGIN TRANSACTION READ ONLY;
SELECT 'orders' AS object,count(*) AS records,
 md5(COALESCE(string_agg(md5((to_jsonb(t)-ARRAY['sales_order_id','line_number','pricing_mode','line_unit_price','discount_percent','tax_percent','line_net_amount','line_tax_amount'])::text),'' ORDER BY order_id),'')) AS digest FROM public.orders t
UNION ALL SELECT 'quotations',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY quotation_id),'')) FROM public.quotations t
UNION ALL SELECT 'quotation_items',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY item_id),'')) FROM public.quotation_items t
UNION ALL SELECT 'products',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY product_id),'')) FROM public.products t
UNION ALL SELECT 'product_boms',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY bom_id),'')) FROM public.product_boms t
UNION ALL SELECT 'production_plans',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY plan_id),'')) FROM public.production_plans t
UNION ALL SELECT 'production_work_orders',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY work_order_id),'')) FROM public.production_work_orders t
UNION ALL SELECT 'production_reports',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY report_id),'')) FROM public.production_reports t
UNION ALL SELECT 'production_events',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY event_id),'')) FROM public.production_events t
UNION ALL SELECT 'order_milestones',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY milestone_id),'')) FROM public.order_milestones t
UNION ALL SELECT 'order_followups',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY followup_id),'')) FROM public.order_followups t
UNION ALL SELECT 'inventory_items',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY item_id),'')) FROM public.inventory_items t
UNION ALL SELECT 'inventory_documents',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY document_id),'')) FROM public.inventory_documents t
UNION ALL SELECT 'inventory_balances',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY balance_id),'')) FROM public.inventory_balances t
UNION ALL SELECT 'inventory_ledger',count(*),md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY ledger_id),'')) FROM public.inventory_ledger t
ORDER BY object;
COMMIT;
