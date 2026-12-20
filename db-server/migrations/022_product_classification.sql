BEGIN;
-- Extend the existing canonical taxonomy; inventory keeps its existing product IDs.
ALTER TABLE public.product_categories
 ADD COLUMN description TEXT NOT NULL DEFAULT '' CHECK(length(description)<=2000),
 ADD COLUMN is_selectable BOOLEAN,
 ADD COLUMN applicable_scopes TEXT[] NOT NULL DEFAULT ARRAY['product'],
 ADD COLUMN template_ids UUID[] NOT NULL DEFAULT '{}',
 ADD COLUMN system_key TEXT UNIQUE,
 ADD COLUMN is_legacy BOOLEAN NOT NULL DEFAULT FALSE,
 ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE public.product_category_versions ADD COLUMN template_ids UUID[] NOT NULL DEFAULT '{}',ADD COLUMN configuration JSONB NOT NULL DEFAULT '{}';
CREATE INDEX product_categories_parent_sort ON public.product_categories(parent_id,sort_order,name);
CREATE INDEX product_categories_scopes ON public.product_categories USING gin(applicable_scopes);
CREATE TABLE public.product_manufacturing_processes(
 code TEXT PRIMARY KEY,name TEXT NOT NULL UNIQUE,is_active BOOLEAN NOT NULL DEFAULT TRUE,sort_order INTEGER NOT NULL DEFAULT 0
);
INSERT INTO public.product_manufacturing_processes(code,name,sort_order) VALUES
 ('casting','铸造',10),('machining','机加工',20),('turning','车削',30),('milling','铣削',40),('grinding','磨削',50),
 ('forging','锻造',60),('stamping','冲压',70),('welding','焊接',80),('assembly','装配',90);
CREATE TABLE public.product_attribute_templates(
 template_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),template_code TEXT NOT NULL UNIQUE,
 system_key TEXT UNIQUE,name VARCHAR(100) NOT NULL CHECK(btrim(name)<>''),
 kind TEXT NOT NULL CHECK(kind IN ('common','category','process')),
 process_codes TEXT[] NOT NULL DEFAULT '{}',attribute_schema JSONB NOT NULL DEFAULT '[]',
 is_active BOOLEAN NOT NULL DEFAULT TRUE,revision INTEGER NOT NULL DEFAULT 1,version BIGINT NOT NULL DEFAULT 1,
 description TEXT NOT NULL DEFAULT '' CHECK(length(description)<=2000),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_by TEXT NOT NULL DEFAULT '系统'
);
CREATE TABLE public.product_attribute_template_versions(
 template_id UUID NOT NULL REFERENCES public.product_attribute_templates(template_id),revision INTEGER NOT NULL,
 name TEXT NOT NULL,kind TEXT NOT NULL,process_codes TEXT[] NOT NULL,attribute_schema JSONB NOT NULL,
 actor TEXT NOT NULL,reason TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),PRIMARY KEY(template_id,revision)
);
CREATE TRIGGER template_history_immutable BEFORE UPDATE OR DELETE ON public.product_attribute_template_versions FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();
CREATE SEQUENCE public.product_template_number_seq AS BIGINT;
ALTER TABLE public.products ALTER COLUMN category_id DROP NOT NULL,ALTER COLUMN template_revision DROP NOT NULL,
 ALTER COLUMN category SET DEFAULT '';
ALTER TABLE public.products ADD COLUMN manufacturing_processes TEXT[] NOT NULL DEFAULT '{}',
 ADD COLUMN delivery_state TEXT NOT NULL DEFAULT '' CHECK(delivery_state IN ('','毛坯','粗加工','精加工','装配成品')),
 ADD COLUMN supply_mode TEXT NOT NULL DEFAULT '' CHECK(supply_mode IN ('','自制','外购','委外','外购/自制','仅存量')),
 ADD COLUMN lifecycle_status TEXT CHECK(lifecycle_status IN ('开发中','启用','停用')),
 ADD COLUMN template_sources JSONB NOT NULL DEFAULT '[]',ADD COLUMN template_signature TEXT NOT NULL DEFAULT 'legacy',
 ADD COLUMN retired_attributes JSONB NOT NULL DEFAULT '{}',ADD COLUMN legacy_classification JSONB;
CREATE INDEX products_pending_classification ON public.products(product_id) WHERE category_id IS NULL;
CREATE INDEX products_processes ON public.products USING gin(manufacturing_processes);
CREATE INDEX products_delivery_state ON public.products(delivery_state);
CREATE INDEX products_material ON public.products((attributes->>'material'));

CREATE FUNCTION public.product_category_path(identifier UUID) RETURNS TEXT LANGUAGE sql STABLE AS $$
 WITH RECURSIVE chain AS(SELECT category_id,parent_id,name,0 AS depth FROM public.product_categories WHERE category_id=identifier
 UNION ALL SELECT c.category_id,c.parent_id,c.name,p.depth+1 FROM public.product_categories c JOIN chain p ON p.parent_id=c.category_id)
 SELECT string_agg(name,' / ' ORDER BY depth DESC) FROM chain
$$;
CREATE FUNCTION public.product_category_available(identifier UUID,selecting BOOLEAN DEFAULT TRUE) RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
 WITH RECURSIVE chain AS(SELECT * FROM public.product_categories WHERE category_id=identifier
 UNION ALL SELECT c.* FROM public.product_categories c JOIN chain p ON c.category_id=p.parent_id)
 SELECT EXISTS(SELECT 1 FROM public.product_categories c WHERE c.category_id=identifier AND NOT c.is_legacy
  AND (NOT selecting OR COALESCE(c.is_selectable,NOT EXISTS(SELECT 1 FROM public.product_categories child WHERE child.parent_id=c.category_id AND NOT child.is_legacy))))
 AND NOT EXISTS(SELECT 1 FROM chain WHERE NOT is_active OR is_legacy)
$$;

