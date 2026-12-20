BEGIN;
CREATE SEQUENCE public.purchase_order_number_seq;
CREATE FUNCTION public.purchase_order_number() RETURNS text LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=public,pg_temp AS $$
 SELECT to_char(now() AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,GREATEST(6,length(n)),'0') FROM (SELECT nextval('public.purchase_order_number_seq')::text n) s
$$;
CREATE TABLE public.purchase_orders (
 purchase_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 purchase_number text NOT NULL UNIQUE DEFAULT public.purchase_order_number(),
 supplier text NOT NULL CHECK(length(trim(supplier)) BETWEEN 1 AND 200),
 due_date date NOT NULL, work_order_id uuid REFERENCES production_work_orders(work_order_id),
 lines jsonb NOT NULL CHECK(jsonb_typeof(lines)='array' AND jsonb_array_length(lines) BETWEEN 1 AND 100),
 status text NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已确认','已取消')),
 remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),reason text NOT NULL DEFAULT '',
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT ''
);
ALTER TABLE inventory_documents ADD COLUMN purchase_id uuid REFERENCES purchase_orders(purchase_id);
CREATE INDEX ON inventory_documents(purchase_id);
CREATE FUNCTION public.purchase_order_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE l jsonb; i record;
BEGIN
 PERFORM inventory_lock_for_write();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='采购记录请取消并保留追溯'; END IF;
 IF TG_OP='UPDATE' THEN
  IF NEW.purchase_id<>OLD.purchase_id OR NEW.purchase_number<>OLD.purchase_number THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='采购编号不可修改'; END IF;
  IF OLD.status='已取消' OR OLD.status='已确认' AND (NEW.status<>'已取消' OR to_jsonb(NEW)-ARRAY['status','reason','version','updated_at','updated_by']<>to_jsonb(OLD)-ARRAY['status','reason','version','updated_at','updated_by']) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已确认采购单仅可取消，修改请重新制单'; END IF;
  NEW.version=OLD.version+1;NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by;
 ELSE
  IF NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='先保存采购草稿'; END IF;
  NEW.version=1;NEW.created_at=now();NEW.created_by=COALESCE(current_setting('app.actor',true),current_user);
 END IF;
 NEW.updated_at=now();NEW.updated_by=COALESCE(current_setting('app.actor',true),current_user);
 IF NEW.status='已取消' THEN
  IF trim(NEW.reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='取消采购须填写原因'; END IF;
  IF EXISTS(SELECT 1 FROM inventory_documents WHERE purchase_id=NEW.purchase_id AND status='已过账') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已有采购入库，请先冲销后续单据'; END IF;
 END IF;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.lines) x GROUP BY x->>'item_id' HAVING count(*)>1) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同一物料请合并数量'; END IF;
 FOR l IN SELECT value FROM jsonb_array_elements(NEW.lines) LOOP
  SELECT ii.*,p.can_purchase,p.is_active AS product_active INTO i FROM inventory_items ii JOIN products p USING(product_id) WHERE item_id=(l->>'item_id')::uuid;
  IF i.item_id IS NULL OR NOT i.can_purchase OR NOT i.is_active OR NOT i.product_active THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择已启用且允许采购的物料'; END IF;
  IF COALESCE((l->>'quantity')::numeric,0)<=0 OR (l->>'quantity')::numeric>999999999999 OR round((l->>'quantity')::numeric,i.quantity_precision)<>(l->>'quantity')::numeric OR COALESCE((l->>'unit_price')::numeric,-1)<0 OR (l->>'unit_price')::numeric>999999999 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请核对数量精度及采购单价'; END IF;
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER purchase_guard BEFORE INSERT OR UPDATE OR DELETE ON purchase_orders FOR EACH ROW EXECUTE FUNCTION purchase_order_guard();
CREATE TRIGGER purchase_audit AFTER INSERT OR UPDATE ON purchase_orders FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('purchase_id');
CREATE FUNCTION public.purchase_receipt_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE p record; l record; ordered numeric; received numeric;
BEGIN
 PERFORM inventory_lock_for_write();
 IF NEW.purchase_id IS NULL THEN RETURN NEW; END IF;
 IF NEW.kind<>'采购入库' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅采购入库可关联采购订单'; END IF;
 IF TG_OP='UPDATE' AND OLD.status='草稿' AND NEW.status='已过账' THEN
  SELECT * INTO p FROM purchase_orders WHERE purchase_id=NEW.purchase_id AND status='已确认';
  IF p.purchase_id IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请关联已确认采购订单'; END IF;
  FOR l IN SELECT (x->>'item_id')::uuid AS item_id,sum((x->>'quantity')::numeric) AS quantity FROM jsonb_array_elements(NEW.lines) x GROUP BY 1 LOOP
   SELECT (x->>'quantity')::numeric INTO ordered FROM jsonb_array_elements(p.lines) x WHERE (x->>'item_id')::uuid=l.item_id;
   SELECT COALESCE(sum(g.quantity),0) INTO received FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.purchase_id=NEW.purchase_id AND d.status='已过账' AND d.document_id<>NEW.document_id AND g.item_id=l.item_id AND g.reverses_id IS NULL;
   IF ordered IS NULL OR received+l.quantity>ordered THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='采购入库物料或累计数量超出采购订单'; END IF;
  END LOOP;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER z_purchase_receipt BEFORE INSERT OR UPDATE ON inventory_documents FOR EACH ROW EXECUTE FUNCTION purchase_receipt_guard();
GRANT SELECT ON purchase_orders TO dsh_operator;
GRANT SELECT,INSERT,UPDATE ON purchase_orders TO mcp_writer;
COMMIT;
