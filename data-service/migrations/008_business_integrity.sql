BEGIN;

-- Preserve history. Ambiguous/unmatched legacy customer names remain unlinked.
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS customer_id UUID REFERENCES public.customers(customer_id);
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS customer_snapshot JSONB;
UPDATE public.orders o SET customer_id=q.customer_id, customer_snapshot=q.customer_snapshot
FROM public.quotation_items i JOIN public.quotations q USING (quotation_id)
WHERE i.generated_order_id=o.order_id AND o.customer_id IS NULL;
UPDATE public.orders o SET customer_id=c.customer_id, customer_snapshot=to_jsonb(c)
FROM public.customers c
WHERE o.customer_id IS NULL AND btrim(o.customer)=btrim(c.customer_name)
  AND (SELECT count(*) FROM public.customers c2 WHERE btrim(c2.customer_name)=btrim(o.customer))=1;
UPDATE public.orders SET customer_snapshot=jsonb_build_object('customer_name',customer)
WHERE customer_snapshot IS NULL;
CREATE INDEX IF NOT EXISTS orders_customer_id ON public.orders(customer_id);

-- NOT VALID preserves inconsistent legacy records for explicit human correction.
-- PostgreSQL still checks every new/updated record from HTTP, MCP and SQL.
ALTER TABLE public.orders ADD CONSTRAINT orders_status_valid
  CHECK (status IN ('待生产','生产中','待发运','已交付','已取消')) NOT VALID;
ALTER TABLE public.orders ADD CONSTRAINT orders_delivery_consistent
  CHECK ((status='已交付') = (actual_delivery_date IS NOT NULL)) NOT VALID;
ALTER TABLE public.orders ADD CONSTRAINT orders_dates_valid CHECK (
  due_date>=order_date AND (actual_delivery_date IS NULL OR actual_delivery_date>=order_date)
  AND (estimated_delivery_date IS NULL OR estimated_delivery_date>=order_date)) NOT VALID;
ALTER TABLE public.orders ADD CONSTRAINT orders_customer_snapshot_valid
  CHECK (jsonb_typeof(customer_snapshot)='object' AND btrim(customer_snapshot->>'customer_name')<>'') NOT VALID;
ALTER TABLE public.quotations ADD CONSTRAINT quotations_delivery_date_valid CHECK (delivery_date>=quote_date) NOT VALID;

CREATE OR REPLACE FUNCTION public.enforce_order_rules() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE snapshot JSONB;
BEGIN
  IF TG_OP='UPDATE' THEN
    IF NEW.order_id IS DISTINCT FROM OLD.order_id THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='订单号不可修改';
    END IF;
    IF OLD.status IN ('已交付','已取消') AND NEW.status<>OLD.status AND NEW.status<>'待生产' THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='已交付或已取消订单须先恢复为待生产';
    END IF;
    IF EXISTS(SELECT 1 FROM quotation_items WHERE generated_order_id=OLD.order_id)
       AND (NEW.customer_id IS DISTINCT FROM OLD.customer_id OR NEW.customer IS DISTINCT FROM OLD.customer
         OR NEW.customer_snapshot IS DISTINCT FROM OLD.customer_snapshot) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='报价来源订单的客户及历史快照不可更换';
    END IF;
  END IF;
  IF TG_OP='INSERT' OR NEW.customer_id IS DISTINCT FROM OLD.customer_id THEN
    IF NEW.customer_id IS NULL THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='新增或更换客户时必须选择客户档案';
    END IF;
    SELECT to_jsonb(c) INTO snapshot FROM customers c WHERE c.customer_id=NEW.customer_id;
    IF snapshot IS NULL THEN
      RAISE EXCEPTION USING ERRCODE='23503', MESSAGE='所选客户不存在';
    END IF;
    -- Conversion uses the accepted quotation snapshot, rather than today's customer name.
    IF NEW.source_quotation_item_id IS NOT NULL THEN
      SELECT q.customer_snapshot INTO snapshot FROM quotation_items i JOIN quotations q USING(quotation_id)
      WHERE i.item_id=NEW.source_quotation_item_id AND q.customer_id=NEW.customer_id AND q.status='已接受'
        AND i.generated_order_id IS NULL AND q.converted_at IS NULL FOR UPDATE OF q;
      IF snapshot IS NULL THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='来源报价须已接受且未转单，客户必须一致';
      END IF;
    END IF;
    IF TG_OP='UPDATE' THEN
      snapshot=snapshot || jsonb_build_object('original_customer_name',
        COALESCE(OLD.customer_snapshot->>'original_customer_name',OLD.customer));
    END IF;
    NEW.customer_snapshot=snapshot;
    NEW.customer=snapshot->>'customer_name';
  ELSIF NEW.customer IS DISTINCT FROM OLD.customer OR NEW.customer_snapshot IS DISTINCT FROM OLD.customer_snapshot THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='客户历史名称和快照由关联客户自动维护';
  END IF;
  IF TG_OP='UPDATE' AND NEW.source_quotation_item_id IS DISTINCT FROM OLD.source_quotation_item_id THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='订单来源报价不可修改';
  END IF;
  NEW.updated_at=clock_timestamp();
  RETURN NEW;
