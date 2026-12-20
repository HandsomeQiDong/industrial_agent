BEGIN;
CREATE TABLE public.org_control(id smallint PRIMARY KEY CHECK(id=1),permissions_enabled boolean NOT NULL DEFAULT false,version bigint NOT NULL DEFAULT 1,reason text NOT NULL DEFAULT '',updated_at timestamptz NOT NULL DEFAULT now(),updated_by text NOT NULL DEFAULT '');
INSERT INTO public.org_control(id) VALUES(1);
CREATE SEQUENCE public.employee_number_seq;
CREATE FUNCTION public.employee_number() RETURNS text LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=public,pg_temp AS $$
 SELECT to_char(now() AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,GREATEST(6,length(n)),'0') FROM (SELECT nextval('employee_number_seq')::text n)s
$$;
CREATE TABLE public.org_units(
 unit_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),parent_id uuid REFERENCES org_units(unit_id),
 name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),kind text NOT NULL CHECK(kind IN ('公司','部门','车间','班组')),
 leader_id uuid,active boolean NOT NULL DEFAULT true,sort_order integer NOT NULL DEFAULT 0,remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT '',
 UNIQUE NULLS NOT DISTINCT(parent_id,name),CHECK(parent_id IS DISTINCT FROM unit_id)
);
CREATE TABLE public.org_employees(
 employee_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),employee_code text NOT NULL UNIQUE DEFAULT employee_number(),
 name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),unit_id uuid NOT NULL REFERENCES org_units(unit_id),
 user_id uuid UNIQUE REFERENCES auth.users(user_id),employment text NOT NULL DEFAULT '在职' CHECK(employment IN ('在职','离职')),
 joined_date date NOT NULL,left_date date CHECK(left_date>=joined_date),phone text NOT NULL DEFAULT '' CHECK(length(phone)<=50),
 remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT '',
 CHECK((employment='离职')=(left_date IS NOT NULL))
);
ALTER TABLE org_units ADD FOREIGN KEY(leader_id) REFERENCES org_employees(employee_id);
CREATE TABLE public.org_positions(
 position_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),name text NOT NULL UNIQUE CHECK(length(trim(name)) BETWEEN 1 AND 100),
 grants jsonb NOT NULL DEFAULT '[]' CHECK(jsonb_typeof(grants)='array' AND jsonb_array_length(grants)<=20),active boolean NOT NULL DEFAULT true,
 remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT ''
);
CREATE TABLE public.org_memberships(
 membership_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),employee_id uuid NOT NULL REFERENCES org_employees(employee_id),unit_id uuid NOT NULL REFERENCES org_units(unit_id),position_id uuid NOT NULL REFERENCES org_positions(position_id),
 starts_on date NOT NULL,ends_on date CHECK(ends_on>=starts_on),active boolean NOT NULL DEFAULT true,remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT ''
);
CREATE TABLE public.org_cost_centers(
 center_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),code text NOT NULL UNIQUE CHECK(length(trim(code)) BETWEEN 1 AND 40),name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),unit_id uuid NOT NULL REFERENCES org_units(unit_id),active boolean NOT NULL DEFAULT true,remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT ''
);
CREATE TABLE public.org_resource_links(
 link_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),resource_kind text NOT NULL CHECK(resource_kind IN ('生产位置','货架','设备')),resource_id uuid NOT NULL,
 unit_id uuid NOT NULL REFERENCES org_units(unit_id),center_id uuid REFERENCES org_cost_centers(center_id),owner_id uuid REFERENCES org_employees(employee_id),active boolean NOT NULL DEFAULT true,snapshot jsonb NOT NULL DEFAULT '{}',remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT '',UNIQUE(resource_kind,resource_id)
);
CREATE TABLE public.org_responsibilities(
 responsibility_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),kind text NOT NULL CHECK(kind IN ('工单','检验','库存单据','成本核算','采购订单')),record_id uuid NOT NULL,
 unit_id uuid NOT NULL REFERENCES org_units(unit_id),workshop_id uuid REFERENCES org_units(unit_id),team_id uuid REFERENCES org_units(unit_id),owner_id uuid REFERENCES org_employees(employee_id),
 participants uuid[] NOT NULL DEFAULT '{}',center_id uuid REFERENCES org_cost_centers(center_id),snapshot jsonb NOT NULL DEFAULT '{}',remark text NOT NULL DEFAULT '' CHECK(length(remark)<=2000),
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT '',UNIQUE(kind,record_id),CHECK(cardinality(participants)<=100)
);
CREATE TABLE public.org_template_requests(request_id uuid PRIMARY KEY,company_name text NOT NULL,unit_id uuid NOT NULL REFERENCES org_units(unit_id));
CREATE INDEX ON org_units(parent_id);
CREATE INDEX ON org_employees(unit_id,employment);
CREATE INDEX ON org_memberships(employee_id,unit_id);
CREATE FUNCTION public.org_available(identifier uuid) RETURNS boolean LANGUAGE sql STABLE SET search_path=public,pg_temp AS $$
 WITH RECURSIVE p AS(SELECT unit_id,parent_id,active FROM org_units WHERE unit_id=identifier UNION ALL SELECT u.unit_id,u.parent_id,u.active FROM org_units u JOIN p ON p.parent_id=u.unit_id)
 SELECT count(*)>0 AND bool_and(active) FROM p
