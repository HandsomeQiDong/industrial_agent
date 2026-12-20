BEGIN;
-- Original orders retain their immutable IDs and all production/inventory FKs.
-- Each becomes an execution line; a separate header is the customer document.
CREATE TABLE public.sales_order_headers(
 order_id VARCHAR(50) PRIMARY KEY,
 pricing_mode TEXT NOT NULL CHECK(pricing_mode IN ('legacy','standard')),
 source_quotation_id UUID REFERENCES public.quotations(quotation_id),
 payment_terms TEXT NOT NULL DEFAULT '' CHECK(length(payment_terms)<=10000),
 delivery_address TEXT NOT NULL DEFAULT '' CHECK(length(delivery_address)<=10000),
 shipping_fee NUMERIC(16,2) CHECK(shipping_fee>=0),remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=10000),
 version BIGINT NOT NULL DEFAULT 1,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 created_by TEXT NOT NULL DEFAULT '历史资料',updated_by TEXT NOT NULL DEFAULT '历史资料'
);
ALTER TABLE public.orders ADD COLUMN sales_order_id VARCHAR(50),ADD COLUMN line_number INTEGER,
 ADD COLUMN pricing_mode TEXT NOT NULL DEFAULT 'legacy' CHECK(pricing_mode IN ('legacy','standard')),
 ADD COLUMN line_unit_price NUMERIC(16,4) CHECK(line_unit_price>=0),
 ADD COLUMN discount_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK(discount_percent BETWEEN 0 AND 100),
 ADD COLUMN tax_percent NUMERIC(5,2) CHECK(tax_percent BETWEEN 0 AND 100),
 ADD COLUMN line_net_amount NUMERIC(24,2) GENERATED ALWAYS AS
 (CASE WHEN pricing_mode='standard' THEN round(quantity*round(line_unit_price*(1-discount_percent/100),4),2) ELSE round(quantity*unit_price,2) END) STORED,
 ADD COLUMN line_tax_amount NUMERIC(24,2) GENERATED ALWAYS AS
 (CASE WHEN pricing_mode='standard' THEN round(round(quantity*round(line_unit_price*(1-discount_percent/100),4),2)*tax_percent/100,2) ELSE NULL END) STORED;
-- Preserve all original business values and timestamps; clients refresh versions after migration.
-- NOT VALID checks can contain pre-existing anomalies. Reinstall them unchanged
-- after the association-only backfill so this upgrade never "repairs" history.
CREATE TEMP TABLE sales_order_legacy_checks ON COMMIT DROP AS
 SELECT conname,pg_get_constraintdef(oid) AS definition FROM pg_constraint
 WHERE conrelid='public.orders'::regclass AND contype='c' AND NOT convalidated;
DO $$ DECLARE c RECORD;BEGIN FOR c IN SELECT * FROM sales_order_legacy_checks LOOP
 EXECUTE format('ALTER TABLE public.orders DROP CONSTRAINT %I',c.conname);END LOOP;END $$;
ALTER TABLE public.orders DISABLE TRIGGER USER;
INSERT INTO public.sales_order_headers(order_id,pricing_mode,source_quotation_id,payment_terms,delivery_address,created_at,updated_at)
 SELECT o.order_id,'legacy',q.quotation_id,COALESCE(q.payment_terms,''),COALESCE(q.delivery_address,''),o.created_at,o.updated_at
 FROM public.orders o LEFT JOIN public.quotation_items i ON i.item_id=o.source_quotation_item_id LEFT JOIN public.quotations q USING(quotation_id);
UPDATE public.orders SET sales_order_id=order_id,line_number=1;
ALTER TABLE public.orders ENABLE TRIGGER USER;
DO $$ DECLARE c RECORD;BEGIN FOR c IN SELECT * FROM sales_order_legacy_checks LOOP
 EXECUTE format('ALTER TABLE public.orders ADD CONSTRAINT %I %s',c.conname,c.definition);END LOOP;END $$;
ALTER TABLE public.orders ALTER COLUMN sales_order_id SET NOT NULL,ALTER COLUMN line_number SET NOT NULL,
 ADD CONSTRAINT order_document_fk FOREIGN KEY(sales_order_id) REFERENCES public.sales_order_headers(order_id) DEFERRABLE INITIALLY DEFERRED,
 ADD CONSTRAINT order_document_line_number CHECK(line_number>0),ADD CONSTRAINT order_document_line_unique UNIQUE(sales_order_id,line_number);
