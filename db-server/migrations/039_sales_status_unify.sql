BEGIN;
CREATE INDEX IF NOT EXISTS sales_followups_latest ON auth.sales_followups(customer_id, created_at DESC, id DESC);

-- Draft plans do not advance fulfillment. Keep the audit stage numbers stable.
CREATE OR REPLACE VIEW auth.sales_progress AS
SELECT o.order_id line_id,o.sales_order_id,o.line_number,o.product,o.product_id,o.product_model,o.unit,o.quantity,
 o.due_date,o.estimated_delivery_date,o.status,o.owner_name,o.customer_id,o.customer,o.order_date,
 p.plan_count,p.planned,p.finish_date,w.work_count,w.good,w.reports,s.shipped,s.signed,s.signed_date,
 greatest(o.updated_at,p.changed,w.changed,s.changed,received.changed) changed,
 CASE WHEN o.status='已取消' THEN 6 WHEN s.signed>=o.quantity OR (o.status='已交付' AND s.shipped=0) THEN 5
 WHEN s.shipped>=o.quantity THEN 4 WHEN w.good>=o.quantity AND w.open_count=0 THEN 3
 WHEN w.started OR w.good>0 THEN 2 WHEN p.planned>0 THEN 1 ELSE 0 END stage,w.scrap,w.open_count,coalesce(received.qty,0) received
FROM orders o CROSS JOIN LATERAL (
 SELECT count(*) FILTER(WHERE status<>'已取消') plan_count,
 coalesce(sum(quantity) FILTER(WHERE status IN ('已确认','已关闭')),0) planned,
 max(finish_date) FILTER(WHERE status IN ('已确认','已关闭')) finish_date,max(updated_at) changed
 FROM production_plans WHERE order_id=o.order_id
) p CROSS JOIN LATERAL (
 SELECT count(*) FILTER(WHERE w.status<>'已取消') work_count,coalesce(sum(t.good_quantity) FILTER(WHERE w.status<>'已取消'),0) good,
 count(*) FILTER(WHERE w.status NOT IN ('已完工','已取消')) open_count,
 coalesce(sum(t.scrap_quantity) FILTER(WHERE w.status<>'已取消'),0) scrap,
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
) s CROSS JOIN LATERAL (
 SELECT sum(g.quantity) qty,max(d.updated_at) changed FROM inventory_documents d
 JOIN production_work_orders wo USING(work_order_id) JOIN inventory_ledger g USING(document_id)
 JOIN inventory_items i ON i.item_id=g.item_id
 WHERE wo.order_id=o.order_id AND d.kind='生产入库' AND d.status='已过账'
 AND i.category='成品' AND g.reverses_id IS NULL
) received;


CREATE OR REPLACE VIEW auth.sales_lines AS
 SELECT p.*,o.status AS registered_status,o.actual_delivery_date AS registered_date,
 CASE WHEN p.stage=5 THEN coalesce(p.signed_date,o.actual_delivery_date) END AS actual_delivery_date,
 (ARRAY['待排产','已排产','生产中','待发运','已发运','已签收','已取消'])[p.stage+1] AS fulfillment_status,
 coalesce(h.quantity,0) AS allocated
 FROM auth.sales_progress p JOIN orders o ON o.order_id=p.line_id
 LEFT JOIN auth.sales_holds h ON h.line_id=p.line_id AND h.expires>=(now() AT TIME ZONE 'Asia/Shanghai')::date;

CREATE OR REPLACE VIEW auth.sales_documents AS
 SELECT d.order_id,d.pricing_mode,d.source_quotation_id,d.payment_terms,d.delivery_address,d.shipping_fee,d.remark,
 d.version,d.created_at,greatest(d.updated_at,x.changed) updated_at,d.created_by,d.updated_by,
 d.customer_id,d.customer_snapshot,d.customer,d.owner_name,d.order_date,d.items_count,d.quantity,d.unit,d.amount,d.tax_total,
 d.grand_total,d.product,d.product_model,
 (ARRAY['待排产','已排产','生产中','待发运','已发运','已签收','已取消'])[x.phase+1] AS status,
 d.due_date,d.estimated_delivery_date,CASE WHEN x.phase=5 THEN x.actual END AS actual_delivery_date,d.priority,d.is_key_order,
 x.signed,x.shipped
 FROM sales_order_register d CROSS JOIN LATERAL (
 SELECT min(stage) phase,max(changed) changed,max(actual_delivery_date) actual,sum(signed) signed,sum(shipped) shipped
 FROM auth.sales_lines WHERE sales_order_id=d.order_id) x;
COMMIT;
