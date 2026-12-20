BEGIN;
CREATE SEQUENCE public.production_work_order_number_seq AS BIGINT;
CREATE FUNCTION public.next_work_order_number() RETURNS TEXT LANGUAGE sql VOLATILE AS $$
 SELECT 'WO-'||to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,GREATEST(6,length(n)),'0') FROM (SELECT nextval('public.production_work_order_number_seq')::text n) s
$$;
CREATE TABLE public.production_work_orders (
 work_order_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 work_order_number VARCHAR(50) NOT NULL UNIQUE DEFAULT public.next_work_order_number(),
 plan_id UUID NOT NULL REFERENCES public.production_plans(plan_id),
 order_id VARCHAR(50) NOT NULL REFERENCES public.orders(order_id), bom_id UUID NOT NULL REFERENCES public.product_boms(bom_id),
 product VARCHAR(100) NOT NULL DEFAULT '',product_model VARCHAR(100) NOT NULL DEFAULT '',unit VARCHAR(20) NOT NULL DEFAULT '',
 owner_id UUID NOT NULL REFERENCES auth.users(user_id),owner_name VARCHAR(100) NOT NULL DEFAULT '',
 quantity INTEGER NOT NULL CHECK(quantity>0),start_date DATE NOT NULL,finish_date DATE NOT NULL CHECK(finish_date>=start_date),
 status VARCHAR(20) NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已下达','生产中','已暂停','已完工','已取消')),
 correction_only BOOLEAN NOT NULL DEFAULT false,reason TEXT NOT NULL DEFAULT '' CHECK(length(reason)<=2000),
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=10000),
 started_at TIMESTAMPTZ,finished_at TIMESTAMPTZ,history JSONB NOT NULL DEFAULT '[]',
 created_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',updated_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX work_orders_plan ON public.production_work_orders(plan_id);
CREATE INDEX work_orders_order ON public.production_work_orders(order_id);
CREATE INDEX work_orders_bom ON public.production_work_orders(bom_id);
CREATE INDEX work_orders_owner ON public.production_work_orders(owner_id,status);
CREATE INDEX work_orders_register ON public.production_work_orders(created_at DESC,work_order_id);
CREATE TABLE public.production_reports (
 report_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),work_order_id UUID NOT NULL REFERENCES public.production_work_orders(work_order_id),
 good_quantity INTEGER NOT NULL DEFAULT 0,scrap_quantity INTEGER NOT NULL DEFAULT 0,minutes INTEGER NOT NULL DEFAULT 0,
 reverses_id UUID UNIQUE REFERENCES public.production_reports(report_id),
 report_type VARCHAR(10) NOT NULL DEFAULT '产出' CHECK(report_type IN ('产出','冲销','更正')),
 issue TEXT NOT NULL DEFAULT '' CHECK(length(issue)<=2000),remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=10000),
 reason TEXT NOT NULL DEFAULT '' CHECK(length(reason)<=2000),
 reported_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',reported_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX production_reports_work_order ON public.production_reports(work_order_id,reported_at DESC,report_id);
CREATE VIEW public.work_order_totals AS SELECT w.work_order_id,COALESCE(sum(r.good_quantity),0)::bigint AS good_quantity,
 COALESCE(sum(r.scrap_quantity),0)::bigint AS scrap_quantity,COALESCE(sum(r.minutes),0)::bigint AS minutes
 FROM public.production_work_orders w LEFT JOIN public.production_reports r USING(work_order_id) GROUP BY w.work_order_id;