CREATE OR REPLACE FUNCTION public.validate_attribute_schema(schema JSONB) RETURNS VOID LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE f JSONB; k TEXT; keys TEXT[]='{}'; opt JSONB;other JSONB;
BEGIN
 IF jsonb_typeof(schema) IS DISTINCT FROM 'array' OR jsonb_array_length(schema)>120 OR octet_length(schema::text)>100000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='组合模板最多120个属性，且不超过100KB'; END IF;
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
CREATE FUNCTION public.compose_product_schema(identifier UUID,processes TEXT[] DEFAULT '{}') RETURNS JSONB LANGUAGE plpgsql STABLE SET search_path=public,pg_temp AS $$
DECLARE entry RECORD;field JSONB;prior JSONB;definitions JSONB='{}';ranks JSONB='{}';sources JSONB='[]';schema JSONB;model BOOLEAN=FALSE;rank INTEGER;
BEGIN
 IF cardinality(processes)>20 OR EXISTS(SELECT 1 FROM unnest(processes) chosen(value) WHERE NOT EXISTS(SELECT 1 FROM product_manufacturing_processes p WHERE p.code=chosen.value AND p.is_active)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效的制造工艺'; END IF;
 SELECT model_required INTO model FROM product_categories WHERE category_id=identifier;
 FOR entry IN
  WITH RECURSIVE chain AS(SELECT c.*,0 AS distance FROM product_categories c WHERE category_id=identifier
   UNION ALL SELECT c.*,p.distance+1 FROM product_categories c JOIN chain p ON c.category_id=p.parent_id),
  definitions AS(
   SELECT t.template_id::text AS id,t.name,t.revision,t.attribute_schema,0 AS priority,'common' AS source FROM product_attribute_templates t WHERE t.kind='common' AND t.is_active
   UNION ALL SELECT c.category_id::text,c.name,c.schema_revision,c.attribute_schema,100+(32-c.distance)*2,'inline' FROM chain c WHERE c.is_active AND NOT c.is_legacy
   UNION ALL SELECT t.template_id::text,t.name,t.revision,t.attribute_schema,101+(32-c.distance)*2,'category' FROM chain c CROSS JOIN LATERAL unnest(c.template_ids) id JOIN product_attribute_templates t ON t.template_id=id WHERE c.is_active AND NOT c.is_legacy AND t.is_active
   UNION ALL SELECT t.template_id::text,t.name,t.revision,t.attribute_schema,1000,'process' FROM product_attribute_templates t WHERE t.kind='process' AND t.is_active AND t.process_codes&&processes)
  SELECT * FROM definitions ORDER BY priority,id
 LOOP
  sources=sources||jsonb_build_array(jsonb_build_object('id',entry.id,'name',entry.name,'revision',entry.revision,'kind',entry.source,'priority',entry.priority));
  FOR field IN SELECT value FROM jsonb_array_elements(entry.attribute_schema) LOOP
   field=jsonb_build_object('required',FALSE,'identity',FALSE,'searchable',FALSE)||field;
   prior=definitions->(field->>'key');rank=(ranks->>(field->>'key'))::integer;
   IF prior IS NOT NULL AND (prior->>'type'<>field->>'type' OR (rank=entry.priority AND prior IS DISTINCT FROM field)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数模板冲突：'||(field->>'label')||'；同层定义须一致，稳定参数编码不可改变类型'; END IF;
   IF prior IS NOT NULL THEN field=field||jsonb_build_object('identity',(prior->>'identity')::boolean OR (field->>'identity')::boolean,'required',(prior->>'required')::boolean OR (field->>'required')::boolean); END IF;
   definitions=jsonb_set(definitions,ARRAY[field->>'key'],field);ranks=jsonb_set(ranks,ARRAY[field->>'key'],to_jsonb(entry.priority));
  END LOOP;
 END LOOP;
 SELECT COALESCE(jsonb_agg(value ORDER BY (ranks->>key)::integer,key),'[]') INTO schema FROM jsonb_each(definitions);
 PERFORM validate_attribute_schema(schema);
 RETURN jsonb_build_object('attribute_schema',schema,'template_sources',sources,'signature',md5(sources::text||schema::text),'model_required',COALESCE(model,FALSE));
END $$;

CREATE FUNCTION public.validate_stable_product_parameters(schema JSONB) RETURNS VOID LANGUAGE plpgsql STABLE AS $$
DECLARE field JSONB;
BEGIN
 FOR field IN SELECT value FROM jsonb_array_elements(schema) LOOP
  IF EXISTS(SELECT 1 FROM (SELECT attribute_schema FROM public.product_categories UNION ALL SELECT attribute_schema FROM public.product_attribute_templates) definitions CROSS JOIN LATERAL jsonb_array_elements(definitions.attribute_schema) prior WHERE prior->>'key'=field->>'key' AND prior->>'type'<>field->>'type') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='稳定参数编码不可改变数据类型：'||(field->>'label')||'；请新建参数编码';
  END IF;
 END LOOP;
END $$;
CREATE OR REPLACE FUNCTION public.guard_product_category() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE ancestor UUID;depth INTEGER=0;n TEXT;max_depth INTEGER;
BEGIN
 PERFORM pg_advisory_xact_lock(210021);
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类保留历史，请停用，不可物理删除'; END IF;
 PERFORM validate_attribute_schema(NEW.attribute_schema);
 IF TG_OP='INSERT' THEN PERFORM validate_stable_product_parameters(NEW.attribute_schema);
 ELSE PERFORM validate_stable_product_parameters((SELECT COALESCE(jsonb_agg(f),'[]') FROM jsonb_array_elements(NEW.attribute_schema) f WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(OLD.attribute_schema) oldf WHERE oldf->>'key'=f->>'key' AND oldf->>'type'=f->>'type')));END IF;
 IF cardinality(NEW.applicable_scopes)=0 OR NOT NEW.applicable_scopes<@ARRAY['product','raw','auxiliary','tool','packaging','spares']::text[] THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请至少选择一个有效适用范围'; END IF;
 IF EXISTS(SELECT 1 FROM unnest(NEW.template_ids) id WHERE NOT EXISTS(SELECT 1 FROM product_attribute_templates t WHERE t.template_id=id AND t.kind='category' AND (t.is_active OR (TG_OP='UPDATE' AND id=ANY(OLD.template_ids))))) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类只能关联启用的分类参数模板'; END IF;
 IF NEW.is_legacy AND NEW.is_active THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='旧兜底分类仅供历史展示，不可重新启用'; END IF;
 ancestor=NEW.parent_id;
 WHILE ancestor IS NOT NULL LOOP
  depth=depth+1;IF ancestor=NEW.category_id OR depth>31 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类不可移动到自身或子分类，最多支持32层'; END IF;
  SELECT parent_id INTO ancestor FROM product_categories WHERE category_id=ancestor;
 END LOOP;
 IF TG_OP='UPDATE' AND NEW.parent_id IS DISTINCT FROM OLD.parent_id THEN
  WITH RECURSIVE descendants AS(SELECT category_id,0 AS d FROM product_categories WHERE category_id=OLD.category_id UNION ALL SELECT c.category_id,p.d+1 FROM product_categories c JOIN descendants p ON c.parent_id=p.category_id) SELECT max(d) INTO max_depth FROM descendants;
  IF depth+COALESCE(max_depth,0)>31 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='移动后子树将超过32层'; END IF;
 END IF;
 IF TG_OP='INSERT' THEN
  IF NEW.category_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类编号由系统生成'; END IF;
  n=nextval('product_category_number_seq')::text;NEW.category_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');NEW.version=1;NEW.schema_revision=1;
 ELSE
  IF (NEW.category_id,NEW.category_code,NEW.system_key,NEW.is_legacy) IS DISTINCT FROM (OLD.category_id,OLD.category_code,OLD.system_key,OLD.is_legacy) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类身份及历史标记不可改写'; END IF;
  NEW.version=OLD.version+1;NEW.schema_revision=OLD.schema_revision+1;
 END IF;
 NEW.updated_by=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'系统');NEW.updated_at=clock_timestamp();RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION public.snapshot_product_category() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO public.product_category_versions(category_id,revision,name,model_required,attribute_schema,template_ids,configuration,actor,reason)
 VALUES(NEW.category_id,NEW.schema_revision,NEW.name,NEW.model_required,NEW.attribute_schema,NEW.template_ids,to_jsonb(NEW),NEW.updated_by,COALESCE(NULLIF(current_setting('app.product_reason',TRUE),''),'初始化分类')) ON CONFLICT DO NOTHING;RETURN NULL;