$$;
CREATE FUNCTION public.org_contains(ancestor uuid,child uuid) RETURNS boolean LANGUAGE sql STABLE SET search_path=public,pg_temp AS $$
 WITH RECURSIVE p AS(SELECT unit_id,parent_id FROM org_units WHERE unit_id=child UNION ALL SELECT u.unit_id,u.parent_id FROM org_units u JOIN p ON p.parent_id=u.unit_id)
 SELECT EXISTS(SELECT 1 FROM p WHERE unit_id=ancestor)
$$;
CREATE FUNCTION public.org_admin_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,auth,pg_temp AS $$
DECLARE u record; x jsonb; target uuid; label text; status_value text;
BEGIN
 PERFORM inventory_lock_for_write();
 IF session_user='mcp_writer' AND NOT EXISTS(SELECT 1 FROM auth.users WHERE username=current_setting('app.actor',true) AND role='admin' AND is_active AND NOT must_change_password) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='仅管理员可维护组织人事档案'; END IF;
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请停用或结束任职，保留历史记录'; END IF;
 IF TG_OP='UPDATE' THEN
  IF (to_jsonb(NEW)->>TG_ARGV[0]) IS DISTINCT FROM (to_jsonb(OLD)->>TG_ARGV[0]) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='档案标识不可修改'; END IF;
  NEW.version=OLD.version+1;
  IF TG_TABLE_NAME<>'org_control' THEN NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by; END IF;
 ELSE NEW.version=1;NEW.created_at=now();NEW.created_by=COALESCE(current_setting('app.actor',true),session_user); END IF;
 NEW.updated_at=now();NEW.updated_by=COALESCE(current_setting('app.actor',true),session_user);
 IF TG_TABLE_NAME='org_control' THEN
  IF trim(NEW.reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='调整岗位授权须填写原因'; END IF;
  RETURN NEW;
 ELSIF TG_TABLE_NAME='org_units' THEN
  IF EXISTS(SELECT 1 FROM org_units child WHERE child.parent_id=NEW.unit_id AND array_position(ARRAY['公司','部门','车间','班组'],child.kind)<=array_position(ARRAY['公司','部门','车间','班组'],NEW.kind)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='组织类型与现有下级冲突，请先核对下级组织'; END IF;
  IF NEW.parent_id IS NOT NULL THEN
   IF org_contains(NEW.unit_id,NEW.parent_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='组织层级不能形成循环'; END IF;
   SELECT * INTO u FROM org_units WHERE unit_id=NEW.parent_id;
   IF NEW.kind='公司' OR array_position(ARRAY['公司','部门','车间','班组'],u.kind)>=array_position(ARRAY['公司','部门','车间','班组'],NEW.kind) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请按公司、部门、车间、班组顺序设置上级'; END IF;
   IF NEW.active AND NOT org_available(NEW.parent_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='上级组织已停用'; END IF;
  ELSIF NEW.kind<>'公司' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='根组织须为公司'; END IF;
  IF NEW.active AND NEW.leader_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM org_employees WHERE employee_id=NEW.leader_id AND employment='在职' AND joined_date<=(now() AT TIME ZONE 'Asia/Shanghai')::date) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择在职负责人'; END IF;
 ELSIF TG_TABLE_NAME='org_employees' THEN
  IF TG_OP='UPDATE' AND NEW.employee_code<>OLD.employee_code THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='员工编号不可修改'; END IF;
  IF NEW.employment='在职' AND NOT org_available(NEW.unit_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的主部门'; END IF;
  IF NEW.user_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM auth.users WHERE user_id=NEW.user_id AND is_active) AND (TG_OP='INSERT' OR NEW.user_id IS DISTINCT FROM OLD.user_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='关联账号须处于启用状态'; END IF;
 ELSIF TG_TABLE_NAME='org_positions' THEN
  FOR x IN SELECT value FROM jsonb_array_elements(NEW.grants) LOOP
   IF COALESCE(x->>'capability','') NOT IN ('production.release','quality.release','inventory.post','purchase.confirm','cost.confirm','responsibility.edit') OR COALESCE(x->>'scope','') NOT IN ('本组织','本组织及下级','本人负责','全公司') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='岗位权限或数据范围无效'; END IF;
  END LOOP;
 ELSIF TG_TABLE_NAME='org_memberships' THEN
  IF NEW.active AND (NOT org_available(NEW.unit_id) OR NOT EXISTS(SELECT 1 FROM org_employees WHERE employee_id=NEW.employee_id AND employment='在职') OR NOT EXISTS(SELECT 1 FROM org_positions WHERE position_id=NEW.position_id AND active)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效组织、在职人员和启用岗位'; END IF;
  IF NEW.starts_on<(SELECT joined_date FROM org_employees WHERE employee_id=NEW.employee_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='任职日期不能早于入职日期'; END IF;
  IF NEW.active AND EXISTS(SELECT 1 FROM org_memberships m WHERE m.membership_id<>NEW.membership_id AND m.active AND m.employee_id=NEW.employee_id AND m.unit_id=NEW.unit_id AND m.position_id=NEW.position_id AND daterange(m.starts_on,m.ends_on,'[]')&&daterange(NEW.starts_on,NEW.ends_on,'[]')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同一岗位任职期间不能重叠'; END IF;
 ELSE
  IF NEW.active AND NOT org_available(NEW.unit_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效责任组织'; END IF;
  IF TG_TABLE_NAME='org_resource_links' THEN
   IF TG_OP='UPDATE' AND (NEW.resource_kind,NEW.resource_id) IS DISTINCT FROM (OLD.resource_kind,OLD.resource_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='资源标识不可更换，请维护原资源归属'; END IF;
   IF NEW.resource_kind='生产位置' THEN SELECT name INTO label FROM equipment_locations WHERE location_id=NEW.resource_id;
   ELSIF NEW.resource_kind='货架' THEN SELECT rack_name INTO label FROM inventory_racks WHERE rack_id=NEW.resource_id;
   ELSE SELECT name INTO label FROM equipment WHERE equipment_id=NEW.resource_id; END IF;
   IF label IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='关联资源不存在'; END IF;
   IF NEW.owner_id IS NOT NULL AND NEW.active AND NOT EXISTS(SELECT 1 FROM org_employees WHERE employee_id=NEW.owner_id AND employment='在职') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择在职保管人'; END IF;
   IF NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM org_cost_centers WHERE center_id=NEW.center_id AND active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用成本中心'; END IF;
   NEW.snapshot=jsonb_build_object('resource_name',label,'unit',(SELECT name FROM org_units WHERE unit_id=NEW.unit_id),'owner',(SELECT name FROM org_employees WHERE employee_id=NEW.owner_id),'center',(SELECT name FROM org_cost_centers WHERE center_id=NEW.center_id));
  END IF;
 END IF;
 RETURN NEW;
END $$;
DO $$ DECLARE r record; BEGIN
 FOR r IN SELECT * FROM(VALUES('org_units','unit_id'),('org_employees','employee_id'),('org_positions','position_id'),('org_memberships','membership_id'),('org_cost_centers','center_id'),('org_resource_links','link_id'),('org_control','id')) v(t,k) LOOP
  EXECUTE format('CREATE TRIGGER org_guard BEFORE INSERT OR UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION org_admin_guard(%L)',r.t,r.k);
  EXECUTE format('CREATE TRIGGER org_audit AFTER INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION fulfillment_audit(%L)',r.t,r.k);
 END LOOP;
END $$;
CREATE FUNCTION public.org_actor_allowed(cap text,organization uuid,owner uuid) RETURNS boolean LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=public,auth,pg_temp AS $$
DECLARE person record; actor record; day date=(now() AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
 IF NOT (SELECT permissions_enabled FROM org_control WHERE id=1) THEN RETURN true; END IF;
 SELECT * INTO actor FROM auth.users WHERE username=current_setting('app.actor',true) AND is_active AND NOT must_change_password;
 IF actor.role='admin' THEN RETURN true; END IF;
 IF actor.role IS DISTINCT FROM 'operator' THEN RETURN false; END IF;
 SELECT * INTO person FROM org_employees WHERE user_id=actor.user_id AND employment='在职' AND joined_date<=day AND org_available(unit_id);
 IF person.employee_id IS NULL THEN RETURN false; END IF;
 RETURN EXISTS(SELECT 1 FROM org_memberships m JOIN org_positions p USING(position_id) CROSS JOIN LATERAL jsonb_array_elements(p.grants) g
 WHERE m.employee_id=person.employee_id AND m.active AND p.active AND org_available(m.unit_id) AND m.starts_on<=day AND (m.ends_on IS NULL OR m.ends_on>=day) AND g->>'capability'=cap AND
 ((g->>'scope'='全公司' AND organization IS NOT NULL AND EXISTS(SELECT 1 FROM org_units company WHERE company.kind='公司' AND org_contains(company.unit_id,m.unit_id) AND org_contains(company.unit_id,organization))) OR
 (g->>'scope'='本组织' AND organization=m.unit_id) OR (g->>'scope'='本组织及下级' AND org_contains(m.unit_id,organization)) OR (g->>'scope'='本人负责' AND owner=person.employee_id)));
END $$;
CREATE FUNCTION public.org_responsibility_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE state text; person uuid; label text; center text;
BEGIN
 PERFORM inventory_lock_for_write();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='责任分配保留历史，不能删除'; END IF;
 IF TG_OP='UPDATE' AND (NEW.responsibility_id,NEW.kind,NEW.record_id) IS DISTINCT FROM (OLD.responsibility_id,OLD.kind,OLD.record_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='来源单据不可更换'; END IF;
 IF NOT org_actor_allowed('responsibility.edit',NEW.unit_id,CASE WHEN TG_OP='INSERT' THEN NULL ELSE NEW.owner_id END) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='缺少此组织范围的责任分配权限'; END IF;
 IF TG_OP='UPDATE' AND NOT org_actor_allowed('responsibility.edit',OLD.unit_id,OLD.owner_id) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='无权调整原组织的责任分配'; END IF;
 IF NEW.kind='工单' THEN SELECT status INTO state FROM production_work_orders WHERE work_order_id=NEW.record_id;label='草稿';
 ELSIF NEW.kind='检验' THEN SELECT status INTO state FROM quality_lots WHERE inspection_id=NEW.record_id;label='草稿';
 ELSIF NEW.kind='库存单据' THEN SELECT status INTO state FROM inventory_documents WHERE document_id=NEW.record_id;label='草稿';
 ELSIF NEW.kind='采购订单' THEN SELECT status INTO state FROM purchase_orders WHERE purchase_id=NEW.record_id;label='草稿';
 ELSE SELECT status INTO state FROM work_order_costs WHERE cost_id=NEW.record_id;label='草稿'; END IF;
 IF state IS NULL OR state<>label THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅可在业务草稿阶段登记或调整责任归属'; END IF;
 IF NOT org_available(NEW.unit_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='责任组织已停用'; END IF;
 IF NEW.workshop_id IS NOT NULL AND (NOT org_available(NEW.workshop_id) OR NOT org_contains(NEW.unit_id,NEW.workshop_id) OR (SELECT kind FROM org_units WHERE unit_id=NEW.workshop_id)<>'车间') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择责任组织下的有效车间'; END IF;
 IF NEW.team_id IS NOT NULL AND (NOT org_available(NEW.team_id) OR NOT org_contains(COALESCE(NEW.workshop_id,NEW.unit_id),NEW.team_id) OR (SELECT kind FROM org_units WHERE unit_id=NEW.team_id)<>'班组') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择责任组织或车间下的有效班组'; END IF;
 FOREACH person IN ARRAY array_append(NEW.participants,NEW.owner_id) LOOP
  IF person IS NOT NULL AND NOT EXISTS(SELECT 1 FROM org_employees WHERE employee_id=person AND employment='在职' AND joined_date<=(now() AT TIME ZONE 'Asia/Shanghai')::date AND org_available(unit_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='负责人及参与人员须为有效在职人员'; END IF;
 END LOOP;
 IF NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM org_cost_centers WHERE center_id=NEW.center_id AND active AND org_available(unit_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择有效成本中心'; END IF;
 NEW.snapshot=jsonb_build_object('unit',(SELECT name FROM org_units WHERE unit_id=NEW.unit_id),'workshop',(SELECT name FROM org_units WHERE unit_id=NEW.workshop_id),'team',(SELECT name FROM org_units WHERE unit_id=NEW.team_id),'owner',(SELECT name FROM org_employees WHERE employee_id=NEW.owner_id),'participants',(SELECT COALESCE(jsonb_agg(jsonb_build_object('id',employee_id,'name',name) ORDER BY name),'[]') FROM org_employees WHERE employee_id=ANY(NEW.participants)),'center',(SELECT name FROM org_cost_centers WHERE center_id=NEW.center_id));
 IF TG_OP='UPDATE' THEN NEW.version=OLD.version+1;NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by; ELSE NEW.version=1;NEW.created_at=now();NEW.created_by=COALESCE(current_setting('app.actor',true),session_user); END IF;
 NEW.updated_at=now();NEW.updated_by=COALESCE(current_setting('app.actor',true),session_user);
 RETURN NEW;
END $$;
CREATE TRIGGER org_responsibility BEFORE INSERT OR UPDATE OR DELETE ON org_responsibilities FOR EACH ROW EXECUTE FUNCTION org_responsibility_guard();
CREATE TRIGGER org_responsibility_audit AFTER INSERT OR UPDATE ON org_responsibilities FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('responsibility_id');
CREATE FUNCTION public.org_business_permission() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE cap text; entity_kind text; identifier uuid; r record;
BEGIN
 IF TG_TABLE_NAME='production_work_orders' AND NEW.status='已下达' AND OLD.status='草稿' THEN cap='production.release';entity_kind='工单';identifier=NEW.work_order_id;
 ELSIF TG_TABLE_NAME='quality_lots' AND ((NEW.status='已确认' AND OLD.status='草稿') OR (NEW.status='已作废' AND OLD.status='已确认')) THEN cap='quality.release';entity_kind='检验';identifier=NEW.inspection_id;
 ELSIF TG_TABLE_NAME='inventory_documents' AND NEW.status<>OLD.status AND NEW.status IN ('已过账','已冲销') THEN cap='inventory.post';entity_kind='库存单据';identifier=NEW.document_id;
 ELSIF TG_TABLE_NAME='work_order_costs' AND ((NEW.status='已确认' AND OLD.status='草稿') OR (NEW.status='已作废' AND OLD.status='已确认')) THEN cap='cost.confirm';entity_kind='成本核算';identifier=NEW.cost_id;
 ELSIF TG_TABLE_NAME='purchase_orders' AND ((NEW.status='已确认' AND OLD.status='草稿') OR (NEW.status='已取消' AND OLD.status='已确认')) THEN cap='purchase.confirm';entity_kind='采购订单';identifier=NEW.purchase_id;
 ELSE RETURN NEW; END IF;
 PERFORM inventory_lock_for_write();
 SELECT * INTO r FROM org_responsibilities WHERE org_responsibilities.kind=entity_kind AND record_id=identifier;
 IF NOT org_actor_allowed(cap,r.unit_id,r.owner_id) THEN RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='缺少岗位授权或单据责任归属，请联系管理员'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER org_permission BEFORE UPDATE ON production_work_orders FOR EACH ROW EXECUTE FUNCTION org_business_permission();
CREATE TRIGGER org_permission BEFORE UPDATE ON quality_lots FOR EACH ROW EXECUTE FUNCTION org_business_permission();
CREATE TRIGGER org_permission BEFORE UPDATE ON inventory_documents FOR EACH ROW EXECUTE FUNCTION org_business_permission();
CREATE TRIGGER org_permission BEFORE UPDATE ON work_order_costs FOR EACH ROW EXECUTE FUNCTION org_business_permission();
CREATE TRIGGER org_permission BEFORE UPDATE ON purchase_orders FOR EACH ROW EXECUTE FUNCTION org_business_permission();
GRANT SELECT ON org_units,org_employees,org_positions,org_memberships,org_cost_centers,org_resource_links,org_responsibilities,org_control TO dsh_operator;
GRANT SELECT,INSERT,UPDATE ON org_units,org_employees,org_positions,org_memberships,org_cost_centers,org_resource_links,org_responsibilities,org_control TO mcp_writer;
GRANT SELECT,INSERT ON org_template_requests TO mcp_writer;
CREATE FUNCTION public.org_resource_delete_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM org_resource_links WHERE resource_kind=TG_ARGV[0] AND resource_id=(to_jsonb(OLD)->>TG_ARGV[1])::uuid) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='资源已有组织归属记录，请停用并保留历史'; END IF;
 RETURN OLD;
END $$;
CREATE TRIGGER org_link_protect BEFORE DELETE ON equipment_locations FOR EACH ROW EXECUTE FUNCTION org_resource_delete_guard('生产位置','location_id');
CREATE TRIGGER org_link_protect BEFORE DELETE ON inventory_racks FOR EACH ROW EXECUTE FUNCTION org_resource_delete_guard('货架','rack_id');
CREATE TRIGGER org_link_protect BEFORE DELETE ON equipment FOR EACH ROW EXECUTE FUNCTION org_resource_delete_guard('设备','equipment_id');
COMMIT;