CREATE VIEW public.plan_execution AS SELECT p.plan_id,COALESCE(sum(t.good_quantity),0)::bigint AS good_quantity,
 COALESCE(sum(t.scrap_quantity),0)::bigint AS scrap_quantity,COALESCE(sum(t.minutes),0)::bigint AS minutes,
 count(w.work_order_id) AS work_order_count,
 count(w.work_order_id) FILTER(WHERE w.status NOT IN ('已完工','已取消')) AS open_count,
 COALESCE(sum(CASE WHEN w.status IN ('已下达','生产中','已暂停') AND NOT w.correction_only THEN GREATEST(w.quantity-t.good_quantity,0) ELSE 0 END),0)::bigint AS pending_quantity,
 round(100.0*COALESCE(sum(t.good_quantity),0)/p.quantity,2) AS completion_percent,
 CASE WHEN count(w.work_order_id)=0 THEN '未下达'
 WHEN COALESCE(sum(t.good_quantity),0)>=p.quantity AND count(w.work_order_id) FILTER(WHERE w.status NOT IN ('已完工','已取消'))=0 THEN '已完成'
 WHEN count(w.work_order_id) FILTER(WHERE w.status IN ('生产中','已暂停'))>0 THEN '生产中'
 WHEN COALESCE(sum(t.good_quantity),0)>0 THEN '部分完成' ELSE '待开工' END AS execution_status
 FROM public.production_plans p LEFT JOIN public.production_work_orders w USING(plan_id)
 LEFT JOIN public.work_order_totals t USING(work_order_id) GROUP BY p.plan_id;

CREATE FUNCTION public.execution_actor() RETURNS TEXT LANGUAGE sql STABLE AS $$
 SELECT COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库')
$$;
CREATE FUNCTION public.lock_execution_plan(target UUID) RETURNS public.production_plans LANGUAGE plpgsql AS $$
DECLARE p public.production_plans;
BEGIN
 SELECT * INTO p FROM public.production_plans WHERE plan_id=target;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='来源生产计划不存在'; END IF;
 PERFORM order_id FROM public.orders WHERE order_id=p.order_id FOR UPDATE;
 -- Also force stale repeatable-read/serializable snapshots to retry.
 UPDATE public.orders SET updated_at=clock_timestamp() WHERE order_id=p.order_id;
 SELECT * INTO p FROM public.production_plans WHERE plan_id=target FOR UPDATE;
 RETURN p;
END $$;