END $$;
CREATE FUNCTION public.guard_product_template() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE n TEXT;
BEGIN
 PERFORM pg_advisory_xact_lock(210021);
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='模板保留版本历史，请停用'; END IF;
 PERFORM validate_attribute_schema(NEW.attribute_schema);
 IF TG_OP='INSERT' THEN PERFORM validate_stable_product_parameters(NEW.attribute_schema);
 ELSE PERFORM validate_stable_product_parameters((SELECT COALESCE(jsonb_agg(f),'[]') FROM jsonb_array_elements(NEW.attribute_schema) f WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(OLD.attribute_schema) oldf WHERE oldf->>'key'=f->>'key' AND oldf->>'type'=f->>'type')));END IF;
 IF cardinality(NEW.process_codes)>20 OR EXISTS(SELECT 1 FROM unnest(NEW.process_codes) chosen(value) WHERE NOT EXISTS(SELECT 1 FROM product_manufacturing_processes p WHERE p.code=chosen.value)) OR (NEW.kind='process')<>(cardinality(NEW.process_codes)>0) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='制造专项模板须选择适用工艺，其他模板不设置工艺'; END IF;
 IF TG_OP='INSERT' THEN
  IF NEW.template_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='模板编号由系统生成'; END IF;
  n=nextval('product_template_number_seq')::text;NEW.template_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');NEW.revision=1;NEW.version=1;
 ELSE
  IF (NEW.template_id,NEW.template_code,NEW.system_key) IS DISTINCT FROM (OLD.template_id,OLD.template_code,OLD.system_key) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='模板身份不可修改'; END IF;
  NEW.revision=OLD.revision+1;NEW.version=OLD.version+1;
 END IF;
 NEW.updated_by=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'系统');NEW.updated_at=clock_timestamp();RETURN NEW;
END $$;
CREATE FUNCTION public.snapshot_product_template() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO product_attribute_template_versions(template_id,revision,name,kind,process_codes,attribute_schema,actor,reason)
 VALUES(NEW.template_id,NEW.revision,NEW.name,NEW.kind,NEW.process_codes,NEW.attribute_schema,NEW.updated_by,COALESCE(NULLIF(current_setting('app.product_reason',TRUE),''),'初始化模板'));RETURN NULL;
END $$;
CREATE TRIGGER template_rules BEFORE INSERT OR UPDATE OR DELETE ON public.product_attribute_templates FOR EACH ROW EXECUTE FUNCTION public.guard_product_template();
CREATE TRIGGER template_snapshot AFTER INSERT OR UPDATE ON public.product_attribute_templates FOR EACH ROW EXECUTE FUNCTION public.snapshot_product_template();

CREATE FUNCTION public.product_configuration_admin(uid UUID,csrf TEXT,reason TEXT) RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 UPDATE auth.user_admin_guard SET revision=revision+1 WHERE id=1;
 IF NOT EXISTS(SELECT 1 FROM auth.users u JOIN auth.sessions s USING(user_id) WHERE u.user_id=uid AND u.is_active AND u.role='admin' AND NOT u.must_change_password AND s.csrf_token=csrf AND s.expires_at>now()) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='仅当前有效管理员可维护产品分类和模板'; END IF;
 IF length(btrim(reason)) NOT BETWEEN 1 AND 2000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请填写修改原因'; END IF;
 PERFORM set_config('app.actor',(SELECT username FROM auth.users WHERE user_id=uid),TRUE);PERFORM set_config('app.product_reason',reason,TRUE);
 PERFORM public.inventory_lock_for_write();PERFORM pg_advisory_xact_lock(210021);
END $$;
CREATE OR REPLACE FUNCTION public.save_product_category(payload JSONB,identifier UUID,expected BIGINT,uid UUID,csrf TEXT,reason TEXT) RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result UUID;candidate RECORD;processes TEXT[];
BEGIN
 PERFORM public.product_configuration_admin(uid,csrf,reason);
 IF identifier IS NULL THEN
  INSERT INTO public.product_categories(parent_id,name,is_active,model_required,attribute_schema,sort_order,description,is_selectable,applicable_scopes,template_ids)
  VALUES((payload->>'parent_id')::uuid,payload->>'name',(payload->>'is_active')::boolean,(payload->>'model_required')::boolean,payload->'attribute_schema',(payload->>'sort_order')::integer,COALESCE(payload->>'description',''),(payload->>'is_selectable')::boolean,ARRAY(SELECT jsonb_array_elements_text(payload->'applicable_scopes')),ARRAY(SELECT jsonb_array_elements_text(payload->'template_ids'))::uuid[]) RETURNING category_id INTO result;
 ELSE
  UPDATE public.product_categories SET parent_id=(payload->>'parent_id')::uuid,name=payload->>'name',is_active=(payload->>'is_active')::boolean,model_required=(payload->>'model_required')::boolean,attribute_schema=payload->'attribute_schema',sort_order=(payload->>'sort_order')::integer,description=COALESCE(payload->>'description',''),is_selectable=(payload->>'is_selectable')::boolean,applicable_scopes=ARRAY(SELECT jsonb_array_elements_text(payload->'applicable_scopes')),template_ids=ARRAY(SELECT jsonb_array_elements_text(payload->'template_ids'))::uuid[]
   WHERE category_id=identifier AND version=expected AND NOT is_legacy RETURNING category_id INTO result;
  IF result IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类已变化或属于历史分类，请刷新后重试'; END IF;
 END IF;
 SELECT array_agg(code) INTO processes FROM public.product_manufacturing_processes WHERE is_active;
 FOR candidate IN WITH RECURSIVE children AS(SELECT category_id FROM public.product_categories WHERE category_id=result UNION ALL SELECT c.category_id FROM public.product_categories c JOIN children p ON c.parent_id=p.category_id) SELECT category_id FROM children LOOP PERFORM public.compose_product_schema(candidate.category_id,COALESCE(processes,'{}'));END LOOP;RETURN result;