END $$;

ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS source_quotation_item_id UUID REFERENCES public.quotation_items(item_id);
UPDATE public.orders o SET source_quotation_item_id=i.item_id FROM public.quotation_items i
WHERE i.generated_order_id=o.order_id AND o.source_quotation_item_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS orders_source_quotation_item ON public.orders(source_quotation_item_id);
CREATE TRIGGER orders_business_rules BEFORE INSERT OR UPDATE ON public.orders
FOR EACH ROW EXECUTE FUNCTION public.enforce_order_rules();

CREATE OR REPLACE FUNCTION public.enforce_quotation_rules() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE snapshot JSONB; previous quotations; today DATE=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
  IF TG_OP='DELETE' THEN
    IF OLD.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='仅可删除草稿，正式报价请作废'; END IF;
    RETURN OLD;
  END IF;
  IF TG_OP='INSERT' THEN
    IF NEW.status<>'草稿' OR NEW.converted_at IS NOT NULL THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='新增报价必须从未转单的草稿开始';
    END IF;
    IF NEW.revision>1 THEN
      SELECT * INTO previous FROM quotations WHERE quotation_number=NEW.quotation_number AND revision=NEW.revision-1 FOR UPDATE;
      IF previous IS NULL OR previous.status NOT IN ('已报价','已拒绝') OR btrim(NEW.revision_reason)='' THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='修订须基于已报价或已拒绝版本并填写原因';
      END IF;
      IF NEW.customer_id<>previous.customer_id THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='修订初始客户须与上一版本一致，可在新草稿中重新选择';
      END IF;
      -- Revision and predecessor state change are committed in the same transaction.
      UPDATE quotations SET status='已修订' WHERE quotation_id=previous.quotation_id;
      NEW.customer_snapshot=previous.customer_snapshot;
    ELSE
      SELECT to_jsonb(c) INTO snapshot FROM customers c WHERE c.customer_id=NEW.customer_id;
      NEW.customer_snapshot=snapshot;
    END IF;
  ELSE
    IF (NEW.quotation_id,NEW.quotation_number,NEW.revision) IS DISTINCT FROM (OLD.quotation_id,OLD.quotation_number,OLD.revision) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='报价编号、版本和标识不可修改';
    END IF;
    IF OLD.status<>'草稿' AND
      (to_jsonb(NEW)-ARRAY['status','feedback','converted_at','updated_at']) IS DISTINCT FROM
      (to_jsonb(OLD)-ARRAY['status','feedback','converted_at','updated_at']) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='正式报价内容已冻结，请创建修订版本';
    END IF;
    IF NEW.status<>OLD.status AND NOT (
      (OLD.status='草稿' AND NEW.status IN ('已报价','已作废')) OR
      (OLD.status='已报价' AND NEW.status IN ('已接受','已拒绝','已作废','已修订')) OR
      (OLD.status='已拒绝' AND NEW.status IN ('已作废','已修订'))) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='当前报价状态不支持此流转';
    END IF;
    IF OLD.status<>'草稿' AND NEW.status=OLD.status AND NEW.feedback IS DISTINCT FROM OLD.feedback THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='正式报价反馈须随接受或拒绝等状态流转登记';
    END IF;
    IF NEW.status<>OLD.status AND NEW.status IN ('已报价','已接受') THEN
      IF NEW.valid_until<today OR NOT EXISTS(SELECT 1 FROM quotation_items WHERE quotation_id=NEW.quotation_id) THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='报价须在有效期内且有产品明细';
      END IF;
    END IF;
    IF OLD.converted_at IS NOT NULL AND NEW.converted_at IS DISTINCT FROM OLD.converted_at THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='已转单标记不可清除或重写';
    END IF;
    IF NEW.converted_at IS NOT NULL AND NEW.status<>'已接受' THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='仅已接受的报价可以转单';
    END IF;
    IF OLD.status='草稿' AND NEW.customer_id IS DISTINCT FROM OLD.customer_id THEN
      SELECT to_jsonb(c) INTO snapshot FROM customers c WHERE c.customer_id=NEW.customer_id;
      NEW.customer_snapshot=snapshot;
    ELSIF OLD.status='草稿' AND NEW.customer_snapshot IS DISTINCT FROM OLD.customer_snapshot THEN
      -- Snapshot refresh on draft save must use a real customer record.
      SELECT to_jsonb(c) INTO snapshot FROM customers c WHERE c.customer_id=NEW.customer_id;
      IF NEW.customer_snapshot IS DISTINCT FROM snapshot THEN
        RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='客户快照必须来自客户档案';
      END IF;
    END IF;
  END IF;
  NEW.updated_at=clock_timestamp();
  RETURN NEW;
END $$;
CREATE TRIGGER quotations_business_rules BEFORE INSERT OR UPDATE OR DELETE ON public.quotations
FOR EACH ROW EXECUTE FUNCTION public.enforce_quotation_rules();