CREATE FUNCTION public.enforce_work_order() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE p production_plans; t work_order_totals; used BIGINT; pending BIGINT; owner_label TEXT; actor TEXT=execution_actor();
BEGIN
 IF TG_OP='DELETE' THEN
   IF OLD.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='只可删除工单草稿，已下达工单请取消并保留历史'; END IF;
   PERFORM lock_execution_plan(OLD.plan_id); RETURN OLD;
 END IF;
 p=lock_execution_plan(NEW.plan_id);
 IF p.status<>'已确认' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='工单操作需要已确认计划；已关闭计划请先有原因地重新打开'; END IF;
 IF TG_OP='INSERT' THEN
   IF NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新增工单必须从草稿开始'; END IF;
   NEW.correction_only=false;NEW.started_at=NULL;NEW.finished_at=NULL;NEW.created_by=actor;NEW.created_at=clock_timestamp();NEW.history='[]';
 ELSE
   IF (NEW.work_order_id,NEW.work_order_number,NEW.plan_id,NEW.order_id,NEW.bom_id,NEW.created_by,NEW.created_at) IS DISTINCT FROM
      (OLD.work_order_id,OLD.work_order_number,OLD.plan_id,OLD.order_id,OLD.bom_id,OLD.created_by,OLD.created_at) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='工单编号、来源计划/订单/BOM和创建信息不可更换'; END IF;
   IF OLD.status<>'草稿' AND (NEW.quantity,NEW.owner_id,NEW.start_date,NEW.finish_date,NEW.remark) IS DISTINCT FROM
      (OLD.quantity,OLD.owner_id,OLD.start_date,OLD.finish_date,OLD.remark) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='下达后的工单资料冻结，请取消未完成部分后重新安排'; END IF;
   IF OLD.status IN ('已完工','已取消') AND NOT (NEW.status='已暂停' AND EXISTS(SELECT 1 FROM production_reports WHERE work_order_id=OLD.work_order_id)) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='终态工单仅允许带原因重开更正已有报工'; END IF;
   IF NEW.status<>OLD.status AND NOT (
     (OLD.status='草稿' AND NEW.status IN ('已下达','已取消')) OR
     (OLD.status='已下达' AND NEW.status IN ('生产中','已取消')) OR
     (OLD.status='生产中' AND NEW.status IN ('已暂停','已完工','已取消')) OR
     (OLD.status='已暂停' AND NEW.status IN ('生产中','已完工','已取消')) OR
     (OLD.status IN ('已完工','已取消') AND NEW.status='已暂停')) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不支持此工单状态流转'; END IF;
   IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status IN ('已暂停','已取消') AND btrim(NEW.reason)='' THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='暂停、取消或重开更正须填写原因'; END IF;
   NEW.started_at=OLD.started_at;NEW.finished_at=OLD.finished_at;NEW.correction_only=OLD.correction_only;NEW.history=OLD.history;
   IF OLD.status IN ('已完工','已取消') THEN NEW.correction_only=true; END IF;
 END IF;
 NEW.order_id=p.order_id;NEW.bom_id=p.bom_id;NEW.product=p.product;NEW.product_model=p.product_model;NEW.unit=p.unit;
 IF TG_OP='INSERT' OR OLD.status='草稿' THEN
   IF (SELECT status FROM orders WHERE order_id=p.order_id) IN ('已取消','已交付') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已取消或已交付订单不可新增或下达工单'; END IF;
   SELECT username INTO owner_label FROM auth.users WHERE user_id=NEW.owner_id AND is_active FOR SHARE;
   IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的工单负责账号'; END IF;
   NEW.owner_name=owner_label;
 ELSE NEW.owner_name=OLD.owner_name; END IF;
 IF NEW.status='生产中' AND NEW.status IS DISTINCT FROM OLD.status THEN
   IF NEW.correction_only THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='重开更正仅允许纠错报工后结案，不可恢复生产；新增产出任务请另建工单'; END IF;
   IF (SELECT status FROM orders WHERE order_id=p.order_id) IN ('已取消','已交付') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已取消或已交付，不可开工或恢复生产'; END IF;
   NEW.started_at=COALESCE(NEW.started_at,clock_timestamp());
 END IF;
 SELECT * INTO t FROM work_order_totals WHERE work_order_id=NEW.work_order_id;
 IF NEW.status='已完工' AND NEW.status IS DISTINCT FROM OLD.status THEN
   IF NOT NEW.correction_only AND COALESCE(t.good_quantity,0)+COALESCE(t.scrap_quantity,0)<>NEW.quantity THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='完工前合格与报废数量之和须等于本工单数量；部分完成可说明原因取消剩余任务'; END IF;
   NEW.finished_at=clock_timestamp();
 END IF;
 SELECT COALESCE(sum(x.good_quantity+CASE WHEN w.status IN ('已下达','生产中','已暂停') AND NOT w.correction_only THEN GREATEST(w.quantity-x.good_quantity,0) ELSE 0 END),0)
 INTO used FROM production_work_orders w JOIN work_order_totals x USING(work_order_id) WHERE w.plan_id=p.plan_id AND w.work_order_id<>NEW.work_order_id;
 pending=CASE WHEN NEW.status IN ('已下达','生产中','已暂停') AND NOT NEW.correction_only THEN GREATEST(NEW.quantity-COALESCE(t.good_quantity,0),0) ELSE 0 END;
 IF used+COALESCE(t.good_quantity,0)+pending>p.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=format('该计划剩余可下达合格产出目标为 %s %s',GREATEST(p.quantity-used-COALESCE(t.good_quantity,0),0),p.unit); END IF;
 NEW.updated_by=actor;NEW.updated_at=clock_timestamp();
 NEW.history=NEW.history||jsonb_build_array(jsonb_build_object('at',NEW.updated_at,'by',actor,'reason',NEW.reason,
 'before',CASE WHEN TG_OP='INSERT' THEN NULL ELSE to_jsonb(OLD)-'history' END,'after',to_jsonb(NEW)-'history'));
 RETURN NEW;