END $$;
CREATE FUNCTION public.save_product_template(payload JSONB,identifier UUID,expected BIGINT,uid UUID,csrf TEXT,reason TEXT) RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result UUID;candidate RECORD;processes TEXT[];
BEGIN
 PERFORM public.product_configuration_admin(uid,csrf,reason);
 IF identifier IS NULL THEN
  INSERT INTO public.product_attribute_templates(name,kind,process_codes,attribute_schema,is_active,description)
  VALUES(payload->>'name',payload->>'kind',ARRAY(SELECT jsonb_array_elements_text(payload->'process_codes')),payload->'attribute_schema',(payload->>'is_active')::boolean,COALESCE(payload->>'description','')) RETURNING template_id INTO result;
 ELSE
  UPDATE public.product_attribute_templates SET name=payload->>'name',kind=payload->>'kind',process_codes=ARRAY(SELECT jsonb_array_elements_text(payload->'process_codes')),attribute_schema=payload->'attribute_schema',is_active=(payload->>'is_active')::boolean,description=COALESCE(payload->>'description','') WHERE template_id=identifier AND version=expected RETURNING template_id INTO result;
  IF result IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='模板已被修改，请刷新后重试'; END IF;
 END IF;
 SELECT array_agg(code) INTO processes FROM public.product_manufacturing_processes WHERE is_active;
 PERFORM public.compose_product_schema(NULL,COALESCE(processes,'{}'));
 FOR candidate IN SELECT category_id FROM public.product_categories WHERE is_active AND NOT is_legacy LOOP PERFORM public.compose_product_schema(candidate.category_id,COALESCE(processes,'{}'));END LOOP;
 RETURN result;
