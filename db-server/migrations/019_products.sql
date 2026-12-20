BEGIN;
CREATE SEQUENCE public.product_number_seq AS BIGINT;
CREATE TABLE public.products (
 product_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), product_code VARCHAR(50) NOT NULL UNIQUE,
 product_name VARCHAR(100) NOT NULL CHECK(length(btrim(product_name))>0),
 product_model VARCHAR(100) NOT NULL DEFAULT '',
 category VARCHAR(20) NOT NULL CHECK(category IN ('调节阀','球阀','蝶阀','闸阀','截止阀','其他')),
 product_type VARCHAR(10) NOT NULL DEFAULT '标准品' CHECK(product_type IN ('标准品','定制品')),
 unit VARCHAR(20) NOT NULL DEFAULT auth.base_data_default('unit') CHECK(length(btrim(unit))>0),
 dn VARCHAR(50) NOT NULL DEFAULT '', pressure VARCHAR(50) NOT NULL DEFAULT '',
 material VARCHAR(100) NOT NULL DEFAULT '', connection VARCHAR(100) NOT NULL DEFAULT '', actuator VARCHAR(100) NOT NULL DEFAULT '',
 technical_requirements TEXT NOT NULL DEFAULT '', remark TEXT NOT NULL DEFAULT '',
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 version BIGINT NOT NULL DEFAULT 1, reference_epoch BIGINT NOT NULL DEFAULT 0 CHECK(reference_epoch>=0),
 change_reason TEXT NOT NULL DEFAULT '', created_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
 updated_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(), updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 CHECK(product_type='定制品' OR length(btrim(product_model))>0)
);
CREATE INDEX products_register ON public.products(updated_at DESC,product_id);
CREATE INDEX products_category_active ON public.products(category,is_active);
CREATE TABLE public.product_changes (
 change_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), product_id UUID NOT NULL,
 action VARCHAR(10) NOT NULL, actor VARCHAR(100) NOT NULL, reason TEXT NOT NULL,
 before_data JSONB, after_data JSONB, created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX product_changes_history ON public.product_changes(product_id,created_at DESC,change_id);
ALTER TABLE public.quotation_items ADD COLUMN product_id UUID REFERENCES public.products(product_id), ADD COLUMN product_snapshot JSONB;
ALTER TABLE public.orders ADD COLUMN product_id UUID REFERENCES public.products(product_id), ADD COLUMN product_snapshot JSONB;
ALTER TABLE public.product_boms ADD COLUMN product_id UUID REFERENCES public.products(product_id), ADD COLUMN product_snapshot JSONB;
CREATE INDEX quotation_items_product ON public.quotation_items(product_id);
CREATE INDEX orders_product ON public.orders(product_id);
CREATE INDEX boms_product ON public.product_boms(product_id);
-- No name-based backfill: old names/specifications are not reliable product identifiers.
CREATE FUNCTION public.product_snapshot(value public.products) RETURNS JSONB LANGUAGE sql IMMUTABLE AS $$
 SELECT to_jsonb(value)-ARRAY['is_active','version','reference_epoch','created_at','updated_at','created_by','updated_by','change_reason','remark']
$$;
CREATE FUNCTION public.product_referenced(identifier UUID) RETURNS BOOLEAN LANGUAGE sql VOLATILE AS $$
 SELECT EXISTS(SELECT 1 FROM public.quotation_items WHERE product_id=identifier)
 OR EXISTS(SELECT 1 FROM public.orders WHERE product_id=identifier)
 OR EXISTS(SELECT 1 FROM public.product_boms WHERE product_id=identifier)
