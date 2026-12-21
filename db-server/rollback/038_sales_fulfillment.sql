-- Use only in a maintenance window after a verified backup. Keep sales_events and preserve hold evidence.
BEGIN;
SELECT public.inventory_lock_for_write();
DROP TRIGGER sales_hold_document ON public.inventory_documents;
DROP TRIGGER sales_hold_order ON public.orders;
DROP FUNCTION auth.sales_stock_change();
DROP FUNCTION auth.allocate_sales_line(text,text);
DROP VIEW auth.sales_documents;
DROP VIEW auth.sales_lines;
DROP VIEW auth.sales_reserved;
DROP VIEW auth.sales_progress;
-- Archive under a unique name in auth so a later rollout can allocate new reservations.
DO $$
DECLARE backup text := 'sales_holds_038_' || txid_current();
BEGIN
 EXECUTE format('ALTER TABLE auth.sales_holds RENAME TO %I',backup);
 EXECUTE format('ALTER INDEX auth.sales_holds_product RENAME TO %I',backup||'_product');
 EXECUTE format('ALTER TABLE auth.%I RENAME CONSTRAINT sales_holds_pkey TO %I',backup,backup||'_pkey');
 RAISE NOTICE 'Preserved reservations in auth.%',backup;
END $$;
ALTER TABLE auth.sales_config DROP COLUMN require_trace;

CREATE OR REPLACE FUNCTION auth.sales_ready(pid uuid, pname text, model text, u text, cid uuid, requested uuid DEFAULT NULL)
RETURNS TABLE(manufacture boolean,bom uuid,process_ready boolean,stock numeric)
LANGUAGE sql STABLE AS $$
 SELECT coalesce((SELECT can_manufacture FROM products WHERE product_id=pid),true),
 (SELECT b.bom_id FROM product_boms b WHERE ((pid IS NOT NULL AND b.product_id=pid) OR
 (pid IS NULL AND b.product_id IS NULL AND b.product_name=pname))
 AND b.product_model=coalesce(model,'') AND b.unit=u AND (b.customer_id IS NULL OR b.customer_id=cid)
 AND (requested IS NULL OR b.bom_id=requested) AND b.status='已启用'
 AND (now() AT TIME ZONE 'Asia/Shanghai')::date BETWEEN coalesce(b.valid_from,'-infinity') AND coalesce(b.valid_to,'infinity')
 ORDER BY b.customer_id NULLS LAST,b.revision DESC,b.bom_id LIMIT 1),
 EXISTS(SELECT FROM technical_documents t WHERE t.product_id=pid AND t.kind='工艺路线' AND t.status='已发布'
 AND (now() AT TIME ZONE 'Asia/Shanghai')::date BETWEEN t.effective_from AND coalesce(t.effective_to,'infinity')),
 (SELECT sum(b.quantity) FROM inventory_items i JOIN inventory_balances b USING(item_id)
 WHERE i.product_id=pid AND i.unit=u AND i.is_active)
$$;

CREATE VIEW auth.sales_progress AS
SELECT o.order_id line_id,o.sales_order_id,o.line_number,o.product,o.product_id,o.product_model,o.unit,o.quantity,
 o.due_date,o.estimated_delivery_date,o.status,o.owner_name,o.customer_id,o.customer,o.order_date,
 p.plan_count,p.planned,p.finish_date,w.work_count,w.good,w.reports,s.shipped,s.signed,s.signed_date,
 greatest(o.updated_at,p.changed,w.changed,s.changed) changed,
 CASE WHEN o.status='已取消' THEN 6 WHEN s.signed>=o.quantity THEN 5
 WHEN s.shipped>=o.quantity THEN 4 WHEN w.good>=o.quantity THEN 3
 WHEN w.started OR w.good>0 THEN 2 WHEN p.plan_count>0 THEN 1 ELSE 0 END stage
FROM orders o CROSS JOIN LATERAL (
 SELECT count(*) FILTER(WHERE status<>'已取消') plan_count,
 coalesce(sum(quantity) FILTER(WHERE status IN ('已确认','已关闭')),0) planned,
 max(finish_date) FILTER(WHERE status IN ('已确认','已关闭')) finish_date,max(updated_at) changed
 FROM production_plans WHERE order_id=o.order_id
) p CROSS JOIN LATERAL (
 SELECT count(*) FILTER(WHERE w.status<>'已取消') work_count,coalesce(sum(t.good_quantity) FILTER(WHERE w.status<>'已取消'),0) good,
 bool_or(w.status IN ('生产中','已暂停','已完工')) started,coalesce(sum(r.n),0) reports,max(greatest(w.updated_at,r.changed)) changed
 FROM production_work_orders w JOIN work_order_totals t USING(work_order_id)
 CROSS JOIN LATERAL (SELECT count(*) n,max(reported_at) changed FROM production_reports WHERE work_order_id=w.work_order_id) r
 WHERE w.order_id=o.order_id
) w CROSS JOIN LATERAL (
 SELECT coalesce(sum(l.qty) FILTER(WHERE d.status='已过账'),0) shipped,
 coalesce(sum(x.signed_quantity) FILTER(WHERE x.status='已签收' AND d.status='已过账'),0) signed,
 max(x.signed_date) FILTER(WHERE x.status='已签收' AND d.status='已过账') signed_date,
 max(greatest(d.updated_at,x.updated_at)) changed
 FROM inventory_documents d LEFT JOIN delivery_shipments x ON x.document_id=d.document_id AND x.status<>'已作废'
 CROSS JOIN LATERAL (SELECT -sum(quantity) qty FROM inventory_ledger WHERE document_id=d.document_id AND reverses_id IS NULL) l
 WHERE d.order_id=o.order_id AND d.kind='销售出库'
) s;
GRANT SELECT ON auth.sales_progress TO mcp_writer;
COMMIT;
