BEGIN;
-- Independent of the professional valve service; no inferred legacy assets.
CREATE SEQUENCE public.equipment_number_seq AS BIGINT;
CREATE TABLE public.equipment_guard(id INTEGER PRIMARY KEY CHECK(id=1),revision BIGINT NOT NULL DEFAULT 0);
INSERT INTO public.equipment_guard(id) VALUES(1);
CREATE TABLE public.equipment_categories(
 category_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),name VARCHAR(100) NOT NULL UNIQUE CHECK(btrim(name)<>''),
 attribute_schema JSONB NOT NULL DEFAULT '[]' CHECK(jsonb_typeof(attribute_schema)='array'),
 is_active BOOLEAN NOT NULL DEFAULT TRUE,version BIGINT NOT NULL DEFAULT 1
);
CREATE TABLE public.equipment_locations(
 location_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),parent_id UUID REFERENCES public.equipment_locations(location_id),
 name VARCHAR(100) NOT NULL CHECK(btrim(name)<>''),kind TEXT NOT NULL CHECK(kind IN ('工厂','车间','产线/工作中心','工位')),
 is_active BOOLEAN NOT NULL DEFAULT TRUE,version BIGINT NOT NULL DEFAULT 1,
 UNIQUE NULLS NOT DISTINCT(parent_id,name),CHECK(parent_id IS DISTINCT FROM location_id)
);
CREATE TABLE public.equipment(
 equipment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),equipment_code TEXT NOT NULL UNIQUE,
 name VARCHAR(100) NOT NULL CHECK(btrim(name)<>''),category_id UUID NOT NULL REFERENCES public.equipment_categories(category_id),
 location_id UUID NOT NULL REFERENCES public.equipment_locations(location_id),department VARCHAR(100) NOT NULL CHECK(btrim(department)<>''),
 owner_id UUID REFERENCES auth.users(user_id),parent_id UUID REFERENCES public.equipment(equipment_id),
 management_status TEXT NOT NULL DEFAULT '草稿' CHECK(management_status IN ('草稿','待验收','在用','封存','待报废','已报废')),
 criticality TEXT NOT NULL DEFAULT '一般' CHECK(criticality IN ('一般','重要','关键')),
 profile JSONB NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(profile)='object'),
 attribute_schema JSONB NOT NULL DEFAULT '[]',attributes JSONB NOT NULL DEFAULT '{}',
 version BIGINT NOT NULL DEFAULT 1,created_by TEXT NOT NULL,updated_by TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK(parent_id IS DISTINCT FROM equipment_id)
);
CREATE INDEX equipment_location ON public.equipment(location_id);
CREATE INDEX equipment_category ON public.equipment(category_id,management_status);
CREATE INDEX equipment_parent ON public.equipment(parent_id);
CREATE INDEX equipment_owner ON public.equipment(owner_id);
CREATE TABLE public.equipment_requests(request_id UUID PRIMARY KEY,payload JSONB NOT NULL,equipment_id UUID NOT NULL REFERENCES public.equipment(equipment_id));
CREATE TABLE public.equipment_entries(
 entry_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),equipment_id UUID NOT NULL REFERENCES public.equipment(equipment_id),
 kind TEXT NOT NULL CHECK(kind IN ('点检','保养','维修','故障','文档','备件','生产任务')),
 title VARCHAR(200) NOT NULL CHECK(btrim(title)<>''),details TEXT NOT NULL DEFAULT '' CHECK(length(details)<=10000),
 occurred_on DATE NOT NULL,status TEXT NOT NULL CHECK(status IN ('待处理','已完成','已取消')),
 url TEXT NOT NULL DEFAULT '',item_id UUID REFERENCES public.inventory_items(item_id),
 work_order_id UUID REFERENCES public.production_work_orders(work_order_id),
 created_by TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK(url='' OR url ~ '^https?://'),CHECK((kind='生产任务')=(work_order_id IS NOT NULL)),
 CHECK((kind='备件')=(item_id IS NOT NULL))
);
CREATE UNIQUE INDEX equipment_work_order_unique ON public.equipment_entries(equipment_id,work_order_id) WHERE work_order_id IS NOT NULL;
CREATE INDEX equipment_entries_register ON public.equipment_entries(equipment_id,created_at DESC);
CREATE TABLE public.equipment_changes(
 change_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,equipment_id UUID REFERENCES public.equipment(equipment_id),
 object_id UUID NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,before_data JSONB,after_data JSONB,
 actor TEXT NOT NULL,changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX equipment_changes_register ON public.equipment_changes(object_id,change_id DESC);

CREATE FUNCTION public.equipment_location_available(identifier UUID) RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
 WITH RECURSIVE ancestors AS (SELECT location_id,parent_id,is_active FROM public.equipment_locations WHERE location_id=identifier
 UNION ALL SELECT l.location_id,l.parent_id,l.is_active FROM public.equipment_locations l JOIN ancestors a ON l.location_id=a.parent_id)
 SELECT count(*)>0 AND bool_and(is_active) FROM ancestors
$$;

CREATE FUNCTION public.equipment_write(action TEXT,payload JSONB,identifier UUID,expected BIGINT,uid UUID,csrf TEXT,reason TEXT)
RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor TEXT;role_name TEXT;e equipment;old JSONB;result UUID;schema JSONB;f JSONB;value TEXT;p UUID;target TEXT;prior equipment_requests;
BEGIN
 -- Serialize graph edits and invalidate stale repeatable-read writers.
 UPDATE equipment_guard SET revision=revision+1 WHERE id=1;
 SELECT u.username,u.role INTO actor,role_name FROM auth.users u JOIN auth.sessions s USING(user_id)
 WHERE u.user_id=uid AND u.is_active AND NOT u.must_change_password AND u.role IN ('admin','operator')
 AND s.csrf_token=csrf AND s.expires_at>now() FOR SHARE OF u,s;
 IF actor IS NULL THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='当前账号无设备维护权限或会话已失效';END IF;
 IF btrim(COALESCE(reason,''))='' OR length(reason)>2000 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请填写操作原因';END IF;
 IF action='create' THEN
  IF NULLIF(payload->>'request_id','') IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新建请求标识缺失';END IF;
  SELECT * INTO prior FROM equipment_requests r WHERE r.request_id=(equipment_write.payload->>'request_id')::uuid;
  IF prior IS NOT NULL THEN
   IF prior.payload<>payload THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='此建档请求已保存，请刷新查看原档案';END IF;
   RETURN prior.equipment_id;
  END IF;
 END IF;
 IF action IN ('category','location') THEN
  IF role_name<>'admin' THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='仅管理员可维护设备分类与组织位置';END IF;
  IF action='category' THEN
   IF jsonb_typeof(payload->'attribute_schema')<>'array' OR jsonb_array_length(payload->'attribute_schema')>40 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类参数模板无效';END IF;
   IF EXISTS(SELECT 1 FROM jsonb_array_elements(payload->'attribute_schema') a WHERE COALESCE(a->>'key','') !~ '^[a-z][a-z0-9_]{0,39}$' OR btrim(COALESCE(a->>'label',''))='' OR a->>'type' NOT IN ('text','number'))
   OR (SELECT count(*)<>count(DISTINCT a->>'key') FROM jsonb_array_elements(payload->'attribute_schema') a) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数键、名称、类型无效或重复';END IF;
   IF identifier IS NULL THEN
    INSERT INTO equipment_categories(name,attribute_schema,is_active) VALUES(payload->>'name',payload->'attribute_schema',(payload->>'is_active')::boolean) RETURNING category_id INTO result;
   ELSE
    SELECT to_jsonb(c) INTO old FROM equipment_categories c WHERE category_id=identifier AND version=expected FOR UPDATE;
    IF old IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类已更新，请刷新后重试';END IF;
    UPDATE equipment_categories SET name=payload->>'name',attribute_schema=payload->'attribute_schema',is_active=(payload->>'is_active')::boolean,version=version+1 WHERE category_id=identifier;result=identifier;
   END IF;
  ELSE
   p=NULLIF(payload->>'parent_id','')::uuid;
   IF p IS NULL AND payload->>'kind'<>'工厂' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='根位置应为工厂，其他位置请选择上级';END IF;
   IF p IS NOT NULL THEN
    IF NOT equipment_location_available(p) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='父位置不存在或已停用';END IF;
    IF EXISTS(WITH RECURSIVE ancestors AS (SELECT location_id,parent_id FROM equipment_locations WHERE location_id=p UNION ALL SELECT l.location_id,l.parent_id FROM equipment_locations l JOIN ancestors a ON l.location_id=a.parent_id) SELECT 1 FROM ancestors WHERE location_id=identifier) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='组织位置不能形成循环';END IF;
    IF EXISTS(SELECT 1 FROM equipment_locations WHERE location_id=p AND array_position(ARRAY['工厂','车间','产线/工作中心','工位'],kind)>=array_position(ARRAY['工厂','车间','产线/工作中心','工位'],payload->>'kind')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='位置层级应按工厂、车间、产线或工作中心、工位排列';END IF;
   END IF;
   IF EXISTS(SELECT 1 FROM equipment_locations WHERE parent_id=identifier AND array_position(ARRAY['工厂','车间','产线/工作中心','工位'],kind)<=array_position(ARRAY['工厂','车间','产线/工作中心','工位'],payload->>'kind')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='位置类型与已有下级不兼容';END IF;
   IF identifier IS NULL THEN
    INSERT INTO equipment_locations(name,parent_id,kind,is_active) VALUES(payload->>'name',p,payload->>'kind',(payload->>'is_active')::boolean) RETURNING location_id INTO result;
   ELSE
    SELECT to_jsonb(l) INTO old FROM equipment_locations l WHERE location_id=identifier AND version=expected FOR UPDATE;
    IF old IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='位置已更新，请刷新后重试';END IF;
    UPDATE equipment_locations SET name=payload->>'name',parent_id=p,kind=payload->>'kind',is_active=(payload->>'is_active')::boolean,version=version+1 WHERE location_id=identifier;result=identifier;
   END IF;
  END IF;
 ELSE
  IF identifier IS NOT NULL THEN
   SELECT * INTO e FROM equipment WHERE equipment_id=identifier FOR UPDATE;
   IF e IS NULL OR e.version<>expected THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='设备已更新，请刷新档案后重试，输入已保留';END IF;
   old=to_jsonb(e);
  ELSIF action<>'create' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择设备';END IF;
  IF action IN ('create','edit') THEN
   IF action='edit' AND e.management_status='已报废' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已报废设备只读，保留历史';END IF;
   IF action='create' AND identifier IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新增设备不接受已有标识';END IF;
   IF action='create' OR e.category_id<>(payload->>'category_id')::uuid THEN
    SELECT attribute_schema INTO schema FROM equipment_categories WHERE category_id=(payload->>'category_id')::uuid AND is_active;
    IF schema IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的设备分类';END IF;
   ELSE schema=e.attribute_schema;END IF;
   IF action='edit' AND e.management_status<>'草稿' AND e.category_id<>(payload->>'category_id')::uuid THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='投用流程中的设备不能更换分类';END IF;
   IF NOT equipment_location_available((payload->>'location_id')::uuid) AND (action='create' OR e.location_id<>(payload->>'location_id')::uuid) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效组织位置';END IF;
   IF action='edit' AND (e.location_id,e.department,e.owner_id) IS DISTINCT FROM ((payload->>'location_id')::uuid,payload->>'department',NULLIF(payload->>'owner_id','')::uuid) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='位置、责任部门及负责人请通过变更归属操作修改';END IF;
   p=NULLIF(payload->>'parent_id','')::uuid;
   IF p IS NOT NULL THEN
    IF NOT EXISTS(SELECT 1 FROM equipment WHERE equipment_id=p AND management_status<>'已报废') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='父设备不存在或已报废';END IF;
    IF action='edit' AND e.management_status='在用' AND NOT EXISTS(SELECT 1 FROM equipment WHERE equipment_id=p AND management_status='在用') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='在用设备只能关联在用父设备';END IF;
    IF EXISTS(WITH RECURSIVE ancestors AS (SELECT equipment_id,parent_id FROM equipment WHERE equipment_id=p UNION ALL SELECT x.equipment_id,x.parent_id FROM equipment x JOIN ancestors a ON x.equipment_id=a.parent_id) SELECT 1 FROM ancestors WHERE equipment_id=identifier) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='设备结构不能形成循环';END IF;
   END IF;
   IF action='edit' AND e.management_status='在用' AND (COALESCE(payload->'profile'->>'accepted_on','')='' OR COALESCE(payload->'profile'->>'commissioned_on','')='') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='在用设备须保留验收日期和投用日期';END IF;
   IF NULLIF(payload->>'owner_id','') IS NOT NULL AND NOT EXISTS(SELECT 1 FROM auth.users WHERE user_id=(payload->>'owner_id')::uuid AND is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='负责人账号不存在或已停用';END IF;
   FOR f IN SELECT * FROM jsonb_array_elements(schema) LOOP
    value=payload->'attributes'->>(f->>'key');
    IF f->>'type'='number' AND COALESCE(value,'')<>'' THEN PERFORM value::numeric;END IF;
    IF action='edit' AND e.management_status='在用' AND COALESCE((f->>'required')::boolean,false) AND btrim(COALESCE(value,''))='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请补齐投用必填参数：'||(f->>'label');END IF;
   END LOOP;
   IF action='create' THEN
    INSERT INTO equipment(equipment_code,name,category_id,location_id,department,owner_id,parent_id,criticality,profile,attribute_schema,attributes,created_by,updated_by)
    VALUES('EQ-'||(SELECT lpad(n,greatest(8,length(n)),'0') FROM (SELECT nextval('equipment_number_seq')::text n) number),payload->>'name',(payload->>'category_id')::uuid,(payload->>'location_id')::uuid,payload->>'department',NULLIF(payload->>'owner_id','')::uuid,p,payload->>'criticality',payload->'profile',schema,payload->'attributes',actor,actor) RETURNING equipment_id INTO result;
   ELSE
    UPDATE equipment SET name=payload->>'name',category_id=(payload->>'category_id')::uuid,parent_id=p,criticality=payload->>'criticality',profile=payload->'profile',attribute_schema=schema,attributes=payload->'attributes',version=version+1,updated_at=clock_timestamp(),updated_by=actor WHERE equipment_id=identifier;result=identifier;
   END IF;
  ELSIF action IN ('transfer','status') THEN
   IF e.management_status='已报废' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已报废设备不能再次变更';END IF;
   IF EXISTS(SELECT 1 FROM equipment_entries r LEFT JOIN production_work_orders w USING(work_order_id) WHERE r.equipment_id=identifier AND ((r.kind='生产任务' AND w.status NOT IN ('已完工','已取消')) OR (r.kind IN ('维修','保养','故障') AND r.status='待处理'))) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='设备仍有关联未结生产任务或运维记录，请先处理';END IF;
   IF action='transfer' THEN
    IF NOT equipment_location_available((payload->>'location_id')::uuid) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='目标位置不存在或已停用';END IF;
    IF NULLIF(payload->>'owner_id','') IS NOT NULL AND NOT EXISTS(SELECT 1 FROM auth.users WHERE user_id=(payload->>'owner_id')::uuid AND is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='负责人无效';END IF;
    UPDATE equipment SET location_id=(payload->>'location_id')::uuid,department=payload->>'department',owner_id=NULLIF(payload->>'owner_id','')::uuid,version=version+1,updated_at=clock_timestamp(),updated_by=actor WHERE equipment_id=identifier;
   ELSE
    target=payload->>'management_status';
    IF NOT (e.management_status='草稿' AND target='待验收' OR e.management_status='待验收' AND target IN ('草稿','在用') OR e.management_status='在用' AND target IN ('封存','待报废') OR e.management_status='封存' AND target IN ('在用','待报废') OR e.management_status='待报废' AND target IN ('封存','已报废')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不允许的设备状态流转';END IF;
    IF target='已报废' AND role_name<>'admin' THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='报废确认仅管理员可执行';END IF;
    IF target IN ('封存','待报废','已报废') AND EXISTS(SELECT 1 FROM equipment WHERE parent_id=identifier AND management_status NOT IN ('封存','已报废')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先处理在用子设备';END IF;
    IF target='在用' THEN
     IF NOT EXISTS(SELECT 1 FROM equipment_categories WHERE category_id=e.category_id AND is_active) OR NOT equipment_location_available(e.location_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='分类或位置已停用，请先核对';END IF;
     IF e.parent_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM equipment WHERE equipment_id=e.parent_id AND management_status='在用') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='父设备未投用，请先核对设备结构';END IF;
     IF COALESCE(e.profile->>'accepted_on','')='' OR COALESCE(e.profile->>'commissioned_on','')='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='投用前请填写验收日期和投用日期';END IF;
     FOR f IN SELECT * FROM jsonb_array_elements(e.attribute_schema) LOOP
      IF COALESCE((f->>'required')::boolean,false) AND btrim(COALESCE(e.attributes->>(f->>'key'),''))='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请补齐投用必填参数：'||(f->>'label');END IF;
     END LOOP;
    END IF;
    UPDATE equipment SET management_status=target,version=version+1,updated_at=clock_timestamp(),updated_by=actor WHERE equipment_id=identifier;
   END IF;result=identifier;
  ELSIF action='entry' THEN
   IF e.management_status='已报废' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已报废档案不能新增业务记录';END IF;
   IF payload->>'kind'='生产任务' AND (e.management_status<>'在用' OR NOT EXISTS(SELECT 1 FROM production_work_orders WHERE work_order_id=(payload->>'work_order_id')::uuid AND status NOT IN ('已完工','已取消'))) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='只可关联在用设备与未结生产工单';END IF;
   INSERT INTO equipment_entries(equipment_id,kind,title,details,occurred_on,status,url,item_id,work_order_id,created_by)
   VALUES(identifier,payload->>'kind',payload->>'title',payload->>'details',(payload->>'occurred_on')::date,payload->>'status',payload->>'url',NULLIF(payload->>'item_id','')::uuid,NULLIF(payload->>'work_order_id','')::uuid,actor) RETURNING entry_id INTO result;
   UPDATE equipment SET version=version+1,updated_by=actor,updated_at=clock_timestamp() WHERE equipment_id=identifier;
  ELSIF action='close-entry' THEN
   SELECT to_jsonb(r) INTO old FROM equipment_entries r WHERE r.equipment_id=identifier AND r.entry_id=(payload->>'entry_id')::uuid;
   UPDATE equipment_entries SET status=payload->>'status' WHERE equipment_id=identifier AND entry_id=(payload->>'entry_id')::uuid AND kind IN ('点检','保养','维修','故障') AND status='待处理' RETURNING entry_id INTO result;
   IF result IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='记录不存在或已处理';END IF;
   UPDATE equipment SET version=version+1,updated_by=actor,updated_at=clock_timestamp() WHERE equipment_id=identifier;
  ELSE RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='设备操作无效';END IF;
 END IF;
 IF action='create' THEN INSERT INTO equipment_requests(request_id,payload,equipment_id) VALUES((payload->>'request_id')::uuid,payload,result);END IF;
 INSERT INTO equipment_changes(equipment_id,object_id,action,reason,before_data,after_data,actor)
 VALUES(CASE WHEN action IN ('category','location') THEN NULL ELSE COALESCE(identifier,result) END,COALESCE(identifier,result),action,reason,old,
 CASE WHEN action='category' THEN (SELECT to_jsonb(c) FROM equipment_categories c WHERE category_id=result)
 WHEN action='location' THEN (SELECT to_jsonb(l) FROM equipment_locations l WHERE location_id=result)
 WHEN action IN ('entry','close-entry') THEN (SELECT to_jsonb(r) FROM equipment_entries r WHERE entry_id=result)
 ELSE (SELECT to_jsonb(x) FROM equipment x WHERE equipment_id=result) END,actor);
 RETURN result;
END $$;
CREATE FUNCTION public.equipment_work_order_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM equipment_entries WHERE work_order_id=NEW.work_order_id) THEN
  UPDATE equipment_guard SET revision=revision+1 WHERE id=1;
  IF NEW.status NOT IN ('已完工','已取消') AND EXISTS(SELECT 1 FROM equipment_entries r JOIN equipment e USING(equipment_id) WHERE r.work_order_id=NEW.work_order_id AND e.management_status<>'在用') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='工单关联设备已停用，请先核对设备状态';
  END IF;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER equipment_availability BEFORE UPDATE OF status ON public.production_work_orders FOR EACH ROW EXECUTE FUNCTION public.equipment_work_order_guard();
REVOKE ALL ON public.equipment,public.equipment_categories,public.equipment_locations,public.equipment_entries,public.equipment_changes,public.equipment_guard,public.equipment_requests FROM PUBLIC,mcp_writer,dsh_operator;
GRANT SELECT ON public.equipment,public.equipment_categories,public.equipment_locations,public.equipment_entries,public.equipment_changes TO mcp_writer,dsh_operator;
REVOKE ALL ON FUNCTION public.equipment_write(TEXT,JSONB,UUID,BIGINT,UUID,TEXT,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.equipment_write(TEXT,JSONB,UUID,BIGINT,UUID,TEXT,TEXT) TO mcp_writer;
COMMIT;
