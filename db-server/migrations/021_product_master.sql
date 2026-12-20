BEGIN;
-- Categories are configuration; no demonstration products or stock transactions are inserted.
CREATE SEQUENCE public.product_category_number_seq AS BIGINT;
CREATE TABLE public.product_categories(
 category_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),category_code TEXT NOT NULL UNIQUE,
 parent_id UUID REFERENCES public.product_categories(category_id),name VARCHAR(100) NOT NULL CHECK(btrim(name)<>''),
 is_active BOOLEAN NOT NULL DEFAULT TRUE,model_required BOOLEAN NOT NULL DEFAULT TRUE,
 attribute_schema JSONB NOT NULL DEFAULT '[]',schema_revision INTEGER NOT NULL DEFAULT 1,
 version BIGINT NOT NULL DEFAULT 1,sort_order INTEGER NOT NULL DEFAULT 0,
 updated_by TEXT NOT NULL DEFAULT '系统',updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX product_category_sibling ON public.product_categories(COALESCE(parent_id,'00000000-0000-0000-0000-000000000000'::uuid),lower(name));
CREATE TABLE public.product_category_versions(
 category_id UUID NOT NULL REFERENCES public.product_categories(category_id),revision INTEGER NOT NULL,
 name TEXT NOT NULL,model_required BOOLEAN NOT NULL,attribute_schema JSONB NOT NULL,
 actor TEXT NOT NULL,reason TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),PRIMARY KEY(category_id,revision)
);
CREATE TRIGGER category_history_immutable BEFORE UPDATE OR DELETE ON public.product_category_versions FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();