CREATE INDEX sales_order_header_quote ON public.sales_order_headers(source_quotation_id);
CREATE UNIQUE INDEX sales_order_one_accepted_quote ON public.sales_order_headers(source_quotation_id) WHERE pricing_mode='standard' AND source_quotation_id IS NOT NULL;
ALTER TABLE public.order_milestones DROP CONSTRAINT order_milestones_order_id_fkey,
 ADD CONSTRAINT order_milestones_order_id_fkey FOREIGN KEY(order_id) REFERENCES public.sales_order_headers(order_id);
ALTER TABLE public.order_followups DROP CONSTRAINT order_followups_order_id_fkey,
 ADD CONSTRAINT order_followups_order_id_fkey FOREIGN KEY(order_id) REFERENCES public.sales_order_headers(order_id);

CREATE OR REPLACE FUNCTION public.enforce_business_number() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE
  field_name TEXT=TG_ARGV[0];
  supplied TEXT=to_jsonb(NEW)->>field_name;
  number TEXT;
  serial_number TEXT;
  occupied BOOLEAN;
BEGIN
  IF TG_OP='UPDATE' THEN
    IF supplied IS DISTINCT FROM (to_jsonb(OLD)->>field_name) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='系统编号生成后不可修改';
    END IF;
    RETURN NEW;
  END IF;

  -- The existing revision triggers validate the predecessor, status and reason.
  IF TG_TABLE_NAME IN ('quotations','product_boms') AND (to_jsonb(NEW)->>'revision')::int>1 THEN
    RETURN NEW;
  END IF;
  IF supplied IS NOT NULL THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='编号由系统自动生成，新增时请勿填写';
  END IF;
  LOOP
    CASE TG_TABLE_NAME
      WHEN 'customers' THEN
        serial_number=nextval('public.customer_number_seq')::text;
        number=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'
          ||lpad(serial_number,greatest(6,length(serial_number)),'0');
      WHEN 'orders' THEN number=public.next_order_number();
      WHEN 'quotations' THEN number='QUO-'||upper(substr(replace(gen_random_uuid()::text,'-',''),1,16));
      WHEN 'product_boms' THEN number='BOM-'||nextval('public.product_bom_number_seq')::text;
      WHEN 'production_plans' THEN number=public.next_production_plan_number();
      WHEN 'production_work_orders' THEN number=public.next_work_order_number();
    END CASE;
    -- Skip historical numbers without changing them or resetting existing sequences.
    EXECUTE format('SELECT EXISTS(SELECT 1 FROM public.%I WHERE %I=$1)',TG_TABLE_NAME,field_name)
      INTO occupied USING number;
    IF TG_TABLE_NAME='orders' AND NOT occupied THEN occupied=EXISTS(SELECT 1 FROM public.sales_order_headers WHERE order_id=number);END IF;
    EXIT WHEN NOT occupied;
  END LOOP;
  NEW=jsonb_populate_record(NEW,jsonb_build_object(field_name,number));
  RETURN NEW;
END $$;

CREATE FUNCTION public.resolve_sales_order(identifier TEXT) RETURNS TEXT LANGUAGE sql STABLE AS $$
 SELECT COALESCE((SELECT order_id FROM public.sales_order_headers WHERE order_id=identifier),(SELECT sales_order_id FROM public.orders WHERE order_id=identifier))
