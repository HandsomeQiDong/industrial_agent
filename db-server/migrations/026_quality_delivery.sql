-- Apply after 025. Existing products retain advisory inspection by default.
BEGIN;
CREATE TABLE public.product_quality_policies (
 product_id uuid PRIMARY KEY REFERENCES products(product_id),
 required boolean NOT NULL DEFAULT false,
 reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000),
 version bigint NOT NULL DEFAULT 1, updated_at timestamptz NOT NULL DEFAULT now(), updated_by text NOT NULL DEFAULT ''
);
CREATE TABLE public.quality_lots (
 inspection_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 work_order_id uuid NOT NULL REFERENCES production_work_orders(work_order_id),
 batch_id uuid NOT NULL REFERENCES inventory_batches(batch_id),
 parent_id uuid REFERENCES quality_lots(inspection_id),
 quantity numeric(18,6) NOT NULL CHECK(quantity>0),
 accepted numeric(18,6) NOT NULL CHECK(accepted>=0 AND accepted<=quantity),
 checks jsonb NOT NULL DEFAULT '[]' CHECK(jsonb_typeof(checks)='array' AND jsonb_array_length(checks) BETWEEN 1 AND 100),
 disposition text NOT NULL DEFAULT '' CHECK(length(disposition)<=2000),
 status text NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已确认','已作废')),
 reason text NOT NULL DEFAULT '', version bigint NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 created_by text NOT NULL DEFAULT '', updated_by text NOT NULL DEFAULT ''
);
CREATE INDEX ON public.quality_lots(work_order_id,batch_id,status);
CREATE TABLE public.delivery_shipments (
 shipment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 document_id uuid NOT NULL REFERENCES inventory_documents(document_id),
 carrier text NOT NULL DEFAULT '' CHECK(length(carrier)<=100), tracking_number text NOT NULL DEFAULT '' CHECK(length(tracking_number)<=100),
 shipped_date date NOT NULL, signed_date date, signed_quantity numeric(18,6),
 receiver text NOT NULL DEFAULT '' CHECK(length(receiver)<=100), remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 status text NOT NULL DEFAULT '已发运' CHECK(status IN ('已发运','已签收','已作废')),
 reason text NOT NULL DEFAULT '', version bigint NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 created_by text NOT NULL DEFAULT '', updated_by text NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX ON public.delivery_shipments(document_id) WHERE status<>'已作废';
CREATE TABLE public.fulfillment_changes (
 change_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 resource text NOT NULL, record_id text NOT NULL, actor text NOT NULL,
 before_data jsonb, after_data jsonb, occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION public.fulfillment_audit() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 INSERT INTO fulfillment_changes(resource,record_id,actor,before_data,after_data)
 VALUES(TG_TABLE_NAME,COALESCE(to_jsonb(NEW)->>TG_ARGV[0],to_jsonb(OLD)->>TG_ARGV[0]),COALESCE(current_setting('app.actor',true),current_user),to_jsonb(OLD)-'file_data',to_jsonb(NEW)-'file_data');
 RETURN NULL;
END $$;
CREATE FUNCTION public.fulfillment_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE w record; b record; p record; d record; used numeric; limit_qty numeric; x jsonb;
BEGIN
 PERFORM inventory_lock_for_write();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='业务记录保留追溯，请作废'; END IF;
 IF TG_OP='UPDATE' THEN
  NEW.version=OLD.version+1; NEW.created_at=OLD.created_at; NEW.created_by=OLD.created_by;
 ELSE NEW.version=1; NEW.created_at=now(); NEW.created_by=COALESCE(current_setting('app.actor',true),current_user); END IF;
 NEW.updated_at=now(); NEW.updated_by=COALESCE(current_setting('app.actor',true),current_user);
 IF TG_TABLE_NAME='product_quality_policies' THEN RETURN NEW; END IF;
 IF TG_OP='INSERT' AND NEW.status='已作废' OR TG_OP='UPDATE' AND OLD.status='已作废' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='作废记录不可修改'; END IF;
 IF NEW.status='已作废' AND length(trim(NEW.reason))=0 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='作废须填写原因'; END IF;
 IF TG_TABLE_NAME='quality_lots' THEN
  IF TG_OP='INSERT' AND NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='先保存检验草稿再确认'; END IF;
  IF TG_OP='UPDATE' AND OLD.status='已确认' AND (NEW.status<>'已作废' OR (to_jsonb(NEW)-ARRAY['status','reason','version','updated_at','updated_by'])<>(to_jsonb(OLD)-ARRAY['status','reason','version','updated_at','updated_by'])) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已确认检验只能作废或建立复检';
  END IF;
  SELECT wo.*,o.product_id INTO w FROM production_work_orders wo JOIN orders o USING(order_id) WHERE work_order_id=NEW.work_order_id;
  SELECT ib.*,i.product_id,i.unit INTO b FROM inventory_batches ib JOIN inventory_items i USING(item_id) WHERE batch_id=NEW.batch_id;
  IF w.work_order_id IS NULL OR w.status='已取消' OR b.product_id IS DISTINCT FROM w.product_id OR b.unit IS DISTINCT FROM w.unit THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='检验批次须属于工单产品，单位必须一致'; END IF;
  FOR x IN SELECT value FROM jsonb_array_elements(NEW.checks) LOOP
   IF COALESCE(length(trim(x->>'name')),0)=0 OR COALESCE(length(trim(x->>'standard')),0)=0 OR COALESCE(length(trim(x->>'actual')),0)=0 OR COALESCE(x->>'result','') NOT IN ('合格','不合格') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请完整填写检验项目、标准、实测结果和结论'; END IF;
  END LOOP;
  IF TG_OP='UPDATE' AND NEW.inspection_id<>OLD.inspection_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='检验记录标识不可更换'; END IF;
  IF NEW.accepted=NEW.quantity AND EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.checks) c WHERE c->>'result'='不合格') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='存在不合格检验项，不能全部放行'; END IF;
  IF NEW.quantity>NEW.accepted AND length(trim(NEW.disposition))=0 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不合格数量须登记处置意见'; END IF;
  IF NEW.status='已确认' THEN
   IF NEW.parent_id IS NULL THEN
    SELECT COALESCE(sum(quantity),0) INTO used FROM quality_lots WHERE work_order_id=NEW.work_order_id AND parent_id IS NULL AND status='已确认' AND inspection_id<>NEW.inspection_id;
    SELECT good_quantity INTO limit_qty FROM work_order_totals WHERE work_order_id=NEW.work_order_id;
   ELSE
    SELECT * INTO p FROM quality_lots WHERE inspection_id=NEW.parent_id AND status='已确认' AND work_order_id=NEW.work_order_id AND batch_id=NEW.batch_id;
    IF p.inspection_id IS NULL OR p.inspection_id=NEW.inspection_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='复检须引用同工单同批次的有效检验'; END IF;
    SELECT COALESCE(sum(quantity),0) INTO used FROM quality_lots WHERE parent_id=NEW.parent_id AND status='已确认' AND inspection_id<>NEW.inspection_id;
    limit_qty=p.quantity-p.accepted;
   END IF;
   IF used+NEW.quantity>COALESCE(limit_qty,0) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='检验数量超过可检数量，请核对报工或复检数量'; END IF;
  END IF;
  IF NEW.status='已作废' AND OLD.status='已确认' THEN
   IF EXISTS(SELECT 1 FROM quality_lots WHERE parent_id=OLD.inspection_id AND status<>'已作废') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先处理后续复检'; END IF;
   SELECT COALESCE(sum(accepted),0) INTO limit_qty FROM quality_lots WHERE work_order_id=OLD.work_order_id AND batch_id=OLD.batch_id AND status='已确认' AND inspection_id<>OLD.inspection_id;
   SELECT COALESCE(sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_documents id USING(document_id) WHERE id.work_order_id=OLD.work_order_id AND g.batch_id=OLD.batch_id AND id.kind='生产入库' AND id.status='已过账' AND g.reverses_id IS NULL;
   IF used>limit_qty THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='检验产出已入库，请先冲销对应入库单'; END IF;
  END IF;
 ELSE
  SELECT id.*,o.unit INTO d FROM inventory_documents id JOIN orders o USING(order_id) WHERE document_id=NEW.document_id AND kind='销售出库' AND id.status='已过账';
  IF d.document_id IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='发运须关联已过账销售出库单'; END IF;
  IF TG_OP='UPDATE' AND (NEW.document_id<>OLD.document_id OR NEW.shipment_id<>OLD.shipment_id OR OLD.status='已签收' AND NEW.status<>'已作废') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='发运来源不可更换，签收后仅可作废更正'; END IF;
  IF TG_OP='UPDATE' AND NEW.status='已作废' AND (to_jsonb(NEW)-ARRAY['status','reason','version','updated_at','updated_by'])<>(to_jsonb(OLD)-ARRAY['status','reason','version','updated_at','updated_by']) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='作废时保留原发运及签收数据'; END IF;
  IF NEW.shipped_date<d.business_date OR NEW.shipped_date>(now() AT TIME ZONE 'Asia/Shanghai')::date THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='发运日期应在出库日期至今日之间'; END IF;
  IF NEW.status='已签收' THEN
   SELECT -sum(quantity) INTO limit_qty FROM inventory_ledger WHERE document_id=NEW.document_id AND reverses_id IS NULL;
   IF NEW.signed_date IS NULL OR NEW.signed_date<NEW.shipped_date OR NEW.signed_date>(now() AT TIME ZONE 'Asia/Shanghai')::date OR NEW.signed_quantity IS NULL OR NEW.signed_quantity<0 OR NEW.signed_quantity>limit_qty OR trim(NEW.receiver)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请核对签收日期、数量和签收人'; END IF;
   IF NEW.signed_quantity<limit_qty AND trim(NEW.remark)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='签收数量有差异，请记录原因'; END IF;
  ELSIF NEW.status='已发运' AND (NEW.signed_date IS NOT NULL OR NEW.signed_quantity IS NOT NULL) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='未签收时不能填写签收数量和日期'; END IF;
 END IF;
 RETURN NEW;
END $$;
-- Policy is administered separately from product specification identities.
CREATE FUNCTION public.quality_policy_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 PERFORM inventory_lock_for_write();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请保留配置记录'; END IF;
 IF TG_OP='UPDATE' THEN
  IF NEW.product_id<>OLD.product_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品不可更换'; END IF;
  NEW.version=OLD.version+1;
 ELSE NEW.version=1; END IF;
 NEW.updated_at=now(); NEW.updated_by=COALESCE(current_setting('app.actor',true),current_user);
 RETURN NEW;
END $$;
CREATE TRIGGER quality_policy BEFORE INSERT OR UPDATE OR DELETE ON product_quality_policies FOR EACH ROW EXECUTE FUNCTION quality_policy_guard();
CREATE TRIGGER fulfillment_guard BEFORE INSERT OR UPDATE OR DELETE ON quality_lots FOR EACH ROW EXECUTE FUNCTION fulfillment_guard();
CREATE TRIGGER fulfillment_guard BEFORE INSERT OR UPDATE OR DELETE ON delivery_shipments FOR EACH ROW EXECUTE FUNCTION fulfillment_guard();
CREATE TRIGGER fulfillment_audit AFTER INSERT OR UPDATE ON product_quality_policies FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('product_id');
CREATE TRIGGER fulfillment_audit AFTER INSERT OR UPDATE ON quality_lots FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('inspection_id');
CREATE TRIGGER fulfillment_audit AFTER INSERT OR UPDATE ON delivery_shipments FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('shipment_id');
CREATE TRIGGER fulfillment_immutable BEFORE UPDATE OR DELETE ON fulfillment_changes FOR EACH ROW EXECUTE FUNCTION inventory_immutable();
CREATE FUNCTION public.fulfillment_inventory_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE entry record; received numeric; released numeric;
BEGIN
 PERFORM inventory_lock_for_write();
 IF OLD.status='已过账' AND NEW.status='已冲销' AND EXISTS(SELECT 1 FROM delivery_shipments WHERE document_id=OLD.document_id AND status<>'已作废') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先作废关联发运记录再冲销出库'; END IF;
 IF NEW.kind='生产入库' AND OLD.status='草稿' AND NEW.status='已过账' THEN
  FOR entry IN SELECT (l->>'batch_id')::uuid AS batch_id, i.product_id,sum((l->>'quantity')::numeric) AS quantity
   FROM jsonb_array_elements(NEW.lines) l JOIN inventory_items i ON i.item_id=(l->>'item_id')::uuid JOIN product_quality_policies p ON p.product_id=i.product_id AND p.required GROUP BY 1,2 LOOP
   SELECT COALESCE(sum(accepted),0) INTO released FROM quality_lots WHERE work_order_id=NEW.work_order_id AND batch_id=entry.batch_id AND status='已确认';
   SELECT COALESCE(sum(g.quantity),0) INTO received FROM inventory_ledger g JOIN inventory_documents id USING(document_id) WHERE id.work_order_id=NEW.work_order_id AND g.batch_id=entry.batch_id AND id.kind='生产入库' AND id.status='已过账' AND id.document_id<>NEW.document_id AND g.reverses_id IS NULL;
   IF received+entry.quantity>released THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已启用强制检验，本工单本批次放行数量不足'; END IF;
  END LOOP;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER z_fulfillment_inventory BEFORE UPDATE ON inventory_documents FOR EACH ROW EXECUTE FUNCTION fulfillment_inventory_guard();
CREATE FUNCTION public.fulfillment_report_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE checked numeric; good numeric;
BEGIN
 PERFORM inventory_lock_for_write();
 SELECT COALESCE(sum(quantity),0) INTO checked FROM quality_lots WHERE work_order_id=NEW.work_order_id AND parent_id IS NULL AND status='已确认';
 SELECT good_quantity INTO good FROM work_order_totals WHERE work_order_id=NEW.work_order_id;
 IF checked>good THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='报工产出已有有效检验，请先作废对应检验'; END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER z_fulfillment_report AFTER INSERT ON production_reports FOR EACH ROW EXECUTE FUNCTION fulfillment_report_guard();
GRANT SELECT ON product_quality_policies,quality_lots,delivery_shipments,fulfillment_changes TO dsh_operator;
GRANT SELECT,INSERT,UPDATE ON product_quality_policies,quality_lots,delivery_shipments TO mcp_writer;
GRANT SELECT ON fulfillment_changes TO mcp_writer;
COMMIT;