CREATE OR REPLACE FUNCTION public.enforce_quotation_item_rules() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE parent quotations; target UUID;
BEGIN
  target=CASE WHEN TG_OP='DELETE' THEN OLD.quotation_id ELSE NEW.quotation_id END;
  IF TG_OP='UPDATE' AND (NEW.item_id,NEW.quotation_id) IS DISTINCT FROM (OLD.item_id,OLD.quotation_id) THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='报价明细不可更换所属报价或标识';
  END IF;
  SELECT * INTO parent FROM quotations WHERE quotation_id=target FOR UPDATE;
  -- A draft parent is already gone during its ON DELETE CASCADE.
  IF parent IS NULL AND TG_OP='DELETE' THEN RETURN OLD; END IF;
  IF TG_OP='INSERT' AND (SELECT count(*) FROM quotation_items WHERE quotation_id=target)>=100 THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='每份报价最多包含100条产品明细';
  END IF;
  IF parent.status<>'草稿' THEN
    IF TG_OP<>'UPDATE' THEN RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='正式报价产品明细已冻结'; END IF;
    IF (to_jsonb(NEW)-ARRAY['generated_order_id','net_amount','tax_amount']) IS DISTINCT FROM
       (to_jsonb(OLD)-ARRAY['generated_order_id','net_amount','tax_amount']) OR
      OLD.generated_order_id IS NOT NULL OR NEW.generated_order_id IS NULL OR parent.status<>'已接受' OR parent.converted_at IS NOT NULL THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='正式报价明细仅可在接受后原子转单';
    END IF;
  ELSIF TG_OP<>'DELETE' AND NEW.generated_order_id IS NOT NULL THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='草稿不能关联已生成订单';
  END IF;
  IF TG_OP='UPDATE' AND NEW.generated_order_id IS DISTINCT FROM OLD.generated_order_id AND NEW.generated_order_id IS NOT NULL THEN
    IF NOT EXISTS(SELECT 1 FROM orders o WHERE o.order_id=NEW.generated_order_id
      AND o.source_quotation_item_id=NEW.item_id AND o.customer_id=parent.customer_id
      AND o.customer_snapshot=parent.customer_snapshot AND o.product=NEW.product
      AND o.product_model IS NOT DISTINCT FROM NEW.product_model AND o.quantity=NEW.quantity AND o.unit=NEW.unit
      AND o.unit_price=round(NEW.unit_price*(1-NEW.discount_percent/100),4) AND o.due_date=parent.delivery_date) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='转单订单必须完整保留来源报价的客户和产品信息';
    END IF;
  END IF;
  -- Child edits invalidate the header's optimistic concurrency version too.
  UPDATE quotations SET updated_at=clock_timestamp() WHERE quotation_id=target;
  IF TG_OP='DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER quotation_items_business_rules BEFORE INSERT OR UPDATE OR DELETE ON public.quotation_items
FOR EACH ROW EXECUTE FUNCTION public.enforce_quotation_item_rules();

-- A direct CRUD call cannot forge a revision or partially convert a quotation.
CREATE OR REPLACE FUNCTION public.check_quotation_links() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE target UUID; parent quotations; total INTEGER; linked INTEGER;
BEGIN
  IF TG_TABLE_NAME='quotations' THEN target=NEW.quotation_id;
  ELSIF TG_TABLE_NAME='orders' THEN
    SELECT quotation_id INTO target FROM quotation_items WHERE item_id=NEW.source_quotation_item_id;
    IF target IS NULL THEN RETURN NULL; END IF;
  ELSE target=NEW.quotation_id; END IF;
  SELECT * INTO parent FROM quotations WHERE quotation_id=target;
  IF parent IS NULL THEN RETURN NULL; END IF;
  IF parent.status='已修订' AND NOT EXISTS(SELECT 1 FROM quotations WHERE quotation_number=parent.quotation_number AND revision=parent.revision+1) THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='修订状态必须有下一版本';
  END IF;
  SELECT count(*),count(generated_order_id) INTO total,linked FROM quotation_items WHERE quotation_id=target;
  IF (linked>0 AND (linked<>total OR parent.converted_at IS NULL OR parent.status<>'已接受')) OR
     (parent.converted_at IS NOT NULL AND (linked=0 OR linked<>total)) OR
     EXISTS(SELECT 1 FROM orders o JOIN quotation_items i ON i.item_id=o.source_quotation_item_id
            WHERE i.quotation_id=target AND i.generated_order_id IS DISTINCT FROM o.order_id) OR
     EXISTS(SELECT 1 FROM quotation_items i JOIN orders o ON o.order_id=i.generated_order_id
            WHERE i.quotation_id=target AND o.source_quotation_item_id IS DISTINCT FROM i.item_id) THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='报价转单须在同一事务完成全部明细及来源关联';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER quotations_links AFTER INSERT OR UPDATE ON public.quotations
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_quotation_links();
CREATE CONSTRAINT TRIGGER quotation_items_links AFTER INSERT OR UPDATE ON public.quotation_items
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_quotation_links();
CREATE CONSTRAINT TRIGGER orders_links AFTER INSERT OR UPDATE ON public.orders
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_quotation_links();
COMMIT;