$$;
CREATE FUNCTION public.guard_sales_order_line() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE parent sales_order_headers; first_line orders; item quotation_items; q quotations;
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF TG_OP='UPDATE' AND (NEW.sales_order_id,NEW.line_number,NEW.pricing_mode) IS DISTINCT FROM (OLD.sales_order_id,OLD.line_number,OLD.pricing_mode) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单明细所属单据、行号和历史计价口径不可更换'; END IF;
 IF TG_OP='INSERT' THEN
  NEW.sales_order_id=COALESCE(NEW.sales_order_id,NEW.order_id);
  SELECT * INTO parent FROM sales_order_headers WHERE order_id=NEW.sales_order_id FOR UPDATE;
  IF parent IS NULL AND NEW.sales_order_id<>NEW.order_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单表头不存在';END IF;
  IF (SELECT count(*) FROM orders WHERE sales_order_id=NEW.sales_order_id)>=100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='每张销售订单最多100行';END IF;
  IF parent.order_id IS NOT NULL AND parent.pricing_mode<>NEW.pricing_mode THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单明细计价口径须与表头一致'; END IF;
  NEW.line_number=COALESCE((SELECT max(line_number)+1 FROM orders WHERE sales_order_id=NEW.sales_order_id),1);
 END IF;
 IF NEW.pricing_mode='standard' OR (TG_OP='INSERT' AND NEW.source_quotation_item_id IS NOT NULL) THEN
  NEW.pricing_mode='standard';
  IF NEW.source_quotation_item_id IS NOT NULL THEN
   SELECT * INTO item FROM quotation_items WHERE item_id=NEW.source_quotation_item_id;
   SELECT * INTO q FROM quotations WHERE quotation_id=item.quotation_id;
   IF TG_OP='INSERT' THEN
    IF q.status<>'已接受' OR q.converted_at IS NOT NULL OR q.currency<>'CNY' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='来源报价须已接受、未转单且为人民币';END IF;
    NEW.line_unit_price=item.unit_price;NEW.discount_percent=item.discount_percent;NEW.tax_percent=item.tax_percent;
   ELSIF (NEW.quantity,NEW.line_unit_price,NEW.discount_percent,NEW.tax_percent,NEW.unit_price,NEW.unit,NEW.product,NEW.product_model) IS DISTINCT FROM
    (OLD.quantity,OLD.line_unit_price,OLD.discount_percent,OLD.tax_percent,OLD.unit_price,OLD.unit,OLD.product,OLD.product_model) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已接受报价的成交数量、单位和计价资料保持冻结';END IF;
  END IF;
  NEW.tax_percent=COALESCE(NEW.tax_percent,0);
  NEW.unit_price=round(NEW.line_unit_price*(1-NEW.discount_percent/100),4);
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER aa_sales_document_line BEFORE INSERT OR UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.guard_sales_order_line();

CREATE FUNCTION public.guard_sales_order_header() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE q quotations;
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF TG_OP='UPDATE' THEN
  IF (NEW.order_id,NEW.pricing_mode,NEW.source_quotation_id,NEW.created_at,NEW.created_by) IS DISTINCT FROM
     (OLD.order_id,OLD.pricing_mode,OLD.source_quotation_id,OLD.created_at,OLD.created_by) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单表头身份、来源及计价口径不可改写'; END IF;
  NEW.version=OLD.version+1;NEW.updated_at=clock_timestamp();NEW.updated_by=public.execution_actor();
 END IF;
 IF NEW.pricing_mode='legacy' AND NEW.shipping_fee IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='历史订单运费归属待核对，不可直接改为完整计价单据';END IF;
 IF NEW.pricing_mode='standard' THEN
  IF NEW.shipping_fee IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='标准订单须明确订单级运费'; END IF;
  IF NEW.source_quotation_id IS NOT NULL THEN
   SELECT * INTO q FROM quotations WHERE quotation_id=NEW.source_quotation_id;
   IF q.status<>'已接受' OR q.currency<>'CNY' OR (NEW.shipping_fee,NEW.payment_terms,NEW.delivery_address) IS DISTINCT FROM(q.shipping_fee,q.payment_terms,q.delivery_address) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='报价转单的运费和商务条款须沿用接受版本';END IF;
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER sales_order_header_rules BEFORE INSERT OR UPDATE ON public.sales_order_headers FOR EACH ROW EXECUTE FUNCTION public.guard_sales_order_header();

