BEGIN;
CREATE TABLE auth.sales_config (
 id boolean PRIMARY KEY DEFAULT true CHECK(id), validity_days int NOT NULL DEFAULT 30 CHECK(validity_days BETWEEN 1 AND 3650),
 lead_days int CHECK(lead_days BETWEEN 1 AND 3650), tax numeric(5,2) CHECK(tax BETWEEN 0 AND 100),
 discount_limit numeric(5,2) CHECK(discount_limit BETWEEN 0 AND 100),
 require_bom boolean NOT NULL DEFAULT false, auto_plan boolean NOT NULL DEFAULT false,
 industries text[] NOT NULL DEFAULT '{}', sources text[] NOT NULL DEFAULT '{}'
);
INSERT INTO auth.sales_config DEFAULT VALUES;
CREATE TABLE auth.sales_prices (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), product_id uuid NOT NULL REFERENCES products,
 customer_id uuid REFERENCES customers, segment text, currency text NOT NULL,
 price numeric(16,4) CHECK(price>=0), floor_price numeric(16,4) CHECK(floor_price>=0),
 tax numeric(5,2) CHECK(tax BETWEEN 0 AND 100),
 UNIQUE NULLS NOT DISTINCT(product_id,customer_id,segment,currency)
);
CREATE TABLE auth.sales_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, entity text NOT NULL, ref text NOT NULL,
 action text NOT NULL, actor text NOT NULL, detail jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX sales_events_lookup ON auth.sales_events(entity,ref,id DESC);
CREATE TABLE auth.quote_shares (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), quotation_id uuid NOT NULL REFERENCES quotations,
 token_hash text NOT NULL UNIQUE, recipient text NOT NULL, snapshot jsonb NOT NULL,
 pdf bytea NOT NULL, pdf_hash text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX quote_shares_lookup ON auth.quote_shares(quotation_id,created_at DESC);
CREATE TABLE auth.sales_followups (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), customer_id uuid NOT NULL REFERENCES customers,
 note text NOT NULL, owner_name text NOT NULL, next_date date, status text NOT NULL,
 actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE auth.sales_entries (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), order_id text NOT NULL REFERENCES sales_order_headers,
 kind text NOT NULL CHECK(kind IN ('合同','收款计划','回款','发票')),
 number text NOT NULL, amount numeric(18,2) NOT NULL CHECK(amount>0), business_date date NOT NULL,
 note text NOT NULL, actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(kind,number)
);
CREATE TABLE auth.sales_contracts (
 entry_id uuid PRIMARY KEY REFERENCES auth.sales_entries, seller text NOT NULL, buyer text NOT NULL,
 terms text NOT NULL, attachment bytea CHECK(octet_length(attachment)<=5242880)
);
GRANT SELECT,INSERT ON auth.sales_contracts TO mcp_writer;
CREATE VIEW auth.sales_records AS SELECT e.*,a.seller,a.buyer,a.terms,a.attachment IS NOT NULL AS attached
 FROM auth.sales_entries e LEFT JOIN auth.sales_contracts a ON e.id=a.entry_id;
GRANT SELECT ON auth.sales_records TO mcp_writer;
CREATE INDEX sales_entries_lookup ON auth.sales_entries(order_id,kind);
CREATE TABLE auth.sales_actions (
 quotation_id uuid PRIMARY KEY REFERENCES quotations ON DELETE CASCADE,
 snapshot jsonb NOT NULL, approved boolean NOT NULL DEFAULT false, reason text NOT NULL DEFAULT ''
);
GRANT SELECT,UPDATE ON auth.sales_config TO mcp_writer;
GRANT SELECT,INSERT,UPDATE,DELETE ON auth.sales_actions,auth.sales_prices TO mcp_writer;
GRANT SELECT,INSERT ON auth.sales_entries,auth.sales_followups,auth.sales_events,auth.quote_shares TO mcp_writer;

CREATE VIEW auth.sales_balances AS
SELECT d.order_id,d.customer_id,d.customer,d.payment_terms,d.status,d.grand_total,
 coalesce(d.grand_total,d.amount) AS total, f.paid,f.invoiced,
 greatest(0,coalesce(d.grand_total,d.amount)-f.paid) AS outstanding,
 greatest(0,f.due-f.paid) AS overdue
FROM sales_order_register d CROSS JOIN LATERAL (
 SELECT coalesce(sum(amount) FILTER(WHERE kind='回款'),0) paid,coalesce(sum(amount) FILTER(WHERE kind='发票'),0) invoiced,
 coalesce(sum(amount) FILTER(WHERE kind='收款计划' AND business_date<(now() AT TIME ZONE 'Asia/Shanghai')::date),0) due
 FROM auth.sales_entries WHERE order_id=d.order_id
) f;
GRANT SELECT ON auth.sales_balances TO mcp_writer;