$$;
CREATE FUNCTION public.enforce_product() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE n TEXT; actor TEXT=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'MCP/数据库'); enabled BOOLEAN;
BEGIN
 IF TG_OP='DELETE' THEN
  IF public.product_referenced(OLD.product_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，请停用产品，不能删除'; END IF;
  RETURN OLD;
 END IF;
 IF TG_OP='UPDATE' THEN
  IF (NEW.product_id,NEW.product_code) IS DISTINCT FROM (OLD.product_id,OLD.product_code) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品标识和系统编号不可修改'; END IF;
  IF (to_jsonb(NEW)-'reference_epoch')=(to_jsonb(OLD)-'reference_epoch') THEN RETURN NEW; END IF;
  IF (NEW.product_model,NEW.unit,NEW.dn,NEW.pressure,NEW.material,NEW.connection,NEW.actuator)
    IS DISTINCT FROM (OLD.product_model,OLD.unit,OLD.dn,OLD.pressure,OLD.material,OLD.connection,OLD.actuator)
    AND public.product_referenced(OLD.product_id) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，型号、单位和关键规格不可直接更换，请新建产品规格';
  END IF;
  IF NEW.created_at IS DISTINCT FROM OLD.created_at OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品创建信息不可改写'; END IF;
  NEW.version=OLD.version+1;
 ELSE
  IF NEW.product_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='编号由系统自动生成，新增时请勿填写'; END IF;
  LOOP
   n=nextval('public.product_number_seq')::text;
   NEW.product_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');
   EXIT WHEN NOT EXISTS(SELECT 1 FROM public.products WHERE product_code=NEW.product_code);
  END LOOP;
  NEW.version=1;NEW.reference_epoch=0;NEW.created_at=clock_timestamp();NEW.created_by=actor;
 END IF;
 IF TG_OP='INSERT' OR NEW.unit IS DISTINCT FROM OLD.unit OR (NEW.is_active AND NOT OLD.is_active) THEN
  SELECT is_active INTO enabled FROM auth.base_data WHERE category='unit' AND code=NEW.unit FOR SHARE;
  IF enabled IS NOT TRUE THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品基本单位未启用，请选择启用的计量单位'; END IF;
 END IF;
 NEW.updated_at=clock_timestamp();NEW.updated_by=actor;
 RETURN NEW;
END $$;
CREATE TRIGGER product_rules BEFORE INSERT OR UPDATE OR DELETE ON public.products FOR EACH ROW EXECUTE FUNCTION public.enforce_product();
CREATE FUNCTION public.audit_product() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='UPDATE' AND (to_jsonb(NEW)-'reference_epoch')=(to_jsonb(OLD)-'reference_epoch') THEN RETURN NULL; END IF;
 INSERT INTO public.product_changes(product_id,action,actor,reason,before_data,after_data)
 VALUES(CASE WHEN TG_OP='DELETE' THEN OLD.product_id ELSE NEW.product_id END,TG_OP,
 COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'MCP/数据库'),
 COALESCE(NULLIF(current_setting('app.product_reason',TRUE),''),CASE WHEN TG_OP='INSERT' THEN '新增产品' WHEN TG_OP='DELETE' THEN '删除未引用产品' ELSE COALESCE(NULLIF(NEW.change_reason,''),'数据库维护') END),
 CASE WHEN TG_OP='INSERT' THEN NULL ELSE to_jsonb(OLD)-'reference_epoch' END,
 CASE WHEN TG_OP='DELETE' THEN NULL ELSE to_jsonb(NEW)-'reference_epoch' END);
 RETURN NULL;