CREATE FUNCTION public.sync_sales_order_header() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE identifier TEXT; q quotations;
BEGIN
 identifier=CASE WHEN TG_OP='DELETE' THEN OLD.sales_order_id ELSE NEW.sales_order_id END;
 IF TG_OP='DELETE' AND NOT EXISTS(SELECT 1 FROM orders WHERE sales_order_id=identifier) THEN DELETE FROM sales_order_headers WHERE order_id=identifier;RETURN NULL;END IF;
 IF TG_OP='INSERT' AND NOT EXISTS(SELECT 1 FROM sales_order_headers WHERE order_id=identifier) THEN
  SELECT quote.* INTO q FROM quotation_items i JOIN quotations quote USING(quotation_id) WHERE i.item_id=NEW.source_quotation_item_id;
  INSERT INTO sales_order_headers(order_id,pricing_mode,source_quotation_id,payment_terms,delivery_address,shipping_fee,created_by,updated_by)
   VALUES(identifier,NEW.pricing_mode,q.quotation_id,COALESCE(q.payment_terms,''),COALESCE(q.delivery_address,''),CASE WHEN NEW.pricing_mode='standard' THEN COALESCE(q.shipping_fee,0) END,execution_actor(),execution_actor());
 ELSE UPDATE sales_order_headers SET updated_at=clock_timestamp() WHERE order_id=identifier;END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER z_sales_document_sync AFTER INSERT OR UPDATE OR DELETE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.sync_sales_order_header();

CREATE FUNCTION public.check_sales_order_document() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE identifier TEXT; base orders; header sales_order_headers;
BEGIN
 IF TG_TABLE_NAME='orders' THEN identifier=CASE WHEN TG_OP='DELETE' THEN OLD.sales_order_id ELSE NEW.sales_order_id END;ELSE identifier=NEW.order_id;END IF;
 SELECT * INTO header FROM sales_order_headers WHERE order_id=identifier;
 IF header IS NULL THEN RETURN NULL;END IF;
 SELECT * INTO base FROM orders WHERE sales_order_id=identifier ORDER BY line_number LIMIT 1;
 IF base IS NULL OR EXISTS(SELECT 1 FROM orders o WHERE o.sales_order_id=identifier AND
  ((o.customer_id,o.customer_snapshot,o.customer,o.owner_name,o.order_date,o.pricing_mode) IS DISTINCT FROM
   (base.customer_id,base.customer_snapshot,base.customer,base.owner_name,base.order_date,header.pricing_mode))) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单须有明细，各行客户快照、负责人、下单日期和计价口径须一致';END IF;
 IF header.pricing_mode='standard' AND (EXISTS(SELECT 1 FROM orders o LEFT JOIN quotation_items i ON i.item_id=o.source_quotation_item_id WHERE o.sales_order_id=identifier AND i.quotation_id IS DISTINCT FROM header.source_quotation_id)) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同一销售订单的明细须来自同一报价版本';END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER sales_document_lines AFTER INSERT OR UPDATE OR DELETE ON public.orders DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_sales_order_document();
CREATE CONSTRAINT TRIGGER sales_document_header AFTER INSERT OR UPDATE ON public.sales_order_headers DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_sales_order_document();

CREATE VIEW public.sales_order_register AS
SELECT h.order_id,h.pricing_mode,h.source_quotation_id,h.payment_terms,h.delivery_address,h.shipping_fee,h.remark,
 h.version::text AS version,h.created_at,h.updated_at,h.created_by,h.updated_by,
 first_line.customer_id,first_line.customer_snapshot,first_line.customer,first_line.owner_name,first_line.order_date,
 agg.items_count,agg.quantity,agg.unit,agg.amount,agg.tax_total,
 CASE WHEN h.pricing_mode='standard' AND agg.amount IS NOT NULL THEN agg.amount+agg.tax_total+h.shipping_fee END AS grand_total,
 CASE WHEN agg.items_count=1 THEN first_line.product ELSE first_line.product||' 等'||agg.items_count||'项产品' END AS product,
 CASE WHEN agg.items_count=1 THEN first_line.product_model END AS product_model,
 agg.status,agg.due_date,agg.estimated_delivery_date,agg.actual_delivery_date,agg.priority,agg.is_key_order