-- Preserve the existing quote freeze. Only the verified customer receipt transaction may correct a previous reply.
DO $$
DECLARE src text=pg_get_functiondef('public.enforce_quotation_rules()'::regprocedure);
BEGIN
 IF strpos(src,'IF NEW.status<>OLD.status AND NOT (')=0 THEN RAISE EXCEPTION 'unexpected quotation guard'; END IF;
 EXECUTE replace(src,'IF NEW.status<>OLD.status AND NOT (',
 'IF OLD.converted_at IS NULL AND NEW.converted_at IS NULL AND OLD.status IN (''已接受'',''已拒绝'') AND NEW.status IN (''已接受'',''已拒绝'') AND current_setting(''app.receipt'',true)=OLD.quotation_id::text AND session_user<>''dsh_operator'' AND NEW.valid_until>=today THEN RETURN NEW; END IF;
 IF NEW.status<>OLD.status AND NOT (');
END $$;

-- Product identity, model, unit, customer and effective date all have to match.
CREATE FUNCTION auth.sales_ready(pid uuid, pname text, model text, u text, cid uuid, requested uuid DEFAULT NULL)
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
CREATE INDEX IF NOT EXISTS sales_progress_docs ON inventory_documents(order_id) WHERE kind='销售出库';
CREATE INDEX IF NOT EXISTS sales_progress_work ON production_work_orders(order_id);
CREATE INDEX IF NOT EXISTS sales_progress_plan ON production_plans(order_id);

CREATE FUNCTION auth.sales_stage_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE doc jsonb=coalesce(to_jsonb(NEW),to_jsonb(OLD)); line text; progress record; prior int;
BEGIN
 IF TG_TABLE_NAME='production_reports' THEN SELECT order_id INTO line FROM production_work_orders WHERE work_order_id=(doc->>'work_order_id')::uuid;
 ELSIF TG_TABLE_NAME='delivery_shipments' THEN SELECT order_id INTO line FROM inventory_documents WHERE document_id=(doc->>'document_id')::uuid;
 ELSE line=doc->>'order_id'; END IF;
 IF line IS NULL THEN RETURN NULL; END IF;
 SELECT * INTO progress FROM auth.sales_progress WHERE line_id=line;
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT (detail->>'after')::int INTO prior FROM auth.sales_events WHERE entity='line' AND ref=line AND action='履约阶段' ORDER BY id DESC LIMIT 1;
 IF prior IS DISTINCT FROM progress.stage THEN
  INSERT INTO auth.sales_events(entity,ref,action,actor,detail) VALUES('line',line,'履约阶段',coalesce(nullif(current_setting('app.actor',true),''),session_user),
    jsonb_build_object('before',prior,'after',progress.stage,'source',TG_TABLE_NAME,'id',doc->>TG_ARGV[0]));
 END IF;
 RETURN NULL;
END $$;
DO $$
DECLARE t record;
BEGIN
 FOR t IN SELECT * FROM (VALUES ('orders','order_id'),('production_plans','plan_id'),('production_work_orders','work_order_id'),
  ('production_reports','report_id'),('inventory_documents','document_id'),('delivery_shipments','shipment_id')) AS x(tbl,k)
 LOOP
 EXECUTE format('CREATE CONSTRAINT TRIGGER sales_progress_audit AFTER INSERT OR UPDATE OR DELETE ON %I DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION auth.sales_stage_change(%L)',t.tbl,t.k);
 END LOOP;
END $$;

CREATE FUNCTION auth.sales_customer_check() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 IF TG_OP='INSERT' OR (NEW.customer_name,NEW.tax_id) IS DISTINCT FROM (OLD.customer_name,OLD.tax_id) THEN
  PERFORM pg_advisory_xact_lock(340029);
  IF EXISTS(SELECT FROM customers WHERE customer_id<>NEW.customer_id AND
    (lower(trim(customer_name))=lower(trim(NEW.customer_name)) OR lower(trim(tax_id))=nullif(lower(trim(NEW.tax_id)),''))) THEN
   RAISE EXCEPTION USING ERRCODE='23505',MESSAGE='客户名称或税号已存在';
  END IF;
 END IF;
 IF TG_OP='UPDATE' AND NEW.status<>OLD.status THEN
  INSERT INTO auth.sales_events(entity,ref,action,actor,detail) VALUES('customer',NEW.customer_id,'阶段变更',
  coalesce(nullif(current_setting('app.actor',true),''),session_user),jsonb_build_object('before',OLD.status,'after',NEW.status));
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER sales_customer_check BEFORE INSERT OR UPDATE ON customers FOR EACH ROW EXECUTE FUNCTION auth.sales_customer_check();

CREATE FUNCTION auth.sales_credit_check() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE lim numeric; used numeric; late numeric;
BEGIN
 IF TG_TABLE_NAME='sales_order_headers' THEN
  IF NEW.shipping_fee IS NOT DISTINCT FROM OLD.shipping_fee THEN RETURN NULL; END IF;
  SELECT c.credit_limit INTO lim FROM customers c JOIN sales_order_register d USING(customer_id)
    WHERE d.order_id=NEW.order_id FOR UPDATE OF c;
  SELECT sum(b.outstanding),sum(b.overdue) INTO used,late FROM auth.sales_balances b
    WHERE b.status<>'已取消' AND b.customer_id=(SELECT customer_id FROM sales_order_register WHERE order_id=NEW.order_id);
 ELSE
 IF NEW.customer_id IS NULL OR NEW.status='已取消' THEN RETURN NULL; END IF;
 IF TG_OP='UPDATE' AND NEW.customer_id IS NOT DISTINCT FROM OLD.customer_id AND NEW.status IS DISTINCT FROM '已取消' AND OLD.status<>'已取消'
 AND (NEW.line_net_amount,NEW.line_tax_amount) IS NOT DISTINCT FROM (OLD.line_net_amount,OLD.line_tax_amount) THEN RETURN NULL; END IF;
 SELECT credit_limit INTO lim FROM customers WHERE customer_id=NEW.customer_id FOR UPDATE;
 SELECT sum(outstanding),sum(overdue) INTO used,late FROM auth.sales_balances WHERE customer_id=NEW.customer_id AND status<>'已取消';
 END IF;
 IF late>0 OR used>lim THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=CASE WHEN late>0 THEN '客户存在逾期应收，请先核对回款' ELSE '订单将超出客户信用额度，请联系财务' END;
 END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER sales_header_credit AFTER UPDATE ON sales_order_headers DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION auth.sales_credit_check();
CREATE CONSTRAINT TRIGGER sales_credit AFTER INSERT OR UPDATE ON orders DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION auth.sales_credit_check();
COMMIT;