END $$;
CREATE TRIGGER work_order_rules BEFORE INSERT OR UPDATE OR DELETE ON public.production_work_orders FOR EACH ROW EXECUTE FUNCTION public.enforce_work_order();

CREATE FUNCTION public.enforce_production_report() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE w production_work_orders;p production_plans;t work_order_totals;original production_reports;g BIGINT;s BIGINT;m BIGINT;reserved BIGINT;
BEGIN
 IF TG_OP<>'INSERT' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='报工记录不可覆盖或删除，请追加有原因的冲销和更正记录'; END IF;
 SELECT * INTO w FROM production_work_orders WHERE work_order_id=NEW.work_order_id;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='生产工单不存在'; END IF;
 p=lock_execution_plan(w.plan_id);
 SELECT * INTO w FROM production_work_orders WHERE work_order_id=NEW.work_order_id FOR UPDATE;
 IF p.status<>'已确认' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='计划已关闭或取消，请先重新打开计划再更正'; END IF;
 IF NEW.reverses_id IS NOT NULL THEN
   IF w.status NOT IN ('生产中','已暂停') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='冲销需在生产中或暂停状态；终态工单请先重开更正'; END IF;
   SELECT * INTO original FROM production_reports WHERE report_id=NEW.reverses_id;
   IF NOT FOUND OR original.work_order_id<>w.work_order_id OR original.reverses_id IS NOT NULL OR btrim(NEW.reason)='' THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择本工单未冲销的正向记录，并填写冲销原因'; END IF;
   IF EXISTS(SELECT 1 FROM production_reports WHERE reverses_id=NEW.reverses_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='该记录已冲销，不可重复冲销'; END IF;
   NEW.good_quantity=-original.good_quantity;NEW.scrap_quantity=-original.scrap_quantity;NEW.minutes=-original.minutes;NEW.report_type='冲销';NEW.issue='';
 ELSE
   IF w.status<>'生产中' AND NOT (w.status='已暂停' AND w.correction_only) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先开工；普通暂停状态不可新增产出报工'; END IF;
   IF NEW.good_quantity<0 OR NEW.scrap_quantity<0 OR NEW.minutes<0 OR NEW.minutes>144000 OR NEW.good_quantity::bigint+NEW.scrap_quantity<=0 THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='合格/报废数量须非负且合计大于0，人工工时须为0至144000分钟'; END IF;
   IF w.correction_only AND btrim(NEW.reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='重开后的更正报工须说明原因'; END IF;
   NEW.report_type=CASE WHEN w.correction_only THEN '更正' ELSE '产出' END;
 END IF;
 SELECT * INTO t FROM work_order_totals WHERE work_order_id=w.work_order_id;
 g=t.good_quantity+NEW.good_quantity;s=t.scrap_quantity+NEW.scrap_quantity;m=t.minutes+NEW.minutes;
 IF g<0 OR s<0 OR m<0 OR g+s>w.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='累计有效合格及报废数量不得超过工单数量，也不得冲销为负数'; END IF;
 SELECT good_quantity+pending_quantity INTO reserved FROM plan_execution WHERE plan_id=p.plan_id;
 reserved=reserved-t.good_quantity-CASE WHEN w.status IN ('已下达','生产中','已暂停') AND NOT w.correction_only THEN GREATEST(w.quantity-t.good_quantity,0) ELSE 0 END
   +g+CASE WHEN w.status IN ('已下达','生产中','已暂停') AND NOT w.correction_only THEN GREATEST(w.quantity-g,0) ELSE 0 END;
 IF reserved>p.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='更正后的合格产出与其他有效工单目标超过计划数量，请先调整其他工单'; END IF;
 NEW.reported_by=execution_actor();NEW.reported_at=clock_timestamp();
 RETURN NEW;
END $$;
CREATE TRIGGER production_report_rules BEFORE INSERT OR UPDATE OR DELETE ON public.production_reports FOR EACH ROW EXECUTE FUNCTION public.enforce_production_report();

CREATE FUNCTION public.guard_plan_execution() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE active_exists BOOLEAN;reports_exist BOOLEAN;
BEGIN
 SELECT EXISTS(SELECT 1 FROM production_work_orders WHERE plan_id=OLD.plan_id AND status<>'已取消') INTO active_exists;
 SELECT EXISTS(SELECT 1 FROM production_reports r JOIN production_work_orders w USING(work_order_id) WHERE w.plan_id=OLD.plan_id) INTO reports_exist;
 IF TG_OP='DELETE' AND (active_exists OR reports_exist) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='计划已有工单或报工，不可删除'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 IF (active_exists OR reports_exist) AND (NEW.status IN ('草稿','已取消') OR
   (NEW.quantity,NEW.bom_id,NEW.owner_id,NEW.start_date,NEW.finish_date,NEW.priority,NEW.remark,NEW.delay_reason) IS DISTINCT FROM
   (OLD.quantity,OLD.bom_id,OLD.owner_id,OLD.start_date,OLD.finish_date,OLD.priority,OLD.remark,OLD.delay_reason)) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='计划已有有效工单或报工，不可直接撤销、取消或改量；请先处理执行记录'; END IF;
 IF NEW.status='已关闭' AND EXISTS(SELECT 1 FROM production_work_orders WHERE plan_id=OLD.plan_id AND status NOT IN ('已完工','已取消')) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='存在未结工单，请先完工或取消剩余任务再关闭计划'; END IF;
 IF OLD.status='已关闭' AND NEW.status='已确认' THEN
   IF btrim(NEW.change_reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='重新打开计划须填写原因，原数量占用保持不变'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER a_plan_execution_guard BEFORE UPDATE OR DELETE ON public.production_plans FOR EACH ROW EXECUTE FUNCTION public.guard_plan_execution();

-- Extend only the explicit in-platform notification destinations.
DO $$ DECLARE c RECORD; BEGIN
 FOR c IN SELECT conname FROM pg_constraint WHERE conrelid='auth.notifications'::regclass AND contype='c' AND pg_get_constraintdef(oid) LIKE '%page_name%' LOOP
   EXECUTE format('ALTER TABLE auth.notifications DROP CONSTRAINT %I',c.conname);
 END LOOP;
END $$;
ALTER TABLE auth.notifications ADD CONSTRAINT notifications_target_valid CHECK(
 (page_name IS NULL AND record_id IS NULL) OR (page_name IS NOT NULL AND record_id IS NOT NULL AND page_name IN ('sales.orders','sales.quotes','events.feed','process.bom','planning.plans','planning.work-orders')));

CREATE FUNCTION public.record_execution_event() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE w production_work_orders;event_key TEXT;label TEXT;actor TEXT=execution_actor();recipient UUID;
BEGIN
 IF TG_TABLE_NAME='production_reports' THEN
   SELECT * INTO w FROM production_work_orders WHERE work_order_id=NEW.work_order_id;
   event_key=NEW.report_id::text;label=CASE WHEN NEW.reverses_id IS NOT NULL THEN '报工冲销' ELSE '生产报工' END;
 ELSE
   w=NEW;event_key=w.work_order_id::text||':'||jsonb_array_length(w.history)::text;label=CASE WHEN TG_OP='INSERT' THEN '创建工单' ELSE '工单'||w.status END;
 END IF;
 INSERT INTO production_events(event_type,source,source_id,source_event_id,order_id,work_order_id,operator_id,payload,remark,occurred_at)
 VALUES('PRODUCTION_EXECUTION','production-execution','work-order',event_key,w.order_id,w.work_order_id::text,actor,
   jsonb_build_object('title',w.work_order_number||' · '||label,'plan_id',w.plan_id,'work_order_id',w.work_order_id,'record',to_jsonb(NEW)-'history'),label,clock_timestamp());
 IF TG_TABLE_NAME='production_work_orders' THEN
 IF NEW.status IN ('已下达','已暂停') AND (TG_OP='INSERT' OR OLD.status IS DISTINCT FROM NEW.status) THEN
   INSERT INTO auth.notifications(notice_key,category,title,body,recipient_id,page_name,record_id)
   VALUES('execution:'||event_key,'business',left(w.work_order_number||' · '||label,120),'产品：'||w.product||E'\n数量：'||w.quantity||' '||w.unit||E'\n说明：'||w.reason,w.owner_id,'planning.work-orders',w.work_order_id::text);
 END IF;
 END IF;
 IF TG_TABLE_NAME='production_reports' THEN
   IF btrim(NEW.issue)<>'' OR NEW.reverses_id IS NOT NULL THEN
     FOR recipient IN SELECT DISTINCT id FROM (SELECT w.owner_id id UNION ALL SELECT owner_id FROM production_plans WHERE plan_id=w.plan_id) x LOOP
       INSERT INTO auth.notifications(notice_key,category,title,body,recipient_id,page_name,record_id)
       VALUES('report:'||event_key||':'||recipient,'business',left(w.work_order_number||' · '||CASE WHEN NEW.reverses_id IS NOT NULL THEN '报工已冲销' ELSE '生产异常' END,120),
         CASE WHEN NEW.reverses_id IS NOT NULL THEN NEW.reason ELSE NEW.issue END,recipient,'planning.work-orders',w.work_order_id::text);
     END LOOP;
   END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER work_order_events AFTER INSERT OR UPDATE ON public.production_work_orders FOR EACH ROW EXECUTE FUNCTION public.record_execution_event();
CREATE TRIGGER production_report_events AFTER INSERT ON public.production_reports FOR EACH ROW EXECUTE FUNCTION public.record_execution_event();
GRANT SELECT ON public.production_work_orders,public.production_reports,public.work_order_totals,public.plan_execution TO dsh_operator;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.production_work_orders,public.production_reports TO mcp_writer;
GRANT SELECT ON public.work_order_totals,public.plan_execution TO mcp_writer;
GRANT USAGE ON SEQUENCE public.production_work_order_number_seq TO mcp_writer;

CREATE OR REPLACE FUNCTION public.enforce_production_plan() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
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
   IF OLD.status='已取消' OR (OLD.status='已关闭' AND NEW.status<>'已确认') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已取消计划不可修改；已关闭计划仅可有原因地重新打开'; END IF;
   IF NEW.status<>OLD.status AND NOT ((OLD.status='草稿' AND NEW.status IN ('已确认','已取消')) OR
      (OLD.status='已确认' AND NEW.status IN ('草稿','已取消','已关闭')) OR (OLD.status='已关闭' AND NEW.status='已确认')) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不支持该计划状态流转';
   END IF;
   IF OLD.status IN ('已确认','已关闭') AND (NEW.quantity,NEW.bom_id,NEW.owner_id,NEW.start_date,NEW.finish_date,NEW.priority,NEW.delay_reason,NEW.remark) IS DISTINCT FROM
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

CREATE OR REPLACE FUNCTION public.protect_planned_order() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE reserved BIGINT;
BEGIN
 SELECT COALESCE(sum(quantity),0) INTO reserved FROM production_plans WHERE order_id=OLD.order_id AND status IN ('已确认','已关闭');
 IF reserved>0 THEN
   IF NEW.quantity<reserved THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单数量不能小于已确认和已关闭计划累计数量，请先调整计划'; END IF;
   IF (NEW.product,NEW.product_model,NEW.unit,NEW.customer_id,NEW.bom_id) IS DISTINCT FROM (OLD.product,OLD.product_model,OLD.unit,OLD.customer_id,OLD.bom_id) THEN
     RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已有有效生产计划，不能更换产品、规格、单位、客户或BOM';
   END IF;
 END IF;
 IF NEW.status='已取消' AND NEW.status IS DISTINCT FROM OLD.status AND EXISTS(SELECT 1 FROM production_plans WHERE order_id=OLD.order_id AND status='已确认') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请先取消该订单尚未关闭的已确认生产计划';
 END IF;
 RETURN NEW;
END $$;

COMMIT;