END $$;
CREATE TRIGGER product_audit AFTER INSERT OR UPDATE OR DELETE ON public.products FOR EACH ROW EXECUTE FUNCTION public.audit_product();
CREATE FUNCTION public.protect_product_changes() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品变更记录不可修改或删除'; END $$;
CREATE TRIGGER protect_product_changes BEFORE UPDATE OR DELETE ON public.product_changes FOR EACH ROW EXECUTE FUNCTION public.protect_product_changes();
CREATE FUNCTION public.enforce_product_reference() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE p products; data JSONB=to_jsonb(NEW); old_data JSONB; expected JSONB; inherited BOOLEAN=FALSE; display_name TEXT; field_name TEXT;
BEGIN
 IF TG_OP='UPDATE' THEN old_data=to_jsonb(OLD); END IF;
 IF NEW.product_id IS NULL THEN
  IF NEW.product_snapshot IS NOT NULL AND (TG_OP='INSERT' OR NEW.product_snapshot IS DISTINCT FROM OLD.product_snapshot) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='未关联产品档案时不能伪造产品快照'; END IF;
  NEW.product_snapshot=NULL;RETURN NEW;
 END IF;
 SELECT * INTO p FROM products WHERE product_id=NEW.product_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='关联产品不存在'; END IF;
 IF TG_OP='UPDATE' AND NEW.product_id IS NOT DISTINCT FROM OLD.product_id THEN
  expected=OLD.product_snapshot;inherited=TRUE;
  IF NEW.product_snapshot IS DISTINCT FROM OLD.product_snapshot THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品历史快照不可改写'; END IF;
 ELSE
  -- Revision and quotation conversion inherit the exact historical identity.
  IF TG_TABLE_NAME='quotation_items' THEN
   SELECT i.product_snapshot INTO expected FROM quotations q JOIN quotations prev ON prev.quotation_number=q.quotation_number AND prev.revision=q.revision-1
    JOIN quotation_items i ON i.quotation_id=prev.quotation_id
    WHERE q.quotation_id=NEW.quotation_id AND i.product_id=NEW.product_id AND i.line_number=NEW.line_number AND i.product=NEW.product AND COALESCE(i.product_model,'')=COALESCE(NEW.product_model,'') AND i.unit=NEW.unit ORDER BY i.line_number LIMIT 1;
  ELSIF TG_TABLE_NAME='orders' AND data->>'source_quotation_item_id' IS NOT NULL THEN
   SELECT product_snapshot INTO expected FROM quotation_items WHERE item_id=NEW.source_quotation_item_id AND product_id=NEW.product_id;
  ELSIF TG_TABLE_NAME='product_boms' AND data->>'previous_version_id' IS NOT NULL THEN
   SELECT product_snapshot INTO expected FROM product_boms WHERE bom_id=NEW.previous_version_id AND product_id=NEW.product_id;
  END IF;
  inherited=expected IS NOT NULL;
  IF NOT inherited THEN
   IF NOT p.is_active THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已停用，不可用于新业务选品'; END IF;
   expected=public.product_snapshot(p);
  END IF;
  IF TG_OP='INSERT' AND NEW.product_snapshot IS NOT NULL AND NEW.product_snapshot IS DISTINCT FROM expected THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品快照须来自产品档案或原业务记录'; END IF;
  IF TG_OP='UPDATE' AND NEW.product_snapshot IS DISTINCT FROM OLD.product_snapshot AND NEW.product_snapshot IS DISTINCT FROM expected THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品快照须来自产品档案'; END IF;
 END IF;
 display_name=CASE WHEN TG_TABLE_NAME='product_boms' THEN data->>'product_name' ELSE data->>'product' END;
 IF display_name IS DISTINCT FROM expected->>'product_name' OR COALESCE(NEW.product_model,'') IS DISTINCT FROM expected->>'product_model' OR NEW.unit IS DISTINCT FROM expected->>'unit'
 OR (TG_TABLE_NAME='product_boms' AND data->>'product_code' IS DISTINCT FROM expected->>'product_code') THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品名称、型号或单位与所选档案不一致，请重新选品或解除产品关联';
 END IF;
 IF TG_TABLE_NAME='quotation_items' THEN
  FOREACH field_name IN ARRAY ARRAY['dn','pressure','material','connection','actuator'] LOOP
   IF data->>field_name IS NULL THEN
    NEW=jsonb_populate_record(NEW,jsonb_build_object(field_name,COALESCE(expected->>field_name,'')));
   ELSIF data->>field_name IS DISTINCT FROM COALESCE(expected->>field_name,'') THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='所选产品的关键技术参数不可直接更换，请另选规格或解除关联后按临时产品报价';
   END IF;
  END LOOP;
 END IF;
 NEW.product_snapshot=expected;
 IF TG_OP='INSERT' OR NEW.product_id IS DISTINCT FROM OLD.product_id THEN UPDATE products SET reference_epoch=reference_epoch+1 WHERE product_id=NEW.product_id; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER b_product_reference BEFORE INSERT OR UPDATE ON public.quotation_items FOR EACH ROW EXECUTE FUNCTION public.enforce_product_reference();