END $$;
REVOKE ALL ON FUNCTION public.product_configuration_admin(UUID,TEXT,TEXT),public.save_product_template(JSONB,UUID,BIGINT,UUID,TEXT,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.save_product_template(JSONB,UUID,BIGINT,UUID,TEXT,TEXT) TO mcp_writer;
GRANT SELECT ON public.product_attribute_templates,public.product_attribute_template_versions,public.product_manufacturing_processes TO dsh_operator,mcp_writer;

CREATE TABLE public.product_taxonomy_initializations(key TEXT PRIMARY KEY,created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE FUNCTION public.seed_product_category(node JSONB,parent UUID DEFAULT NULL,inherited_scopes TEXT[] DEFAULT ARRAY['product']) RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE identifier UUID;child JSONB;scopes TEXT[]=COALESCE(ARRAY(SELECT jsonb_array_elements_text(node->'scopes')),'{}');links UUID[];required_model BOOLEAN;
BEGIN
 IF cardinality(scopes)=0 THEN scopes=inherited_scopes; END IF;
 SELECT category_id INTO identifier FROM product_categories WHERE system_key=node->>'key';
 IF identifier IS NULL THEN SELECT category_id INTO identifier FROM product_categories WHERE name=node->>'name' AND parent_id IS NOT DISTINCT FROM parent; END IF;
 IF identifier IS NULL THEN
  SELECT COALESCE(array_agg(t.template_id),'{}') INTO links FROM jsonb_array_elements_text(node->'templates') k JOIN product_attribute_templates t ON t.system_key=k;
  SELECT COALESCE((node->>'model_required')::boolean,(SELECT model_required FROM product_categories WHERE category_id=parent),TRUE) INTO required_model;
  INSERT INTO product_categories(parent_id,name,system_key,sort_order,applicable_scopes,template_ids,model_required)
  VALUES(parent,node->>'name',node->>'key',COALESCE((node->>'sort')::integer,10),scopes,links,required_model) RETURNING category_id INTO identifier;
 ELSIF (SELECT system_key FROM product_categories WHERE category_id=identifier)='fluid.valves' AND (SELECT parent_id FROM product_categories WHERE category_id=identifier) IS NULL THEN
  UPDATE product_categories SET parent_id=parent,template_ids=ARRAY(SELECT template_id FROM product_attribute_templates WHERE system_key='valve') WHERE category_id=identifier;
 END IF;
 FOR child IN SELECT value FROM jsonb_array_elements(node->'children') LOOP PERFORM seed_product_category(child,identifier,scopes); END LOOP;RETURN identifier;
END $$;
CREATE FUNCTION public.initialize_product_taxonomy() RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE item JSONB;root UUID;n TEXT;
BEGIN
 PERFORM inventory_lock();PERFORM pg_advisory_xact_lock(210021);
 IF EXISTS(SELECT 1 FROM product_taxonomy_initializations WHERE key='taxonomy-2026-12-v1') THEN RETURN; END IF;
 ALTER TABLE product_categories DISABLE TRIGGER category_rules;
 SELECT category_id INTO root FROM product_categories WHERE name='阀门' AND parent_id IS NULL;
 IF root IS NOT NULL THEN
  UPDATE product_categories SET system_key='fluid.valves' WHERE category_id=root;
  UPDATE product_categories SET system_key=CASE name WHEN '球阀' THEN 'fluid.valves.ball' WHEN '闸阀' THEN 'fluid.valves.gate' WHEN '截止阀' THEN 'fluid.valves.globe' WHEN '蝶阀' THEN 'fluid.valves.butterfly' WHEN '调节阀' THEN 'fluid.valves.control' END
  WHERE parent_id=root AND name IN ('球阀','闸阀','截止阀','蝶阀','调节阀');
 END IF;
 UPDATE product_categories SET is_active=FALSE,is_legacy=TRUE WHERE parent_id IS NULL AND name IN ('其他','未分类物料');
 ALTER TABLE product_categories ENABLE TRIGGER category_rules;
 ALTER TABLE product_attribute_templates DISABLE TRIGGER template_rules;
 FOR item IN SELECT value FROM jsonb_array_elements($templates$[{"key":"common","name":"通用技术参数","kind":"common","schema":[{"key":"material","label":"材料牌号","type":"text","searchable":true,"identity":true},{"key":"material_standard","label":"材料标准","type":"text","searchable":true},{"key":"unit_weight","label":"单件重量","type":"number","searchable":true,"unit":"kg","min":"0","precision":6},{"key":"drawing_number","label":"产品图号","type":"text","searchable":true,"identity":true},{"key":"generic_dimensions","label":"通用尺寸参数","type":"text","searchable":true},{"key":"technical_notes","label":"通用技术要求","type":"text","searchable":true}]},{"key":"valve","name":"阀门及零部件参数","schema":[{"key":"dn","label":"公称尺寸","type":"text","searchable":true,"identity":true},{"key":"pressure","label":"压力等级","type":"text","searchable":true,"identity":true},{"key":"connection","label":"连接方式","type":"text","searchable":true,"identity":true}]},{"key":"shaft","name":"轴类零件参数","schema":[{"key":"shaft_diameter","label":"轴径","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"shaft_length","label":"轴长","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"keyway","label":"键槽规格","type":"text","searchable":true,"identity":true}]},{"key":"gear","name":"齿轮参数","schema":[{"key":"module","label":"模数","type":"number","searchable":true,"min":"0","precision":6,"identity":true},{"key":"teeth","label":"齿数","type":"number","searchable":true,"min":"1","precision":0,"identity":true},{"key":"pressure_angle","label":"压力角","type":"number","searchable":true,"unit":"°","min":"0","max":"90","precision":4,"identity":true},{"key":"gear_width","label":"齿宽","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true}]},{"key":"flange","name":"法兰参数","schema":[{"key":"outer_diameter","label":"外径","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"inner_diameter","label":"内径","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"hole_pitch","label":"孔距","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"bolt_holes","label":"螺栓孔数量","type":"number","searchable":true,"min":"0","precision":0,"identity":true}]},{"key":"fastener","name":"紧固件参数","schema":[{"key":"thread","label":"螺纹规格","type":"text","searchable":true,"identity":true},{"key":"thread_pitch","label":"螺距","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"fastener_length","label":"长度","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"strength_grade","label":"强度等级","type":"text","searchable":true,"identity":true}]},{"key":"housing","name":"箱体及壳体参数","schema":[{"key":"length","label":"长度","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"width","label":"宽度","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"height","label":"高度","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"wall_thickness","label":"壁厚","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true}]},{"key":"seal","name":"密封件参数","schema":[{"key":"inner_diameter","label":"内径","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"outer_diameter","label":"外径","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"section_size","label":"截面尺寸","type":"number","searchable":true,"unit":"mm","min":"0","precision":6,"identity":true},{"key":"seal_material","label":"密封材料","type":"text","identity":true}]},{"key":"mould","name":"模具参数","schema":[{"key":"mould_type","label":"模具类型","type":"text","searchable":true},{"key":"cavities","label":"型腔数量","type":"number","searchable":true,"min":"1","precision":0,"identity":true},{"key":"mould_material","label":"模具材质","type":"text","searchable":true,"identity":true}]},{"key":"casting","name":"铸造专项参数","kind":"process","processes":["casting"],"schema":[{"key":"casting_method","label":"铸造方式","type":"text","searchable":true},{"key":"blank_weight","label":"毛坯重量","type":"number","searchable":true,"unit":"kg","min":"0","precision":6},{"key":"machining_allowance","label":"加工余量","type":"text","searchable":true},{"key":"casting_tolerance","label":"铸造公差","type":"text","searchable":true},{"key":"heat_treatment","label":"热处理要求","type":"text","searchable":true},{"key":"inspection_requirements","label":"检测要求","type":"text","searchable":true}]},{"key":"machining","name":"机加工专项参数","kind":"process","processes":["machining","turning","milling","grinding"],"schema":[{"key":"blank_source","label":"毛坯来源","type":"text","searchable":true},{"key":"finished_weight","label":"成品重量","type":"number","searchable":true,"unit":"kg","min":"0","precision":6},{"key":"surface_roughness","label":"表面粗糙度","type":"text","searchable":true},{"key":"dimensional_tolerance","label":"尺寸公差","type":"text","searchable":true},{"key":"geometric_tolerance","label":"形位公差","type":"text","searchable":true},{"key":"surface_treatment","label":"表面处理要求","type":"text","searchable":true}]}]$templates$::jsonb) LOOP
  PERFORM validate_attribute_schema(item->'schema');n=nextval('product_template_number_seq')::text;
  INSERT INTO product_attribute_templates(template_code,system_key,name,kind,process_codes,attribute_schema)
  VALUES(to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0'),item->>'key',item->>'name',COALESCE(item->>'kind','category'),ARRAY(SELECT jsonb_array_elements_text(item->'processes')),item->'schema') ON CONFLICT(system_key) DO NOTHING;
 END LOOP;
 ALTER TABLE product_attribute_templates ENABLE TRIGGER template_rules;
 FOR item IN SELECT value FROM jsonb_array_elements($tree$[{"key":"fluid","name":"流体设备及零部件","children":[{"key":"fluid.valves","name":"阀门","children":[{"key":"fluid.valves.ball","name":"球阀","children":[{"key":"fluid.valves.ball.1","name":"球阀成品","sort":10},{"key":"fluid.valves.ball.2","name":"球阀阀体","sort":20},{"key":"fluid.valves.ball.3","name":"球阀阀盖","sort":30},{"key":"fluid.valves.ball.4","name":"球阀球体","sort":40},{"key":"fluid.valves.ball.5","name":"球阀其他零部件","sort":50}],"sort":10},{"key":"fluid.valves.gate","name":"闸阀","children":[{"key":"fluid.valves.gate.1","name":"闸阀成品","sort":10},{"key":"fluid.valves.gate.2","name":"闸阀阀体","sort":20},{"key":"fluid.valves.gate.3","name":"闸阀阀盖","sort":30},{"key":"fluid.valves.gate.4","name":"闸板","sort":40}],"sort":20},{"key":"fluid.valves.globe","name":"截止阀","children":[{"key":"fluid.valves.globe.1","name":"截止阀成品","sort":10},{"key":"fluid.valves.globe.2","name":"截止阀阀体","sort":20},{"key":"fluid.valves.globe.3","name":"截止阀阀盖","sort":30},{"key":"fluid.valves.globe.4","name":"阀瓣","sort":40}],"sort":30},{"key":"fluid.valves.butterfly","name":"蝶阀","children":[{"key":"fluid.valves.butterfly.1","name":"蝶阀成品","sort":10},{"key":"fluid.valves.butterfly.2","name":"蝶阀阀体","sort":20},{"key":"fluid.valves.butterfly.3","name":"蝶板","sort":30}],"sort":40},{"key":"fluid.valves.check","name":"止回阀","sort":50},{"key":"fluid.valves.control","name":"调节阀","sort":60},{"key":"fluid.valves.safety","name":"安全阀","sort":70},{"key":"fluid.valves.reducing","name":"减压阀","sort":80},{"key":"fluid.valves.other","name":"其他阀门","sort":90}],"templates":["valve"],"sort":10},{"key":"fluid.pump","name":"泵","children":[{"key":"fluid.pump.1","name":"泵成品","sort":10},{"key":"fluid.pump.2","name":"泵体","sort":20},{"key":"fluid.pump.3","name":"泵盖","sort":30},{"key":"fluid.pump.4","name":"叶轮","sort":40}],"sort":20},{"key":"fluid.pipe","name":"管件","children":[{"key":"fluid.pipe.1","name":"弯头","sort":10},{"key":"fluid.pipe.2","name":"三通","sort":20},{"key":"fluid.pipe.3","name":"四通","sort":30},{"key":"fluid.pipe.4","name":"异径管","sort":40},{"key":"fluid.pipe.5","name":"管接头","sort":50}],"sort":30},{"key":"fluid.flange","name":"法兰","templates":["flange"],"sort":40},{"key":"fluid.parts","name":"流体设备专用零部件","sort":50}],"sort":10},{"key":"mechanical","name":"通用机械零部件","children":[{"key":"mechanical.shaft","name":"轴类零件","templates":["shaft"],"sort":10},{"key":"mechanical.1","name":"套筒类零件","sort":20},{"key":"mechanical.2","name":"盘类零件","sort":30},{"key":"mechanical.3","name":"环类零件","sort":40},{"key":"mechanical.housing","name":"箱体及壳体类零件","templates":["housing"],"sort":50},{"key":"mechanical.rest.1","name":"支架及底座类零件","sort":60},{"key":"mechanical.rest.2","name":"板类零件","sort":70},{"key":"mechanical.rest.3","name":"块类零件","sort":80},{"key":"mechanical.rest.4","name":"其他机械零部件","sort":90}],"sort":20},{"key":"transmission","name":"传动零部件","children":[{"key":"transmission.gear","name":"齿轮","templates":["gear"],"sort":10},{"key":"transmission.1","name":"齿条","sort":20},{"key":"transmission.2","name":"链轮","sort":30},{"key":"transmission.3","name":"带轮","sort":40},{"key":"transmission.4","name":"联轴器","sort":50},{"key":"transmission.5","name":"蜗轮蜗杆","sort":60},{"key":"transmission.6","name":"丝杠","sort":70},{"key":"transmission.7","name":"传动组件","sort":80}],"sort":30},{"key":"fasteners","name":"紧固件及连接件","children":[{"key":"fasteners.1","name":"螺栓","sort":10},{"key":"fasteners.2","name":"螺母","sort":20},{"key":"fasteners.3","name":"螺钉","sort":30},{"key":"fasteners.4","name":"垫圈","sort":40},{"key":"fasteners.5","name":"销轴","sort":50},{"key":"fasteners.6","name":"铆钉","sort":60},{"key":"fasteners.7","name":"卡环","sort":70},{"key":"fasteners.8","name":"其他连接件","sort":80}],"templates":["fastener"],"sort":40},{"key":"seals","name":"密封件","children":[{"key":"seals.rings","name":"密封圈","children":[{"key":"seals.o","name":"O 形圈","sort":10}],"sort":10},{"key":"seals.1","name":"密封垫片","sort":20},{"key":"seals.2","name":"填料","sort":30},{"key":"seals.3","name":"油封","sort":40},{"key":"seals.4","name":"机械密封","sort":50},{"key":"seals.5","name":"其他密封件","sort":60}],"templates":["seal"],"sort":50},{"key":"tooling","name":"模具及工装","children":[{"key":"tooling.1","name":"铸造模具","sort":10},{"key":"tooling.2","name":"冲压模具","sort":20},{"key":"tooling.3","name":"注塑模具","sort":30},{"key":"tooling.4","name":"锻造模具","sort":40},{"key":"tooling.5","name":"工装夹具","sort":50},{"key":"tooling.6","name":"检具","sort":60},{"key":"tooling.7","name":"其他工装","sort":70}],"templates":["mould"],"scopes":["product","tool"],"sort":60},{"key":"structures","name":"结构件","children":[{"key":"structures.1","name":"机架","sort":10},{"key":"structures.2","name":"钢结构件","sort":20},{"key":"structures.3","name":"焊接组件","sort":30},{"key":"structures.4","name":"钣金结构件","sort":40},{"key":"structures.5","name":"框架组件","sort":50},{"key":"structures.6","name":"其他结构件","sort":60}],"sort":70},{"key":"equipment","name":"机械设备及总成","children":[{"key":"equipment.1","name":"通用机械设备","sort":10},{"key":"equipment.2","name":"专用机械设备","sort":20},{"key":"equipment.3","name":"机械总成","sort":30},{"key":"equipment.4","name":"装配组件","sort":40}],"sort":80},{"key":"raw","name":"原材料","model_required":false,"children":[{"key":"raw.steel","name":"钢材","children":[{"key":"raw.steel.1","name":"棒材","sort":10},{"key":"raw.steel.2","name":"板材","sort":20},{"key":"raw.steel.3","name":"型材","sort":30}],"sort":10},{"key":"raw.charge","name":"铸造炉料","sort":20}],"scopes":["raw"],"sort":90},{"key":"auxiliary","name":"辅助材料","model_required":false,"children":[{"key":"auxiliary.1","name":"型砂","sort":10},{"key":"auxiliary.2","name":"树脂","sort":20},{"key":"auxiliary.3","name":"涂料","sort":30},{"key":"auxiliary.4","name":"切削液","sort":40}],"scopes":["auxiliary"],"sort":100},{"key":"tools","name":"刀具及量具","children":[{"key":"tools.1","name":"刀具","sort":10},{"key":"tools.2","name":"量具","sort":20}],"scopes":["tool"],"sort":110},{"key":"packaging","name":"包装材料","model_required":false,"children":[{"key":"packaging.1","name":"木箱","sort":10},{"key":"packaging.2","name":"纸箱","sort":20},{"key":"packaging.3","name":"托盘","sort":30}],"scopes":["packaging"],"sort":120},{"key":"spares","name":"维修备件","children":[{"key":"spares.1","name":"设备备件","sort":10},{"key":"spares.2","name":"维修耗材","sort":20}],"scopes":["spares"],"sort":130}]$tree$::jsonb) LOOP PERFORM seed_product_category(item);END LOOP;
 INSERT INTO product_taxonomy_initializations(key) VALUES('taxonomy-2026-12-v1');
END $$;
REVOKE ALL ON FUNCTION public.seed_product_category(JSONB,UUID,TEXT[]),public.initialize_product_taxonomy() FROM PUBLIC;
SELECT public.initialize_product_taxonomy();
-- Historical catch-all records become explicit pending-classification records, without guessing a leaf.
ALTER TABLE public.products DISABLE TRIGGER product_rules;
ALTER TABLE public.products DISABLE TRIGGER product_stock_sync;
UPDATE public.products SET lifecycle_status=CASE WHEN is_active THEN '启用' ELSE '停用' END;
SELECT set_config('app.product_reason','分类标准化：保留旧分类信息并标记待分类',TRUE);
UPDATE public.products p SET legacy_classification=jsonb_build_object('category_id',c.category_id,'name',c.name,'path',public.product_category_path(c.category_id)),category_id=NULL,template_revision=NULL,category='',version=p.version+1
 FROM public.product_categories c WHERE p.category_id=c.category_id AND c.is_legacy;
ALTER TABLE public.products ENABLE TRIGGER product_rules;
ALTER TABLE public.products ENABLE TRIGGER product_stock_sync;

CREATE FUNCTION public.validate_retired_product_attributes(data JSONB) RETURNS VOID LANGUAGE plpgsql AS $$
DECLARE pair RECORD;definition JSONB;
BEGIN
 IF jsonb_typeof(data) IS DISTINCT FROM 'object' OR octet_length(data::text)>200000 OR (SELECT count(*) FROM jsonb_object_keys(data))>120 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='暂存参数格式无效或超过120项/200KB'; END IF;
 FOR pair IN SELECT * FROM jsonb_each(data) LOOP
  definition=(pair.value->'definition')-'required_when'||jsonb_build_object('key',pair.key,'required',FALSE);
  IF definition IS NULL OR NOT(pair.value ? 'value') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='暂存参数须保留定义和原值'; END IF;
  PERFORM validate_attribute_schema(jsonb_build_array(definition));
  PERFORM normalize_product_attributes(jsonb_build_array(definition),jsonb_build_object(pair.key,pair.value->'value'));
 END LOOP;
END $$;
CREATE OR REPLACE FUNCTION public.enforce_product() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE c product_categories;f JSONB;oldf JSONB;resolved JSONB;schema JSONB;k TEXT;n TEXT;active_attrs JSONB='{}';archived JSONB;incoming JSONB;changed BOOLEAN;new_assignment BOOLEAN;validate_required BOOLEAN;model_required BOOLEAN;actor TEXT=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'MCP/数据库');
BEGIN
 PERFORM inventory_lock();
 IF TG_OP='DELETE' THEN
  IF product_referenced(OLD.product_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，请停用产品，不能删除'; END IF;
  DELETE FROM inventory_items WHERE product_id=OLD.product_id;RETURN OLD;
 END IF;
 IF TG_OP='UPDATE' THEN
  IF (NEW.product_id,NEW.product_code) IS DISTINCT FROM (OLD.product_id,OLD.product_code) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品标识和系统编号不可修改'; END IF;
  IF (to_jsonb(NEW)-'reference_epoch')=(to_jsonb(OLD)-'reference_epoch') THEN RETURN NEW; END IF;
  IF NEW.legacy_classification IS DISTINCT FROM OLD.legacy_classification THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='历史分类原始信息不可改写'; END IF;
 END IF;
 -- Legacy name-only callers resolve only unambiguous, formal classifications.
 IF (TG_OP='INSERT' AND NEW.category_id IS NULL AND btrim(NEW.category)<>'') OR (TG_OP='UPDATE' AND NEW.category IS DISTINCT FROM OLD.category AND NEW.category_id IS NOT DISTINCT FROM OLD.category_id AND btrim(NEW.category)<>'') THEN
  IF (SELECT count(*) FROM product_categories WHERE name=NEW.category AND NOT is_legacy)<>1 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类名称不存在或有重名，请按分类ID选择；未分类请保存为开发中'; END IF;
  SELECT category_id INTO NEW.category_id FROM product_categories WHERE name=NEW.category AND NOT is_legacy;
 END IF;
 IF NEW.lifecycle_status IS NULL OR (TG_OP='UPDATE' AND NEW.is_active IS DISTINCT FROM OLD.is_active AND NEW.lifecycle_status IS NOT DISTINCT FROM OLD.lifecycle_status) THEN NEW.lifecycle_status=CASE WHEN NEW.is_active THEN '启用' ELSE '停用' END; END IF;
 NEW.is_active=NEW.lifecycle_status='启用';
 new_assignment=TG_OP='INSERT' OR NEW.category_id IS DISTINCT FROM OLD.category_id;
 changed=new_assignment OR NEW.manufacturing_processes IS DISTINCT FROM OLD.manufacturing_processes OR NEW.template_signature='latest' OR (TG_OP='UPDATE' AND NEW.template_revision IS DISTINCT FROM OLD.template_revision);
 IF NEW.category_id IS NOT NULL THEN
  SELECT * INTO c FROM product_categories WHERE category_id=NEW.category_id FOR SHARE;
  IF NOT FOUND OR (new_assignment AND NOT product_category_available(NEW.category_id,TRUE)) OR (changed AND NOT new_assignment AND NOT product_category_available(NEW.category_id,FALSE)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效、启用且允许选择的分类；目录节点须明确允许直接选择'; END IF;
  NEW.category=c.name;
 ELSE
  NEW.category='';NEW.template_revision=NULL;
  IF NEW.is_active AND (TG_OP='INSERT' OR NOT OLD.is_active OR OLD.category_id IS NOT NULL) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='启用产品前必须选择有效产品分类；可先保存为开发中'; END IF;
 END IF;
 IF TG_OP='UPDATE' AND NEW.template_signature IS DISTINCT FROM OLD.template_signature AND NEW.template_signature<>'latest' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='模板签名由系统维护，请显式应用最新模板'; END IF;
 IF changed THEN
  resolved=compose_product_schema(NEW.category_id,NEW.manufacturing_processes);
  model_required=(resolved->>'model_required')::boolean;NEW.attribute_schema=resolved->'attribute_schema';NEW.template_sources=resolved->'template_sources';NEW.template_signature=resolved->>'signature';
  IF NEW.category_id IS NOT NULL THEN NEW.template_revision=c.schema_revision; END IF;
 ELSE
  SELECT v.model_required INTO model_required FROM product_category_versions v WHERE v.category_id=OLD.category_id AND v.revision=OLD.template_revision;NEW.attribute_schema=OLD.attribute_schema;NEW.template_sources=OLD.template_sources;NEW.template_signature=OLD.template_signature;
 END IF;
 validate_required=NEW.is_active AND NEW.category_id IS NOT NULL;
 IF validate_required AND NEW.product_type='标准品' AND model_required AND btrim(NEW.product_model)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='标准产品请填写规格型号，非标产品可选择定制品'; END IF;
 IF cardinality(NEW.manufacturing_processes)>20 OR EXISTS(SELECT 1 FROM unnest(NEW.manufacturing_processes) chosen(value) WHERE NOT EXISTS(SELECT 1 FROM product_manufacturing_processes p WHERE p.code=chosen.value AND (p.is_active OR (TG_OP='UPDATE' AND chosen.value=ANY(OLD.manufacturing_processes))))) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效制造工艺'; END IF;
 incoming=NEW.attributes;archived=CASE WHEN TG_OP='INSERT' THEN NEW.retired_attributes ELSE OLD.retired_attributes||NEW.retired_attributes END;
 -- Legacy valve fields remain compatible without defining the category tree in clients.
 FOREACH k IN ARRAY ARRAY['dn','pressure','material','connection','actuator'] LOOP
  IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.attribute_schema) item WHERE item->>'key'=k) THEN
   IF (TG_OP='INSERT' AND NOT(incoming ? k) AND COALESCE(to_jsonb(NEW)->>k,'')<>'') OR (TG_OP='UPDATE' AND to_jsonb(NEW)->k IS DISTINCT FROM to_jsonb(OLD)->k AND incoming->k IS NOT DISTINCT FROM OLD.attributes->k) THEN incoming=jsonb_set(incoming,ARRAY[k],to_jsonb(COALESCE(to_jsonb(NEW)->>k,''))); END IF;
   IF TG_OP='INSERT' AND incoming ? k AND COALESCE(to_jsonb(NEW)->>k,'')<>'' AND COALESCE(incoming->>k,'')<>COALESCE(to_jsonb(NEW)->>k,'') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='旧技术字段与品类属性不一致'; END IF;
   IF TG_OP='UPDATE' AND to_jsonb(NEW)->k IS DISTINCT FROM to_jsonb(OLD)->k AND incoming->k IS DISTINCT FROM OLD.attributes->k AND COALESCE(incoming->>k,'')<>COALESCE(to_jsonb(NEW)->>k,'') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='旧技术字段与品类属性不一致'; END IF;
  END IF;
 END LOOP;
 IF TG_OP='UPDATE' AND changed THEN
  FOR f IN SELECT value FROM jsonb_array_elements(OLD.attribute_schema) LOOP
   k=f->>'key';
   IF OLD.attributes ? k AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.attribute_schema) item WHERE item->>'key'=k AND item->>'type'=f->>'type') THEN
    archived=jsonb_set(archived,ARRAY[k],jsonb_build_object('definition',f,'value',COALESCE(incoming->k,OLD.attributes->k)));
   END IF;
  END LOOP;
 END IF;
 FOR f IN SELECT value FROM jsonb_array_elements(NEW.attribute_schema) LOOP
  k=f->>'key';
  IF incoming ? k THEN active_attrs=jsonb_set(active_attrs,ARRAY[k],incoming->k);
  ELSIF archived ? k AND archived->k->'definition'->>'type'=f->>'type' THEN active_attrs=jsonb_set(active_attrs,ARRAY[k],archived->k->'value');
  END IF;
 END LOOP;
 IF EXISTS(SELECT 1 FROM jsonb_object_keys(incoming) key WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.attribute_schema) item WHERE item->>'key'=key) AND NOT(archived ? key)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数不在当前模板中，请先保留为暂存参数或刷新模板'; END IF;
 SELECT COALESCE(jsonb_agg(CASE WHEN validate_required THEN value ELSE value-'required_when'||jsonb_build_object('required',FALSE) END),'[]') INTO schema FROM jsonb_array_elements(NEW.attribute_schema);
 NEW.attributes=normalize_product_attributes(schema,active_attrs);NEW.retired_attributes=archived;
 PERFORM validate_retired_product_attributes(archived);
 IF TG_OP='UPDATE' AND product_referenced(OLD.product_id) THEN
  IF (NEW.product_model,NEW.unit,NEW.stock_category) IS DISTINCT FROM (OLD.product_model,OLD.unit,OLD.stock_category) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，型号、单位和库存类别不可更换'; END IF;
  FOR f IN SELECT value FROM jsonb_array_elements(OLD.attribute_schema) WHERE COALESCE((value->>'identity')::boolean,FALSE) LOOP
   k=f->>'key';IF COALESCE(NEW.attributes->k,NEW.retired_attributes->k->'value') IS DISTINCT FROM OLD.attributes->k THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已被业务引用，关键规格不可修改'; END IF;
  END LOOP;
  FOR k IN SELECT key FROM jsonb_each(OLD.retired_attributes) WHERE COALESCE((value->'definition'->>'identity')::boolean,FALSE) LOOP
   IF COALESCE(NEW.attributes->k,NEW.retired_attributes->k->'value') IS DISTINCT FROM OLD.retired_attributes->k->'value' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已引用产品的历史关键规格不可改写'; END IF;
  END LOOP;
 END IF;
 IF length(COALESCE(NEW.attributes->>'dn',''))>50 OR length(COALESCE(NEW.attributes->>'pressure',''))>50 OR length(COALESCE(NEW.attributes->>'material',''))>100 OR length(COALESCE(NEW.attributes->>'connection',''))>100 OR length(COALESCE(NEW.attributes->>'actuator',''))>100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='兼容技术字段长度超限'; END IF;
 NEW.dn=COALESCE(NEW.attributes->>'dn','');NEW.pressure=COALESCE(NEW.attributes->>'pressure','');NEW.material=COALESCE(NEW.attributes->>'material','');NEW.connection=COALESCE(NEW.attributes->>'connection','');NEW.actuator=COALESCE(NEW.attributes->>'actuator','');
 IF TG_OP='UPDATE' THEN
  IF OLD.can_stock AND NOT NEW.can_stock AND EXISTS(SELECT 1 FROM inventory_items i WHERE i.product_id=OLD.product_id AND inventory_item_used(i.item_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品已有库存或BOM子件记录，不可关闭库存用途'; END IF;
  NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by;NEW.version=OLD.version+1;
 ELSE
  IF NEW.product_code IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='编号由系统自动生成，新增时请勿填写'; END IF;
  LOOP n=nextval('product_number_seq')::text;NEW.product_code=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0');EXIT WHEN NOT EXISTS(SELECT 1 FROM products WHERE product_code=NEW.product_code) AND NOT EXISTS(SELECT 1 FROM inventory_items WHERE item_code=NEW.product_code);END LOOP;
  NEW.version=1;NEW.reference_epoch=0;NEW.created_at=clock_timestamp();NEW.created_by=actor;
 END IF;
 IF TG_OP='INSERT' OR NEW.unit IS DISTINCT FROM OLD.unit OR (NEW.is_active AND NOT OLD.is_active) THEN
  PERFORM 1 FROM auth.base_data WHERE category='unit' AND code=NEW.unit AND is_active FOR SHARE;IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的基本单位'; END IF;
 END IF;
 NEW.updated_at=clock_timestamp();NEW.updated_by=actor;RETURN NEW;
END $$;

CREATE FUNCTION public.reclassify_products(records JSONB,target UUID,uid UUID,csrf TEXT,reason TEXT) RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE item JSONB;counted INTEGER=0;
BEGIN
 PERFORM public.product_configuration_admin(uid,csrf,reason);
 IF jsonb_typeof(records)<>'array' OR jsonb_array_length(records) NOT BETWEEN 1 AND 200 OR NOT public.product_category_available(target,TRUE) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择1至200个产品及有效目标分类'; END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(records) ORDER BY value->>'product_id' LOOP
  UPDATE public.products SET category_id=target,category=(SELECT name FROM public.product_categories WHERE category_id=target),template_signature='latest',change_reason=reason
  WHERE product_id=(item->>'product_id')::uuid AND version=(item->>'version')::bigint;
  IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='某项产品已被修改，请刷新后重新选择；本批次未修改'; END IF;counted=counted+1;
 END LOOP;RETURN counted;
END $$;
REVOKE ALL ON FUNCTION public.reclassify_products(JSONB,UUID,UUID,TEXT,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reclassify_products(JSONB,UUID,UUID,TEXT,TEXT) TO mcp_writer;

CREATE OR REPLACE FUNCTION public.enforce_product_reference() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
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
   IF p.category_id IS NULL OR NOT public.product_category_available(p.category_id,FALSE) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='产品待分类或分类已停用，请先完成分类再用于新业务'; END IF;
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

CREATE OR REPLACE FUNCTION public.product_inventory_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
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
  INSERT INTO products(product_name,product_model,unit,category,can_sell,can_purchase,can_manufacture,can_stock,stock_category,is_active,lifecycle_status)
   VALUES(NEW.item_name,NEW.model,NEW.unit,'',FALSE,NEW.sourcing IN ('外购','外购/自制'),NEW.sourcing IN ('自制','外购/自制'),TRUE,NEW.category,FALSE,'开发中') RETURNING * INTO p;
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
COMMIT;