FROM public.sales_order_headers h
CROSS JOIN LATERAL(SELECT * FROM public.orders o WHERE o.sales_order_id=h.order_id ORDER BY line_number LIMIT 1) first_line
CROSS JOIN LATERAL(SELECT count(*) AS items_count,
 CASE WHEN count(DISTINCT unit)=1 THEN sum(quantity) END AS quantity,CASE WHEN count(DISTINCT unit)=1 THEN min(unit) END AS unit,
 CASE WHEN count(*) FILTER(WHERE line_net_amount IS NULL)=0 THEN sum(line_net_amount) END AS amount,
 CASE WHEN h.pricing_mode='standard' AND count(*) FILTER(WHERE line_tax_amount IS NULL)=0 THEN sum(line_tax_amount) END AS tax_total,
 CASE WHEN bool_and(status='已取消') THEN '已取消' WHEN bool_and(status IN ('已取消','已交付')) THEN '已交付'
 WHEN count(DISTINCT status) FILTER(WHERE status<>'已取消')=1 THEN min(status) FILTER(WHERE status<>'已取消') ELSE '执行中' END AS status,
 COALESCE(min(due_date) FILTER(WHERE status NOT IN ('已取消','已交付')),max(due_date)) AS due_date,
 CASE WHEN count(*) FILTER(WHERE status NOT IN ('已取消','已交付') AND estimated_delivery_date IS NULL)=0 THEN max(estimated_delivery_date) END AS estimated_delivery_date,
 CASE WHEN bool_and(status IN ('已取消','已交付')) THEN max(actual_delivery_date) END AS actual_delivery_date,
 max(priority) AS priority,bool_or(is_key_order) AS is_key_order FROM public.orders o WHERE o.sales_order_id=h.order_id) agg;
CREATE VIEW public.sales_order_lines AS SELECT o.order_id AS line_id,o.sales_order_id AS order_id,o.line_number,o.product_id,o.product_snapshot,
 o.product,o.product_model,o.quantity,o.unit,o.unit_price,o.line_unit_price,o.discount_percent,o.tax_percent,o.line_net_amount,o.line_tax_amount,
 o.status,o.due_date,o.estimated_delivery_date,o.actual_delivery_date,o.source_quotation_item_id,o.bom_id,o.pricing_mode,
 -- Published source lines are immutable; temporary products retain their quoted specifications too.
 (SELECT jsonb_build_object('dn',i.dn,'pressure',i.pressure,'material',i.material,'connection',i.connection,'actuator',i.actuator,'technical_requirements',i.technical_requirements)
  FROM public.quotation_items i WHERE i.item_id=o.source_quotation_item_id) AS source_technical_snapshot FROM public.orders o;
GRANT SELECT ON public.sales_order_headers,public.sales_order_register,public.sales_order_lines TO dsh_operator,mcp_writer;
GRANT UPDATE ON public.sales_order_headers TO mcp_writer;

CREATE FUNCTION public.convert_quotation_to_sales_order(identifier UUID) RETURNS TEXT LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE q quotations; item quotation_items; document TEXT; line TEXT;
BEGIN
 PERFORM inventory_lock_for_write();
 SELECT * INTO q FROM quotations WHERE quotation_id=identifier FOR UPDATE;
 IF q IS NULL OR q.status<>'已接受' OR q.converted_at IS NOT NULL OR q.currency<>'CNY' OR NOT EXISTS(SELECT 1 FROM quotation_items WHERE quotation_id=identifier) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅已接受、未转单且有明细的人民币报价可生成销售订单';END IF;
 FOR item IN SELECT * FROM quotation_items WHERE quotation_id=identifier ORDER BY line_number LOOP
  INSERT INTO orders(sales_order_id,customer,customer_id,source_quotation_item_id,product_id,product,product_model,quantity,unit,unit_price,line_unit_price,
   discount_percent,tax_percent,pricing_mode,order_date,due_date,owner_name,remark)
  VALUES(document,q.customer_snapshot->>'customer_name',q.customer_id,item.item_id,item.product_id,item.product,item.product_model,item.quantity,item.unit,
   round(item.unit_price*(1-item.discount_percent/100),4),item.unit_price,item.discount_percent,item.tax_percent,'standard',q.quote_date,q.delivery_date,q.owner_name,item.technical_requirements)
  RETURNING order_id INTO line;
  document=COALESCE(document,line);
  UPDATE quotation_items SET generated_order_id=line WHERE item_id=item.item_id;
 END LOOP;
 UPDATE quotations SET converted_at=now() WHERE quotation_id=identifier;
 RETURN document;
END $$;
COMMIT;
