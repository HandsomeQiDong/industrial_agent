BEGIN;
CREATE SEQUENCE public.production_plan_number_seq AS BIGINT;
CREATE FUNCTION public.next_production_plan_number() RETURNS TEXT LANGUAGE sql VOLATILE AS $$
 SELECT 'PP-'||to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,GREATEST(6,length(n)),'0') FROM (SELECT nextval('public.production_plan_number_seq')::text AS n) s
$$;
CREATE TABLE public.production_plans (
 plan_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 plan_number VARCHAR(50) NOT NULL UNIQUE DEFAULT public.next_production_plan_number() CHECK(btrim(plan_number)<>''),
 order_id VARCHAR(50) NOT NULL REFERENCES public.orders(order_id),
 bom_id UUID REFERENCES public.product_boms(bom_id),
 owner_id UUID NOT NULL REFERENCES auth.users(user_id),
 owner_name VARCHAR(100) NOT NULL DEFAULT '',
 product VARCHAR(100) NOT NULL DEFAULT '', product_model VARCHAR(100) NOT NULL DEFAULT '', unit VARCHAR(20) NOT NULL DEFAULT '',
 quantity INTEGER NOT NULL CHECK(quantity>0),
 start_date DATE NOT NULL, finish_date DATE NOT NULL CHECK(finish_date>=start_date),
 priority VARCHAR(10) NOT NULL DEFAULT '普通' CHECK(priority IN ('普通','紧急')),
 status VARCHAR(20) NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已确认','已取消','已关闭')),
 delay_reason TEXT NOT NULL DEFAULT '' CHECK(length(delay_reason)<=2000),
 change_reason TEXT NOT NULL DEFAULT '' CHECK(length(change_reason)<=2000),
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=10000),
 order_snapshot JSONB NOT NULL DEFAULT '{}', history JSONB NOT NULL DEFAULT '[]',
 created_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库', updated_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
 confirmed_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX production_plans_order ON public.production_plans(order_id);
CREATE INDEX production_plans_bom ON public.production_plans(bom_id);
CREATE INDEX production_plans_owner ON public.production_plans(owner_id);
CREATE INDEX production_plans_register ON public.production_plans(start_date DESC,plan_id);
CREATE INDEX production_plans_reserved ON public.production_plans(order_id) WHERE status IN ('已确认','已关闭');