CREATE FUNCTION public.product_attribute_condition(schema JSONB,attrs JSONB,condition JSONB) RETURNS BOOLEAN LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE actual JSONB=attrs->(condition->>'key');expected JSONB=condition->'equals';kind TEXT;
BEGIN
 IF actual IS NULL OR actual='null'::jsonb OR actual='""'::jsonb THEN RETURN FALSE; END IF;
 SELECT field->>'type' INTO kind FROM jsonb_array_elements(schema) field WHERE field->>'key'=condition->>'key';
 IF kind='number' AND (actual#>>'{}')~'^-?[0-9]+(\.[0-9]+)?$' AND (expected#>>'{}')~'^-?[0-9]+(\.[0-9]+)?$' THEN RETURN (actual#>>'{}')::numeric=(expected#>>'{}')::numeric; END IF;
 IF kind='boolean' THEN RETURN actual=expected; END IF;
 RETURN (actual#>>'{}')=(expected#>>'{}');
END $$;

CREATE FUNCTION public.validate_attribute_schema(schema JSONB) RETURNS VOID LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE f JSONB; k TEXT; keys TEXT[]='{}'; opt JSONB;other JSONB;
BEGIN
 IF jsonb_typeof(schema) IS DISTINCT FROM 'array' OR jsonb_array_length(schema)>40 OR octet_length(schema::text)>100000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类模板最多40个属性，且不超过100KB'; END IF;
 FOR f IN SELECT value FROM jsonb_array_elements(schema) LOOP
  k=f->>'key';
  IF jsonb_typeof(f)<>'object' OR jsonb_typeof(f->'key') IS DISTINCT FROM 'string' OR jsonb_typeof(f->'label') IS DISTINCT FROM 'string' OR k IS NULL OR k!~'^[a-z][a-z0-9_]{0,49}$' OR k=ANY(keys)
   OR COALESCE(length(btrim(f->>'label')),0) NOT BETWEEN 1 AND 50 OR f->>'type' IS NULL OR f->>'type' NOT IN ('text','number','enum','date','boolean')
   OR EXISTS(SELECT 1 FROM jsonb_object_keys(f) x WHERE x NOT IN ('key','label','type','required','identity','searchable','unit','options','min','max','precision','max_length','required_when')) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性名称、标识、类型无效或存在重复属性'; END IF;
  keys=array_append(keys,k);
  IF EXISTS(SELECT 1 FROM jsonb_each(f) e WHERE e.key IN ('required','identity','searchable') AND jsonb_typeof(e.value)<>'boolean') OR (f ? 'unit' AND jsonb_typeof(f->'unit')<>'string') OR length(COALESCE(f->>'unit',''))>20 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性必填、关键规格、检索及单位设置无效'; END IF;
  IF f->>'type'='enum' THEN
   IF jsonb_typeof(f->'options') IS DISTINCT FROM 'array' OR jsonb_array_length(f->'options') NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='选项属性须配置1至100个选项'; END IF;
   FOR opt IN SELECT value FROM jsonb_array_elements(f->'options') LOOP
    IF jsonb_typeof(opt)<>'string' OR length(btrim(opt#>>'{}')) NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性选项不能为空或超过100字'; END IF;
   END LOOP;
   IF (SELECT count(*) FROM jsonb_array_elements(f->'options'))<>(SELECT count(DISTINCT value) FROM jsonb_array_elements(f->'options')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性选项不可重复'; END IF;
  END IF;
  IF f ? 'precision' AND (jsonb_typeof(f->'precision')<>'number' OR (f->>'precision')!~'^[0-6]$') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性小数位须为0至6'; END IF;
  IF f ? 'max_length' AND ((f->>'max_length')!~'^[0-9]{1,4}$' OR (f->>'max_length')::integer NOT BETWEEN 1 AND 1000) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='文本长度须为1至1000'; END IF;
  IF (f ? 'min' AND (f->>'min')!~'^-?[0-9]+(\.[0-9]+)?$') OR (f ? 'max' AND (f->>'max')!~'^-?[0-9]+(\.[0-9]+)?$') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='数值范围无效'; END IF;
  IF f ? 'min' AND f ? 'max' AND (f->>'min')::numeric>(f->>'max')::numeric THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='属性最小值不可大于最大值'; END IF;
  IF f ? 'required_when' AND (jsonb_typeof(f->'required_when')<>'object' OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(schema) a WHERE a->>'key'=f->'required_when'->>'key' AND a->>'key'<>k) OR NOT(f->'required_when' ? 'equals')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='条件必填须引用同一模板的其他属性'; END IF;
  IF f ? 'required_when' THEN
   SELECT a INTO other FROM jsonb_array_elements(schema) a WHERE a->>'key'=f->'required_when'->>'key';
   IF jsonb_typeof(f->'required_when'->'equals') NOT IN ('string','number','boolean') OR
    (other->>'type'='boolean' AND jsonb_typeof(f->'required_when'->'equals')<>'boolean') OR
    (other->>'type'='number' AND (f->'required_when'->>'equals')!~'^-?[0-9]+(\.[0-9]+)?$') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='条件值须符合所引用属性的类型'; END IF;
  END IF;
 END LOOP;
END $$;
-- Configuration writes require a current administrator session, including when using MCP's DB role.
CREATE FUNCTION public.save_product_category(payload JSONB,identifier UUID,expected BIGINT,uid UUID,csrf TEXT,reason TEXT) RETURNS UUID
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result UUID;
BEGIN
 UPDATE auth.user_admin_guard SET revision=revision+1 WHERE id=1;
 IF NOT EXISTS(SELECT 1 FROM auth.users u JOIN auth.sessions s USING(user_id) WHERE u.user_id=uid AND u.is_active AND u.role='admin' AND NOT u.must_change_password AND s.csrf_token=csrf AND s.expires_at>now()) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='仅系统管理员可维护分类和属性模板'; END IF;
 IF length(btrim(reason)) NOT BETWEEN 1 AND 2000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请填写修改原因'; END IF;
 PERFORM set_config('app.actor',(SELECT username FROM auth.users WHERE user_id=uid),TRUE);
 PERFORM set_config('app.product_reason',reason,TRUE);
 IF identifier IS NULL THEN
  INSERT INTO public.product_categories(parent_id,name,is_active,model_required,attribute_schema,sort_order)
  VALUES((payload->>'parent_id')::uuid,payload->>'name',(payload->>'is_active')::boolean,(payload->>'model_required')::boolean,payload->'attribute_schema',(payload->>'sort_order')::integer) RETURNING category_id INTO result;
 ELSE
  UPDATE public.product_categories SET parent_id=(payload->>'parent_id')::uuid,name=payload->>'name',is_active=(payload->>'is_active')::boolean,model_required=(payload->>'model_required')::boolean,attribute_schema=payload->'attribute_schema',sort_order=(payload->>'sort_order')::integer WHERE category_id=identifier AND version=expected RETURNING category_id INTO result;
  IF result IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类已被修改，请重新读取后保存'; END IF;
 END IF;
 RETURN result;
END $$;
REVOKE ALL ON FUNCTION public.save_product_category(JSONB,UUID,BIGINT,UUID,TEXT,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.save_product_category(JSONB,UUID,BIGINT,UUID,TEXT,TEXT) TO mcp_writer;
CREATE FUNCTION public.normalize_product_attributes(schema JSONB,attrs JSONB) RETURNS JSONB LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE f JSONB;k TEXT;v JSONB;t TEXT;n NUMERIC;answer JSONB=attrs;required BOOLEAN;d DATE;
BEGIN
 IF jsonb_typeof(attrs) IS DISTINCT FROM 'object' OR octet_length(attrs::text)>100000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品属性须为有效对象，且不超过100KB'; END IF;
 IF EXISTS(SELECT 1 FROM jsonb_object_keys(attrs) a WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(schema) field WHERE field->>'key'=a)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品包含模板之外的属性，请刷新分类模板'; END IF;
 FOR f IN SELECT value FROM jsonb_array_elements(schema) LOOP
  k=f->>'key';v=attrs->k;t=attrs->>k;
  required=COALESCE((f->>'required')::boolean,FALSE) OR (f ? 'required_when' AND public.product_attribute_condition(schema,attrs,f->'required_when'));
  IF v IS NULL OR v='null'::jsonb OR t='' THEN
   IF required THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请填写属性：'||(f->>'label'); END IF;
   answer=answer-k;CONTINUE;
  END IF;
  IF f->>'type'='number' THEN
   IF t!~'^-?[0-9]+(\.[0-9]+)?$' OR length(t)>50 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'须为有效数值'; END IF;
   n=t::numeric;
   IF (f ? 'min' AND n<(f->>'min')::numeric) OR (f ? 'max' AND n>(f->>'max')::numeric) OR n<>round(n,COALESCE((f->>'precision')::integer,6)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'超出范围或允许的小数位'; END IF;
   answer=jsonb_set(answer,ARRAY[k],to_jsonb(trim_scale(n)::text));
  ELSIF f->>'type'='boolean' THEN
   IF jsonb_typeof(v)<>'boolean' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'须为是或否'; END IF;
  ELSE
   IF jsonb_typeof(v)<>'string' OR length(t)>COALESCE((f->>'max_length')::integer,1000) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'文本类型无效或超出允许长度'; END IF;
   IF f->>'type'='enum' AND NOT (f->'options' @> jsonb_build_array(t)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'请选择模板中的选项'; END IF;
   IF f->>'type'='date' THEN
    BEGIN d=t::date;IF t!~'^[0-9]{4}-[0-9]{2}-[0-9]{2}$' OR d::text<>t THEN RAISE invalid_datetime_format; END IF;
    EXCEPTION WHEN OTHERS THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=(f->>'label')||'日期无效'; END;
   END IF;
  END IF;
 END LOOP;
 RETURN answer;
END $$;

CREATE FUNCTION public.guard_product_category() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE ancestor UUID;depth INTEGER=0;n TEXT;
BEGIN
 PERFORM pg_advisory_xact_lock(210021);
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类请停用，版本历史不可删除'; END IF;
 PERFORM public.validate_attribute_schema(NEW.attribute_schema);
 ancestor=NEW.parent_id;
 WHILE ancestor IS NOT NULL LOOP
  depth=depth+1;
  IF ancestor=NEW.category_id OR depth>8 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类不可循环，最多支持8层'; END IF;
  SELECT parent_id INTO ancestor FROM public.product_categories WHERE category_id=ancestor;
 END LOOP;
 IF TG_OP='INSERT' THEN
  IF NEW.category_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类编号由系统生成'; END IF;
  n=nextval('public.product_category_number_seq')::text;
  NEW.category_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');NEW.version=1;NEW.schema_revision=1;
 ELSE
  IF (NEW.category_id,NEW.category_code) IS DISTINCT FROM (OLD.category_id,OLD.category_code) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类标识和编号不可修改'; END IF;
  NEW.version=OLD.version+1;
  NEW.schema_revision=OLD.schema_revision+CASE WHEN (NEW.attribute_schema,NEW.model_required,NEW.name) IS DISTINCT FROM (OLD.attribute_schema,OLD.model_required,OLD.name) THEN 1 ELSE 0 END;
 END IF;
 NEW.updated_by=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'系统');NEW.updated_at=clock_timestamp();RETURN NEW;
END $$;
CREATE TRIGGER category_rules BEFORE INSERT OR UPDATE OR DELETE ON public.product_categories FOR EACH ROW EXECUTE FUNCTION public.guard_product_category();
CREATE FUNCTION public.snapshot_product_category() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO public.product_category_versions(category_id,revision,name,model_required,attribute_schema,actor,reason)
 VALUES(NEW.category_id,NEW.schema_revision,NEW.name,NEW.model_required,NEW.attribute_schema,NEW.updated_by,COALESCE(NULLIF(current_setting('app.product_reason',TRUE),''),'初始化分类')) ON CONFLICT DO NOTHING;
 RETURN NULL;
END $$;
CREATE TRIGGER category_snapshot AFTER INSERT OR UPDATE ON public.product_categories FOR EACH ROW EXECUTE FUNCTION public.snapshot_product_category();
INSERT INTO public.product_categories(name,model_required) VALUES('阀门',TRUE),('其他',TRUE),('未分类物料',FALSE);
INSERT INTO public.product_categories(parent_id,name,attribute_schema)
 SELECT c.category_id,n.name,'[{"key":"dn","label":"公称通径 DN","type":"text","identity":true,"searchable":true},{"key":"pressure","label":"公称压力","type":"text","identity":true,"searchable":true},{"key":"material","label":"阀体材质","type":"text","identity":true,"searchable":true},{"key":"connection","label":"连接方式","type":"text","identity":true},{"key":"actuator","label":"驱动方式","type":"text","identity":true}]'::jsonb
 FROM public.product_categories c CROSS JOIN (VALUES('调节阀'),('球阀'),('蝶阀'),('闸阀'),('截止阀')) n(name) WHERE c.name='阀门';
UPDATE public.product_categories SET attribute_schema=(SELECT attribute_schema FROM public.product_categories WHERE name='调节阀') WHERE name='其他';

ALTER TABLE public.products DROP CONSTRAINT products_category_check,DROP CONSTRAINT products_check;
ALTER TABLE public.products ALTER COLUMN category TYPE VARCHAR(100),ALTER COLUMN category SET DEFAULT '其他';
ALTER TABLE public.products ADD COLUMN category_id UUID REFERENCES public.product_categories(category_id),
 ADD COLUMN template_revision INTEGER,ADD COLUMN attribute_schema JSONB NOT NULL DEFAULT '[]',ADD COLUMN attributes JSONB NOT NULL DEFAULT '{}',
 ADD COLUMN can_sell BOOLEAN NOT NULL DEFAULT TRUE,ADD COLUMN can_purchase BOOLEAN NOT NULL DEFAULT FALSE,
 ADD COLUMN can_manufacture BOOLEAN NOT NULL DEFAULT TRUE,ADD COLUMN can_stock BOOLEAN NOT NULL DEFAULT FALSE,
 ADD COLUMN stock_category VARCHAR(10) NOT NULL DEFAULT '成品' CHECK(stock_category IN ('原材料','半成品','成品'));
ALTER TABLE public.products ADD CONSTRAINT product_template_version FOREIGN KEY(category_id,template_revision) REFERENCES public.product_category_versions(category_id,revision);
ALTER TABLE public.inventory_items DROP CONSTRAINT inventory_items_check,DROP CONSTRAINT inventory_items_check1;
ALTER TABLE public.inventory_items ADD COLUMN legacy_item_name VARCHAR(100);
ALTER TABLE public.inventory_items DROP CONSTRAINT inventory_items_sourcing_check;
ALTER TABLE public.inventory_items ADD CHECK(sourcing IN ('外购','自制','外购/自制','仅存量'));
-- Migration changes metadata only; IDs, codes, stock ledgers and historical document snapshots stay intact.
ALTER TABLE public.products DISABLE TRIGGER USER;
ALTER TABLE public.inventory_items DISABLE TRIGGER USER;
UPDATE public.products p SET category_id=c.category_id,template_revision=c.schema_revision,attribute_schema=c.attribute_schema,
 attributes=jsonb_strip_nulls(jsonb_build_object('dn',NULLIF(p.dn,''),'pressure',NULLIF(p.pressure,''),'material',NULLIF(p.material,''),'connection',NULLIF(p.connection,''),'actuator',NULLIF(p.actuator,''))) FROM public.product_categories c WHERE c.name=p.category;
UPDATE public.products p SET can_stock=TRUE,stock_category=i.category,can_purchase=i.sourcing IN ('外购','外购/自制'),can_manufacture=i.sourcing IN ('自制','外购/自制') FROM public.inventory_items i WHERE i.product_id=p.product_id;
DO $$
DECLARE i public.inventory_items;c public.product_categories;code TEXT;n TEXT;new_id UUID;
BEGIN
 SELECT * INTO c FROM public.product_categories WHERE name='未分类物料';
 FOR i IN SELECT * FROM public.inventory_items WHERE product_id IS NULL LOOP
  code=i.item_code;
  IF EXISTS(SELECT 1 FROM public.products WHERE product_code=code) THEN
   LOOP
    n=nextval('public.product_number_seq')::text;
    code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');
    EXIT WHEN NOT EXISTS(SELECT 1 FROM public.products WHERE product_code=code) AND NOT EXISTS(SELECT 1 FROM public.inventory_items WHERE item_code=code);
   END LOOP;
  END IF;
  INSERT INTO public.products(product_code,product_name,product_model,unit,category,category_id,template_revision,attribute_schema,attributes,can_sell,can_purchase,can_manufacture,can_stock,stock_category,is_active,created_by,updated_by)
  VALUES(code,i.item_name,i.model,i.unit,c.name,c.category_id,c.schema_revision,c.attribute_schema,'{}',FALSE,i.sourcing IN ('外购','外购/自制'),i.sourcing IN ('自制','外购/自制'),TRUE,i.category,i.is_active,i.created_by,i.updated_by) RETURNING product_id INTO new_id;
  UPDATE public.inventory_items SET product_id=new_id WHERE item_id=i.item_id;
 END LOOP;
END $$;
UPDATE public.inventory_items i SET legacy_item_name=i.item_name,item_name=p.product_name,version=i.version+1 FROM public.products p WHERE p.product_id=i.product_id AND i.item_name<>p.product_name;
ALTER TABLE public.inventory_items ALTER COLUMN product_id SET NOT NULL;
ALTER TABLE public.products ALTER COLUMN category_id SET NOT NULL,ALTER COLUMN template_revision SET NOT NULL;
ALTER TABLE public.inventory_items ENABLE TRIGGER USER;
ALTER TABLE public.products ENABLE TRIGGER USER;
CREATE INDEX products_category_id ON public.products(category_id,is_active);
CREATE INDEX products_attributes ON public.products USING gin(attributes);

CREATE FUNCTION public.inventory_item_used(identifier UUID) RETURNS BOOLEAN LANGUAGE sql VOLATILE AS $$
 SELECT EXISTS(SELECT 1 FROM public.inventory_documents d CROSS JOIN LATERAL jsonb_array_elements(d.lines) l WHERE l->>'item_id'=identifier::text)
 OR EXISTS(SELECT 1 FROM public.inventory_batches WHERE item_id=identifier)
 OR EXISTS(SELECT 1 FROM public.product_boms b CROSS JOIN LATERAL jsonb_array_elements(b.components) l WHERE l->>'item_id'=identifier::text)
$$;
CREATE OR REPLACE FUNCTION public.product_referenced(identifier UUID) RETURNS BOOLEAN LANGUAGE sql VOLATILE AS $$
 SELECT EXISTS(SELECT 1 FROM public.quotation_items WHERE product_id=identifier) OR EXISTS(SELECT 1 FROM public.orders WHERE product_id=identifier)
 OR EXISTS(SELECT 1 FROM public.product_boms WHERE product_id=identifier)
 OR EXISTS(SELECT 1 FROM public.inventory_items i WHERE i.product_id=identifier AND public.inventory_item_used(i.item_id))
$$;
CREATE OR REPLACE FUNCTION public.enforce_product() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE c product_categories;v product_category_versions;k TEXT;n TEXT;oldattrs JSONB;actor TEXT=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'MCP/数据库');
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF TG_OP='DELETE' THEN
  IF product_referenced(OLD.product_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，请停用产品，不能删除'; END IF;
  DELETE FROM inventory_items WHERE product_id=OLD.product_id;RETURN OLD;
 END IF;
 IF TG_OP='UPDATE' THEN
  IF (NEW.product_id,NEW.product_code) IS DISTINCT FROM (OLD.product_id,OLD.product_code) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品标识和系统编号不可修改'; END IF;
  IF (to_jsonb(NEW)-'reference_epoch')=(to_jsonb(OLD)-'reference_epoch') THEN RETURN NEW; END IF;
 END IF;
 IF TG_OP='INSERT' AND NEW.category_id IS NULL OR TG_OP='UPDATE' AND NEW.category IS DISTINCT FROM OLD.category AND NEW.category_id IS NOT DISTINCT FROM OLD.category_id THEN
  IF (SELECT count(*) FROM product_categories WHERE name=NEW.category)<>1 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类名称不存在或有重名，请按分类ID选择'; END IF;
  SELECT * INTO c FROM product_categories WHERE name=NEW.category;
  IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效产品分类'; END IF;NEW.category_id=c.category_id;
 END IF;
 SELECT * INTO c FROM product_categories WHERE category_id=NEW.category_id FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效产品分类'; END IF;
 IF TG_OP='INSERT' OR NEW.category_id IS DISTINCT FROM OLD.category_id THEN
  IF NOT c.is_active THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类已停用'; END IF;
  NEW.template_revision=c.schema_revision;
 ELSIF NEW.template_revision IS DISTINCT FROM OLD.template_revision AND (NOT c.is_active OR NEW.template_revision<>c.schema_revision) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='只能显式应用当前启用分类的最新模板'; END IF;
 SELECT * INTO v FROM product_category_versions WHERE category_id=c.category_id AND revision=NEW.template_revision;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类模板版本不存在'; END IF;
 NEW.category=c.name;NEW.attribute_schema=v.attribute_schema;
 IF v.model_required AND NEW.product_type='标准品' AND btrim(NEW.product_model)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='标准产品请填写规格型号，非标产品可选择定制品'; END IF;
 -- Old valve clients remain supported; the category template owns the actual keys.
 FOREACH k IN ARRAY ARRAY['dn','pressure','material','connection','actuator'] LOOP
  IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.attribute_schema) f WHERE f->>'key'=k) THEN
   IF NEW.attributes ? k AND ((TG_OP='INSERT' AND COALESCE(to_jsonb(NEW)->>k,'')<>'') OR (TG_OP='UPDATE' AND to_jsonb(NEW)->k IS DISTINCT FROM to_jsonb(OLD)->k AND NEW.attributes->k IS DISTINCT FROM OLD.attributes->k)) AND COALESCE(NEW.attributes->>k,'')<>COALESCE(to_jsonb(NEW)->>k,'') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='旧技术字段与品类属性不一致，请仅提交一致的规格'; END IF;
   IF TG_OP='INSERT' AND NOT(NEW.attributes ? k) OR TG_OP='UPDATE' AND to_jsonb(NEW)->k IS DISTINCT FROM to_jsonb(OLD)->k AND NEW.attributes->k IS NOT DISTINCT FROM OLD.attributes->k THEN
    NEW.attributes=jsonb_set(NEW.attributes,ARRAY[k],to_jsonb(COALESCE(to_jsonb(NEW)->>k,'')));
   END IF;
  END IF;
 END LOOP;
 NEW.attributes=normalize_product_attributes(NEW.attribute_schema,NEW.attributes);
 IF length(COALESCE(NEW.attributes->>'dn',''))>50 OR length(COALESCE(NEW.attributes->>'pressure',''))>50 OR length(COALESCE(NEW.attributes->>'material',''))>100 OR length(COALESCE(NEW.attributes->>'connection',''))>100 OR length(COALESCE(NEW.attributes->>'actuator',''))>100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='兼容技术字段超出长度：DN和压力最多50字，材质、连接和驱动最多100字'; END IF;
 NEW.dn=COALESCE(NEW.attributes->>'dn','');NEW.pressure=COALESCE(NEW.attributes->>'pressure','');NEW.material=COALESCE(NEW.attributes->>'material','');NEW.connection=COALESCE(NEW.attributes->>'connection','');NEW.actuator=COALESCE(NEW.attributes->>'actuator','');
 IF TG_OP='UPDATE' THEN
  IF product_referenced(OLD.product_id) THEN
   IF (NEW.product_model,NEW.unit,NEW.category_id,NEW.stock_category) IS DISTINCT FROM (OLD.product_model,OLD.unit,OLD.category_id,OLD.stock_category) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，分类、型号、单位和库存类别不可更换，请另建规格'; END IF;
   FOR k IN SELECT DISTINCT f->>'key' FROM jsonb_array_elements(OLD.attribute_schema||NEW.attribute_schema) f WHERE COALESCE((f->>'identity')::boolean,FALSE) LOOP
    IF NEW.attributes->k IS DISTINCT FROM OLD.attributes->k THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，关键规格不可修改，请另建产品'; END IF;
   END LOOP;
  END IF;
  IF OLD.can_stock AND NOT NEW.can_stock AND EXISTS(SELECT 1 FROM inventory_items i WHERE i.product_id=OLD.product_id AND inventory_item_used(i.item_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已有库存或BOM子件记录，不可关闭库存用途'; END IF;
  NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by;NEW.version=OLD.version+1;
 ELSE
  IF NEW.product_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='编号由系统自动生成，新增时请勿填写'; END IF;
  LOOP n=nextval('public.product_number_seq')::text;NEW.product_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');
   EXIT WHEN NOT EXISTS(SELECT 1 FROM products WHERE product_code=NEW.product_code) AND NOT EXISTS(SELECT 1 FROM inventory_items WHERE item_code=NEW.product_code);
  END LOOP;
  NEW.version=1;NEW.reference_epoch=0;NEW.created_at=clock_timestamp();NEW.created_by=actor;
 END IF;
 IF TG_OP='INSERT' OR NEW.unit IS DISTINCT FROM OLD.unit OR (NEW.is_active AND NOT OLD.is_active) THEN
  PERFORM 1 FROM auth.base_data WHERE category='unit' AND code=NEW.unit AND is_active FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品基本单位未启用，请选择启用的计量单位'; END IF;
 END IF;
 NEW.updated_at=clock_timestamp();NEW.updated_by=actor;RETURN NEW;
END $$;

DROP TRIGGER inventory_master ON public.inventory_items;
CREATE FUNCTION public.product_inventory_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE p products;s TEXT;actor TEXT=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'MCP/数据库');
BEGIN
 PERFORM inventory_lock();
 IF TG_OP='DELETE' THEN
  IF pg_trigger_depth()<2 OR inventory_item_used(OLD.item_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='库存档案保留追溯，请停用产品'; END IF;RETURN OLD;
 END IF;
 IF TG_OP='UPDATE' THEN
  IF NEW.legacy_item_name IS DISTINCT FROM OLD.legacy_item_name THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='历史物料名称仅用于兼容旧单据，不可改写'; END IF;
  IF (NEW.item_id,NEW.item_code,NEW.product_id) IS DISTINCT FROM (OLD.item_id,OLD.item_code,OLD.product_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料标识、编号和产品关联不可修改'; END IF;
  IF inventory_item_used(OLD.item_id) AND (NEW.category,NEW.model,NEW.unit,NEW.quantity_precision,NEW.batch_tracked) IS DISTINCT FROM (OLD.category,OLD.model,OLD.unit,OLD.quantity_precision,OLD.batch_tracked) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料已被引用，类别、规格、单位、精度和批次规则不可修改'; END IF;
  IF NEW.item_name<>OLD.item_name AND EXISTS(SELECT 1 FROM product_boms b CROSS JOIN LATERAL jsonb_array_elements(b.components) l WHERE l->>'item_id'=OLD.item_id::text) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料已被BOM引用，名称不可改写'; END IF;
 END IF;
 IF NEW.product_id IS NULL THEN
  INSERT INTO products(product_name,product_model,unit,category,can_sell,can_purchase,can_manufacture,can_stock,stock_category,is_active)
   VALUES(NEW.item_name,NEW.model,NEW.unit,'未分类物料',FALSE,NEW.sourcing IN ('外购','外购/自制'),NEW.sourcing IN ('自制','外购/自制'),TRUE,NEW.category,NEW.is_active) RETURNING * INTO p;
  NEW.product_id=p.product_id;
 ELSE
  SELECT * INTO p FROM products WHERE product_id=NEW.product_id FOR UPDATE;
  IF NOT FOUND OR (TG_OP='INSERT' AND pg_trigger_depth()=1 AND NOT p.is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效的产品档案'; END IF;
  IF pg_trigger_depth()=1 THEN
   IF TG_OP='UPDATE' THEN
    UPDATE products SET product_name=NEW.item_name,product_model=NEW.model,unit=NEW.unit,stock_category=NEW.category,
     can_purchase=CASE WHEN NEW.sourcing<>OLD.sourcing THEN NEW.sourcing IN ('外购','外购/自制') ELSE can_purchase END,
     can_manufacture=CASE WHEN NEW.sourcing<>OLD.sourcing THEN NEW.sourcing IN ('自制','外购/自制') ELSE can_manufacture END,
     change_reason='库存资料同步' WHERE product_id=NEW.product_id AND (product_name,product_model,unit,stock_category,CASE WHEN NEW.sourcing<>OLD.sourcing THEN FALSE ELSE TRUE END) IS DISTINCT FROM (NEW.item_name,NEW.model,NEW.unit,NEW.category,TRUE) RETURNING * INTO p;
    IF NOT FOUND THEN SELECT * INTO p FROM products WHERE product_id=NEW.product_id; END IF;
   ELSE
    UPDATE products SET can_stock=TRUE,stock_category=NEW.category WHERE product_id=NEW.product_id AND NOT can_stock RETURNING * INTO p;
    IF NOT FOUND THEN SELECT * INTO p FROM products WHERE product_id=NEW.product_id; END IF;
   END IF;
  END IF;
 END IF;
 NEW.item_name=p.product_name;NEW.model=p.product_model;NEW.unit=p.unit;NEW.category=p.stock_category;
 NEW.sourcing=CASE WHEN p.can_purchase AND p.can_manufacture THEN '外购/自制' WHEN p.can_purchase THEN '外购' WHEN p.can_manufacture THEN '自制' ELSE '仅存量' END;
 IF TG_OP='INSERT' THEN
  IF NEW.legacy_item_name IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新物料不可填写历史名称'; END IF;
  IF NEW.item_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='编号由系统生成'; END IF;
  NEW.item_code=p.product_code;NEW.version=1;NEW.created_at=clock_timestamp();NEW.created_by=actor;
 ELSE NEW.version=OLD.version+1;NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by;
 END IF;
 NEW.updated_by=actor;NEW.updated_at=clock_timestamp();RETURN NEW;
END $$;
CREATE TRIGGER inventory_master BEFORE INSERT OR UPDATE OR DELETE ON public.inventory_items FOR EACH ROW EXECUTE FUNCTION public.product_inventory_guard();
CREATE FUNCTION public.sync_product_inventory() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 IF pg_trigger_depth()>1 THEN RETURN NULL; END IF;
 IF TG_OP='UPDATE' AND (to_jsonb(NEW)-'reference_epoch')=(to_jsonb(OLD)-'reference_epoch') THEN RETURN NULL; END IF;
 IF NEW.can_stock AND NOT EXISTS(SELECT 1 FROM inventory_items WHERE product_id=NEW.product_id) THEN
  INSERT INTO inventory_items(product_id,item_name,model,category,sourcing,unit) VALUES(NEW.product_id,NEW.product_name,NEW.product_model,NEW.stock_category,'仅存量',NEW.unit);
 ELSE
  UPDATE inventory_items SET item_name=NEW.product_name,model=NEW.product_model,unit=NEW.unit,category=NEW.stock_category,
   sourcing=CASE WHEN NEW.can_purchase AND NEW.can_manufacture THEN '外购/自制' WHEN NEW.can_purchase THEN '外购' WHEN NEW.can_manufacture THEN '自制' ELSE '仅存量' END
  WHERE product_id=NEW.product_id AND (item_name,model,unit,category,sourcing) IS DISTINCT FROM (NEW.product_name,NEW.product_model,NEW.unit,NEW.stock_category,CASE WHEN NEW.can_purchase AND NEW.can_manufacture THEN '外购/自制' WHEN NEW.can_purchase THEN '外购' WHEN NEW.can_manufacture THEN '自制' ELSE '仅存量' END);
 END IF;RETURN NULL;
END $$;
CREATE TRIGGER product_stock_sync AFTER INSERT OR UPDATE ON public.products FOR EACH ROW EXECUTE FUNCTION public.sync_product_inventory();
CREATE FUNCTION public.product_usage_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE p products;
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF NEW.product_id IS NULL OR (TG_OP='UPDATE' AND NEW.product_id IS NOT DISTINCT FROM OLD.product_id) THEN RETURN NEW; END IF;
 SELECT * INTO p FROM products WHERE product_id=NEW.product_id FOR UPDATE;
 -- Existing revisions/conversions inherit their original snapshot and remain readable/usable.
 IF TG_TABLE_NAME='quotation_items' THEN
  IF EXISTS(SELECT 1 FROM quotations q JOIN quotations prev ON prev.quotation_number=q.quotation_number AND prev.revision=q.revision-1 JOIN quotation_items i ON i.quotation_id=prev.quotation_id WHERE q.quotation_id=NEW.quotation_id AND i.product_id=NEW.product_id AND i.line_number=NEW.line_number AND i.product=NEW.product AND COALESCE(i.product_model,'')=COALESCE(NEW.product_model,'') AND i.unit=NEW.unit) THEN RETURN NEW; END IF;
 END IF;
 IF TG_TABLE_NAME='orders' AND to_jsonb(NEW)->>'source_quotation_item_id' IS NOT NULL AND EXISTS(SELECT 1 FROM quotation_items WHERE item_id=(to_jsonb(NEW)->>'source_quotation_item_id')::uuid AND product_id=NEW.product_id) THEN RETURN NEW; END IF;
 IF TG_TABLE_NAME='product_boms' AND to_jsonb(NEW)->>'previous_version_id' IS NOT NULL AND EXISTS(SELECT 1 FROM product_boms WHERE bom_id=(to_jsonb(NEW)->>'previous_version_id')::uuid AND product_id=NEW.product_id) THEN RETURN NEW; END IF;
 IF TG_TABLE_NAME='product_boms' AND NOT p.can_manufacture THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM母件须启用制造用途'; END IF;
 IF TG_TABLE_NAME IN ('quotation_items','orders') AND NOT p.can_sell THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='所选产品未启用销售用途'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER a_product_usage BEFORE INSERT OR UPDATE ON public.quotation_items FOR EACH ROW EXECUTE FUNCTION public.product_usage_guard();
CREATE TRIGGER a_product_usage BEFORE INSERT OR UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.product_usage_guard();
CREATE TRIGGER a_product_usage BEFORE INSERT OR UPDATE ON public.product_boms FOR EACH ROW EXECUTE FUNCTION public.product_usage_guard();
CREATE FUNCTION public.inventory_product_usage_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE l JSONB;p products;
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF NEW.status='已过账' AND OLD.status='草稿' THEN
  FOR l IN SELECT value FROM jsonb_array_elements(NEW.lines) LOOP
   SELECT pr.* INTO p FROM inventory_items i JOIN products pr USING(product_id) WHERE i.item_id=(l->>'item_id')::uuid FOR SHARE OF pr;
   IF NOT p.is_active OR NOT p.can_stock OR (NEW.kind='采购入库' AND NOT p.can_purchase) OR (NEW.kind='生产入库' AND NOT p.can_manufacture) OR (NEW.kind='销售出库' AND NOT p.can_sell) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料已停用或未启用对应业务用途，请核对产品档案'; END IF;
  END LOOP;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER a_product_usage BEFORE UPDATE ON public.inventory_documents FOR EACH ROW EXECUTE FUNCTION public.inventory_product_usage_guard();
CREATE FUNCTION public.inventory_batch_product_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF TG_OP='INSERT' OR NEW.item_id IS DISTINCT FROM OLD.item_id THEN
  IF NOT EXISTS(SELECT 1 FROM public.inventory_items i JOIN public.products p USING(product_id) WHERE i.item_id=NEW.item_id AND i.is_active AND p.is_active AND p.can_stock) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='批次须选择启用库存用途的产品物料'; END IF;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER a_product_usage BEFORE INSERT OR UPDATE ON public.inventory_batches FOR EACH ROW EXECUTE FUNCTION public.inventory_batch_product_guard();
CREATE OR REPLACE FUNCTION public.validate_bom_components(lines JSONB,mother_code TEXT,strict BOOLEAN) RETURNS VOID LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE stripped JSONB;l JSONB;i inventory_items;
BEGIN
 SELECT COALESCE(jsonb_agg(CASE WHEN value->>'item_id' IS NULL THEN value-'item_id' ELSE
  (value-'item_id')||jsonb_build_object('material_code',CASE WHEN EXISTS(SELECT 1 FROM inventory_items m JOIN products p ON p.product_id=m.product_id WHERE m.item_id=(value->>'item_id')::uuid AND p.product_code=mother_code) THEN mother_code ELSE 'I-'||(value->>'item_id') END) END),'[]') INTO stripped FROM jsonb_array_elements(lines);
 PERFORM validate_bom_components_019(stripped,mother_code,strict);
 FOR l IN SELECT value FROM jsonb_array_elements(lines) LOOP
  IF l->>'item_id' IS NOT NULL THEN
   SELECT * INTO i FROM inventory_items WHERE item_id=(l->>'item_id')::uuid FOR SHARE;
   IF i.item_id IS NULL OR (l->>'material_code',COALESCE(l->>'model',''),l->>'unit') IS DISTINCT FROM (i.item_code,i.model,i.unit) OR (l->>'material_name' IS DISTINCT FROM i.item_name AND l->>'material_name' IS DISTINCT FROM i.legacy_item_name) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM子件须与所选物料档案的编号、名称、型号和单位一致'; END IF;
  END IF;
 END LOOP;
END $$;
GRANT SELECT ON public.product_categories,public.product_category_versions TO dsh_operator,mcp_writer;
REVOKE INSERT,UPDATE,DELETE ON public.product_categories,public.product_category_versions FROM dsh_operator,mcp_writer;
COMMIT;
