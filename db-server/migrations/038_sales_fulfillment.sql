BEGIN;
ALTER TABLE auth.sales_config ADD COLUMN require_trace boolean NOT NULL DEFAULT false;

-- Assess only active finished goods in the requested product and unit.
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
 WHERE i.product_id=pid AND i.unit=u AND i.is_active AND i.category='成品')
$$;

-- Serialize allocations with existing inventory postings. No historical lots or balances are rewritten.
CREATE TABLE auth.sales_holds (
 line_id text PRIMARY KEY, product_id uuid NOT NULL, unit text NOT NULL,
 quantity numeric(18,6) NOT NULL CHECK(quantity>0), expires date NOT NULL
);
CREATE INDEX sales_holds_product ON auth.sales_holds(product_id,unit,expires);
CREATE VIEW auth.sales_reserved AS
 SELECT product_id,unit,sum(quantity) reserved FROM auth.sales_holds
 WHERE expires >= (now() AT TIME ZONE 'Asia/Shanghai')::date GROUP BY product_id,unit;
GRANT SELECT ON auth.sales_holds,auth.sales_reserved TO mcp_writer;

CREATE FUNCTION auth.allocate_sales_line(line text, origin text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE o orders; previous auth.sales_holds; held numeric:=0; onhand numeric; used numeric; sent numeric;
 business_day date:=(now() AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
 PERFORM inventory_lock_for_write();
 SELECT * INTO previous FROM auth.sales_holds WHERE line_id=line;
 SELECT * INTO o FROM orders WHERE order_id=line;
 IF o.product_id IS NOT NULL AND o.status NOT IN ('已取消','已交付') AND o.due_date>=business_day THEN
  SELECT sum(b.quantity) INTO onhand FROM inventory_items i JOIN inventory_balances b USING(item_id)
   WHERE i.product_id=o.product_id AND i.unit=o.unit AND i.is_active AND i.category='成品';
  SELECT coalesce(sum(quantity),0) INTO used FROM auth.sales_holds
   WHERE product_id=o.product_id AND unit=o.unit AND line_id<>line AND expires>=business_day;
  SELECT coalesce(-sum(l.quantity),0) INTO sent FROM inventory_documents d JOIN inventory_ledger l USING(document_id)
   WHERE d.order_id=line AND d.kind='销售出库' AND d.status='已过账' AND l.reverses_id IS NULL;
  held:=greatest(0,least(o.quantity-sent,coalesce(onhand,0)-used));
 END IF;
 IF held=0 AND previous.line_id IS NULL THEN RETURN; END IF;
 IF (previous.product_id,previous.unit,previous.quantity,previous.expires) IS NOT DISTINCT FROM
    (o.product_id,o.unit,held,o.due_date) THEN RETURN; END IF;
 DELETE FROM auth.sales_holds WHERE line_id=line;
 IF held>0 THEN INSERT INTO auth.sales_holds VALUES(line,o.product_id,o.unit,held,o.due_date); END IF;
 INSERT INTO auth.sales_events(entity,ref,action,actor,detail) VALUES('line',line,'库存占用变更',
  coalesce(nullif(current_setting('app.actor',true),''),session_user),
  jsonb_build_object('before',coalesce(previous.quantity,0),'after',held,'source',origin,
    'product_id',coalesce(o.product_id,previous.product_id),'until',o.due_date,'previous',to_jsonb(previous)));
END $$;
REVOKE ALL ON FUNCTION auth.allocate_sales_line(text,text) FROM PUBLIC;
CREATE FUNCTION auth.sales_stock_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE line text;
BEGIN
 IF TG_TABLE_NAME='orders' THEN
  PERFORM auth.allocate_sales_line(coalesce(NEW.order_id,OLD.order_id),'订单'||TG_OP);
  RETURN NULL;
 END IF;
 IF NEW.status=OLD.status THEN RETURN NULL; END IF;
 IF NEW.kind='生产入库' AND NEW.status='已过账' AND EXISTS(
   SELECT FROM jsonb_array_elements(NEW.lines) r WHERE jsonb_array_length(coalesce(r->'inputs','[]'))=0
 ) AND (SELECT require_trace FROM auth.sales_config) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已启用投入追溯，请逐行分配投入批次后过账';
 END IF;
 IF NEW.kind='销售出库' THEN line:=NEW.order_id;
 ELSIF NEW.kind='生产入库' THEN SELECT order_id INTO line FROM production_work_orders WHERE work_order_id=NEW.work_order_id;
 END IF;
 IF line IS NOT NULL THEN PERFORM auth.allocate_sales_line(line,NEW.kind||NEW.document_number||NEW.status); END IF;
 IF EXISTS(SELECT FROM auth.sales_reserved r WHERE EXISTS(
    SELECT FROM inventory_ledger g JOIN inventory_items i USING(item_id)
    WHERE g.document_id=NEW.document_id AND i.product_id=r.product_id AND i.unit=r.unit)
   AND r.reserved>coalesce((SELECT sum(b.quantity) FROM inventory_items i JOIN inventory_balances b USING(item_id)
      WHERE i.product_id=r.product_id AND i.unit=r.unit AND i.is_active AND i.category='成品'),0)) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='可用库存不足，其他订单已占用，请先核对占用及批次';
 END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER sales_hold_order AFTER INSERT OR DELETE OR UPDATE OF product_id,unit,quantity,status,due_date ON orders
 FOR EACH ROW EXECUTE FUNCTION auth.sales_stock_change();
CREATE TRIGGER sales_hold_document AFTER UPDATE OF status ON inventory_documents
 FOR EACH ROW EXECUTE FUNCTION auth.sales_stock_change();

-- A completed report does not finish a work order. Cancelled lines never hold back the other lines.
CREATE OR REPLACE VIEW auth.sales_progress AS
SELECT o.order_id line_id,o.sales_order_id,o.line_number,o.product,o.product_id,o.product_model,o.unit,o.quantity,
 o.due_date,o.estimated_delivery_date,o.status,o.owner_name,o.customer_id,o.customer,o.order_date,
 p.plan_count,p.planned,p.finish_date,w.work_count,w.good,w.reports,s.shipped,s.signed,s.signed_date,
 greatest(o.updated_at,p.changed,w.changed,s.changed,received.changed) changed,
 CASE WHEN o.status='已取消' THEN 6 WHEN s.signed>=o.quantity OR (o.status='已交付' AND s.shipped=0) THEN 5
 WHEN s.shipped>=o.quantity THEN 4 WHEN w.good>=o.quantity AND w.open_count=0 THEN 3
 WHEN w.started OR w.good>0 THEN 2 WHEN p.plan_count>0 THEN 1 ELSE 0 END stage,w.scrap,w.open_count,coalesce(received.qty,0) received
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


CREATE VIEW auth.sales_lines AS
 SELECT p.*,o.status AS registered_status,o.actual_delivery_date AS registered_date,
 CASE WHEN p.stage=5 THEN coalesce(p.signed_date,o.actual_delivery_date) END AS actual_delivery_date,
 (ARRAY['未排产','已排产','生产中','已完工','已出库','已签收','已取消'])[p.stage+1] AS fulfillment_status,
 coalesce(h.quantity,0) AS allocated
 FROM auth.sales_progress p JOIN orders o ON o.order_id=p.line_id
 LEFT JOIN auth.sales_holds h ON h.line_id=p.line_id AND h.expires>=(now() AT TIME ZONE 'Asia/Shanghai')::date;

CREATE VIEW auth.sales_documents AS
 SELECT d.order_id,d.pricing_mode,d.source_quotation_id,d.payment_terms,d.delivery_address,d.shipping_fee,d.remark,
 d.version,d.created_at,greatest(d.updated_at,x.changed) updated_at,d.created_by,d.updated_by,
 d.customer_id,d.customer_snapshot,d.customer,d.owner_name,d.order_date,d.items_count,d.quantity,d.unit,d.amount,d.tax_total,
 d.grand_total,d.product,d.product_model,
 (ARRAY['未排产','已排产','生产中','已完工','已出库','已签收','已取消'])[x.phase+1] AS status,
 d.due_date,d.estimated_delivery_date,CASE WHEN x.phase=5 THEN x.actual END AS actual_delivery_date,d.priority,d.is_key_order,
 x.signed,x.shipped
 FROM sales_order_register d CROSS JOIN LATERAL (
 SELECT min(stage) phase,max(changed) changed,max(actual_delivery_date) actual,sum(signed) signed,sum(shipped) shipped
 FROM auth.sales_lines WHERE sales_order_id=d.order_id) x;
GRANT SELECT ON auth.sales_lines,auth.sales_documents TO mcp_writer;

-- Repair the read model from source documents, recording historical evidence once.
INSERT INTO auth.sales_events(entity,ref,action,actor,detail)
 SELECT 'line',line_id,'签收状态校正',session_user,jsonb_build_object('before',registered_status,
 'after',fulfillment_status,'signed_date',actual_delivery_date,'source','delivery_shipments','changed',changed)
 FROM auth.sales_lines f WHERE stage=5 AND signed_date IS NOT NULL
 AND NOT EXISTS(SELECT 1 FROM auth.sales_events e WHERE e.entity='line' AND e.ref=f.line_id AND e.action='签收状态校正');

-- Bring open orders under the same allocation policy, earliest commitment first.
SELECT auth.allocate_sales_line(line_id,'升级时核对未结订单')
 FROM auth.sales_lines
 WHERE stage<4 AND product_id IS NOT NULL AND due_date>=(now() AT TIME ZONE 'Asia/Shanghai')::date
 ORDER BY due_date,order_date,line_id;
COMMIT;