CREATE FUNCTION public.enforce_production_plan() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE ord orders; bom product_boms; owner_label TEXT; occupied BIGINT; actor TEXT=COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库'); before_values JSONB; after_values JSONB;
BEGIN
 IF TG_OP='DELETE' THEN
   IF OLD.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='只可删除草稿，正式计划请取消或关闭'; END IF;
   RETURN OLD;
 END IF;
 -- Every reservation serializes on its source order, including MCP/direct SQL.
 SELECT * INTO ord FROM orders WHERE order_id=NEW.order_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='来源订单不存在'; END IF;
 IF TG_OP='INSERT' THEN
   IF NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新增计划须从草稿开始'; END IF;
   NEW.created_by=actor; NEW.created_at=clock_timestamp(); NEW.confirmed_at=NULL; NEW.history='[]';
 ELSE
   IF (NEW.plan_id,NEW.plan_number,NEW.order_id,NEW.created_by,NEW.created_at) IS DISTINCT FROM
      (OLD.plan_id,OLD.plan_number,OLD.order_id,OLD.created_by,OLD.created_at) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='计划编号、来源订单和创建信息不可修改';
   END IF;
   IF OLD.status IN ('已取消','已关闭') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已取消或已关闭计划不可修改'; END IF;
   IF NEW.status<>OLD.status AND NOT ((OLD.status='草稿' AND NEW.status IN ('已确认','已取消')) OR
      (OLD.status='已确认' AND NEW.status IN ('草稿','已取消','已关闭'))) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不支持该计划状态流转';
   END IF;
   IF OLD.status='已确认' AND (NEW.quantity,NEW.bom_id,NEW.owner_id,NEW.start_date,NEW.finish_date,NEW.priority,NEW.delay_reason,NEW.remark) IS DISTINCT FROM
      (OLD.quantity,OLD.bom_id,OLD.owner_id,OLD.start_date,OLD.finish_date,OLD.priority,OLD.delay_reason,OLD.remark) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已确认计划资料冻结，请先撤销确认并说明变更原因';
   END IF;
   IF NEW.status<>OLD.status AND NEW.status IN ('草稿','已取消','已关闭') AND btrim(NEW.change_reason)='' THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='撤销确认、取消或关闭计划须填写原因';
   END IF;
   NEW.confirmed_at=OLD.confirmed_at; NEW.history=OLD.history;
 END IF;
 IF TG_OP='INSERT' OR NEW.status='草稿' OR (NEW.status='已确认' AND OLD.status='草稿') THEN
   IF ord.status IN ('已取消','已交付') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已取消或已交付订单不得新增、修改草稿或确认计划'; END IF;
   SELECT username INTO owner_label FROM auth.users WHERE user_id=NEW.owner_id AND is_active FOR SHARE;
   IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的负责账号'; END IF;
   NEW.owner_name=owner_label; NEW.product=ord.product; NEW.product_model=COALESCE(ord.product_model,''); NEW.unit=ord.unit;
   NEW.order_snapshot=jsonb_build_object('customer',ord.customer,'customer_id',ord.customer_id,'quantity',ord.quantity,'due_date',ord.due_date,'product',ord.product,'product_model',ord.product_model,'unit',ord.unit);
 ELSE
   NEW.owner_name=OLD.owner_name; NEW.product=OLD.product; NEW.product_model=OLD.product_model; NEW.unit=OLD.unit; NEW.order_snapshot=OLD.order_snapshot;
 END IF;
 -- Bump the serialization row when reservation membership changes. In repeatable
 -- read/serializable isolation this forces a retry rather than counting stale rows.
 IF (NEW.status IN ('已确认','已关闭')) IS DISTINCT FROM (TG_OP<>'INSERT' AND OLD.status IN ('已确认','已关闭')) THEN
   UPDATE orders SET updated_at=clock_timestamp() WHERE order_id=NEW.order_id;
 END IF;
 IF NEW.status='已确认' AND (TG_OP='INSERT' OR OLD.status='草稿') THEN
   IF NEW.bom_id IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='确认计划前请选择BOM版本'; END IF;
   SELECT * INTO bom FROM product_boms WHERE bom_id=NEW.bom_id FOR SHARE;
   IF NOT FOUND OR bom.status<>'已启用' OR bom.valid_from>NEW.start_date OR (bom.valid_to IS NOT NULL AND bom.valid_to<NEW.start_date) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM须已启用，且在计划开工日有效';
   END IF;
   IF bom.product_name<>ord.product OR bom.product_model<>COALESCE(ord.product_model,'') OR bom.unit<>ord.unit
      OR (bom.customer_id IS NOT NULL AND bom.customer_id IS DISTINCT FROM ord.customer_id)
      OR (ord.bom_id IS NOT NULL AND ord.bom_id<>NEW.bom_id) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM与订单产品、规格、单位、客户或已指定版本不匹配';
   END IF;
   SELECT COALESCE(sum(quantity),0) INTO occupied FROM production_plans WHERE order_id=NEW.order_id AND status IN ('已确认','已关闭') AND plan_id<>NEW.plan_id;
   IF occupied+NEW.quantity>ord.quantity THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=format('该订单剩余可安排数量为 %s %s，请调整计划数量',GREATEST(ord.quantity-occupied,0),ord.unit);
   END IF;
   IF NEW.finish_date>ord.due_date AND btrim(NEW.delay_reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='计划完工晚于订单交期，请填写延期风险原因'; END IF;
   NEW.confirmed_at=clock_timestamp();
 END IF;
 NEW.updated_by=actor; NEW.updated_at=clock_timestamp();
 before_values=CASE WHEN TG_OP='INSERT' THEN NULL ELSE to_jsonb(OLD)-ARRAY['history','updated_at','updated_by'] END;
 after_values=to_jsonb(NEW)-ARRAY['history','updated_at','updated_by'];
 NEW.history=NEW.history||jsonb_build_array(jsonb_build_object('at',NEW.updated_at,'by',actor,'reason',NEW.change_reason,'before',before_values,'after',after_values));
 RETURN NEW;
END $$;
CREATE TRIGGER production_plan_rules BEFORE INSERT OR UPDATE OR DELETE ON public.production_plans FOR EACH ROW EXECUTE FUNCTION public.enforce_production_plan();

CREATE FUNCTION public.protect_planned_order() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE reserved BIGINT;
BEGIN
 SELECT COALESCE(sum(quantity),0) INTO reserved FROM production_plans WHERE order_id=OLD.order_id AND status IN ('已确认','已关闭');
 IF reserved>0 THEN
   IF NEW.quantity<reserved THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单数量不能小于已确认和已关闭计划累计数量，请先调整计划'; END IF;
   IF (NEW.product,NEW.product_model,NEW.unit,NEW.customer_id,NEW.bom_id) IS DISTINCT FROM (OLD.product,OLD.product_model,OLD.unit,OLD.customer_id,OLD.bom_id) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已有有效生产计划，不能更换产品、规格、单位、客户或BOM';
   END IF;
 END IF;
 IF NEW.status='已取消' AND EXISTS(SELECT 1 FROM production_plans WHERE order_id=OLD.order_id AND status='已确认') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先取消该订单尚未关闭的已确认生产计划';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER orders_production_plans BEFORE UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.protect_planned_order();
GRANT SELECT ON public.production_plans TO dsh_operator;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.production_plans TO mcp_writer;
GRANT USAGE ON SEQUENCE public.production_plan_number_seq TO mcp_writer;
COMMIT;