CREATE TRIGGER b_product_reference BEFORE INSERT OR UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.enforce_product_reference();
CREATE TRIGGER b_product_reference BEFORE INSERT OR UPDATE ON public.product_boms FOR EACH ROW EXECUTE FUNCTION public.enforce_product_reference();
CREATE FUNCTION public.guard_order_product() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE item quotation_items;
BEGIN
 IF TG_OP='UPDATE' AND NEW.product_id IS DISTINCT FROM OLD.product_id AND EXISTS(SELECT 1 FROM production_plans WHERE order_id=OLD.order_id AND status IN ('已确认','已关闭')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已有已确认或关闭计划，产品关联不可更换'; END IF;
 IF TG_OP='UPDATE' AND NEW.product_id IS DISTINCT FROM OLD.product_id AND OLD.status IN ('已交付','已取消') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已交付或已取消订单的产品关联不可更换'; END IF;
 IF NEW.source_quotation_item_id IS NOT NULL THEN
  SELECT * INTO item FROM quotation_items WHERE item_id=NEW.source_quotation_item_id;
  IF item.product_id IS NOT NULL THEN
   IF NEW.product_id IS DISTINCT FROM item.product_id OR NEW.product_snapshot IS DISTINCT FROM item.product_snapshot THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单产品关联与快照须沿用来源报价'; END IF;
  ELSE
   IF TG_OP='UPDATE' AND OLD.product_id IS NOT NULL AND NEW.product_id IS DISTINCT FROM OLD.product_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='临时报价订单已关联产品档案，不可再次更换'; END IF;
   IF NEW.product_id IS NOT NULL AND (NEW.product<>item.product OR COALESCE(NEW.product_model,'')<>COALESCE(item.product_model,'') OR NEW.unit<>item.unit) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='关联档案须保留来源临时报价的产品名称、型号和单位'; END IF;
  END IF;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER c_order_product BEFORE INSERT OR UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.guard_order_product();
CREATE OR REPLACE FUNCTION public.enforce_order_bom_link() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE bom product_boms; today DATE=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
 IF TG_OP='UPDATE' AND OLD.status IN ('已交付','已取消') AND NEW.bom_id IS DISTINCT FROM OLD.bom_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已交付或已取消订单的BOM关联不可更换'; END IF;
 IF NEW.bom_id IS NULL THEN RETURN NEW; END IF;
 SELECT * INTO bom FROM product_boms WHERE bom_id=NEW.bom_id FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='关联BOM不存在'; END IF;
 IF TG_OP='INSERT' OR NEW.bom_id IS DISTINCT FROM OLD.bom_id THEN
  IF bom.status<>'已启用' OR bom.valid_from>today OR (bom.valid_to IS NOT NULL AND bom.valid_to<today) OR NEW.status IN ('已取消','已交付') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅未完成订单可关联有效期内已启用的BOM'; END IF;
 END IF;
 IF NEW.product_id IS DISTINCT FROM bom.product_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单和BOM须关联同一个产品档案，历史未关联资料请先明确关联'; END IF;
 IF (NEW.product_id IS NULL AND btrim(NEW.product)<>bom.product_name) OR btrim(COALESCE(NEW.product_model,''))<>bom.product_model OR NEW.unit<>bom.unit OR (bom.customer_id IS NOT NULL AND NEW.customer_id IS DISTINCT FROM bom.customer_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单产品名称、规格、单位或客户与BOM不一致，请先解除关联再修改'; END IF;
 RETURN NEW;
END $$;
CREATE FUNCTION public.guard_plan_product() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE ord orders; bom product_boms;
BEGIN
 IF NEW.status='已确认' AND (TG_OP='INSERT' OR OLD.status='草稿') AND NEW.bom_id IS NOT NULL THEN
  SELECT * INTO ord FROM orders WHERE order_id=NEW.order_id FOR UPDATE;
  SELECT * INTO bom FROM product_boms WHERE bom_id=NEW.bom_id FOR SHARE;
  IF ord.product_id IS DISTINCT FROM bom.product_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单和计划BOM须关联同一个产品档案，请核对产品关联'; END IF;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER b_plan_product BEFORE INSERT OR UPDATE ON public.production_plans FOR EACH ROW EXECUTE FUNCTION public.guard_plan_product();
DO $$ DECLARE definition TEXT; updated TEXT; BEGIN
 definition=pg_get_functiondef('public.enforce_production_plan()'::regprocedure);
 updated=replace(definition,'IF bom.product_name<>ord.product OR bom.product_model','IF (ord.product_id IS NULL AND bom.product_name<>ord.product) OR bom.product_model');
 IF updated=definition THEN RAISE EXCEPTION 'Expected production-plan name guard not found'; END IF;
 EXECUTE updated;
END $$;
GRANT SELECT ON public.products,public.product_changes TO dsh_operator;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.products TO mcp_writer;
GRANT SELECT ON public.product_changes TO mcp_writer;
GRANT USAGE ON SEQUENCE public.product_number_seq TO mcp_writer;
REVOKE ALL ON FUNCTION public.audit_product() FROM PUBLIC;
COMMIT;
