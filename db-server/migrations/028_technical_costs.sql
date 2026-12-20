BEGIN;
CREATE TABLE public.technical_documents (
 document_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),product_id uuid NOT NULL REFERENCES products(product_id),
 kind text NOT NULL CHECK(kind IN ('图纸','工艺路线','作业指导书')),code text NOT NULL CHECK(length(trim(code)) BETWEEN 1 AND 100),
 revision text NOT NULL CHECK(length(trim(revision)) BETWEEN 1 AND 40),title text NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 200),
 effective_from date NOT NULL,effective_to date CHECK(effective_to>=effective_from),
 content text NOT NULL DEFAULT '' CHECK(length(content)<=20000),
 file_name text NOT NULL DEFAULT '',file_type text NOT NULL DEFAULT '',file_data bytea CHECK(octet_length(file_data)<=5242880),
 status text NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已发布','已停用')),reason text NOT NULL DEFAULT '',
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT '',
 UNIQUE(product_id,kind,code,revision)
);
CREATE TABLE public.work_order_documents (
 work_order_id uuid NOT NULL REFERENCES production_work_orders(work_order_id),document_id uuid NOT NULL REFERENCES technical_documents(document_id),
 bound_at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(work_order_id,document_id)
);
CREATE TABLE public.work_order_costs (
 cost_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),work_order_id uuid NOT NULL REFERENCES production_work_orders(work_order_id),
 rates jsonb NOT NULL CHECK(jsonb_typeof(rates)='array' AND jsonb_array_length(rates)<=100),
 hourly_rate numeric(16,4) NOT NULL CHECK(hourly_rate>=0),outsourcing numeric(18,4) NOT NULL CHECK(outsourcing>=0),
 overhead numeric(18,4) NOT NULL CHECK(overhead>=0),basis text NOT NULL CHECK(length(trim(basis)) BETWEEN 1 AND 2000),
 snapshot jsonb NOT NULL DEFAULT '{}',status text NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已确认','已作废')),reason text NOT NULL DEFAULT '',
 version bigint NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),created_by text NOT NULL DEFAULT '',updated_by text NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX ON work_order_costs(work_order_id) WHERE status='已确认';
CREATE FUNCTION public.technical_cost_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE w record; r record; x jsonb; amount numeric=0; minutes numeric; good numeric; material jsonb='[]';
BEGIN
 PERFORM inventory_lock_for_write();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请保留业务记录，通过停用或作废更正'; END IF;
 IF TG_OP='UPDATE' THEN
  IF TG_TABLE_NAME='technical_documents' THEN
   IF OLD.status='已停用' OR NEW.document_id<>OLD.document_id OR OLD.status='已发布' AND (NEW.status<>'已停用' OR to_jsonb(NEW)-ARRAY['status','reason','version','updated_at','updated_by']<>to_jsonb(OLD)-ARRAY['status','reason','version','updated_at','updated_by']) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已发布技术资料不可改写，请新增版本'; END IF;
  ELSE
   IF OLD.status='已作废' OR NEW.cost_id<>OLD.cost_id OR OLD.status='已确认' AND (NEW.status<>'已作废' OR to_jsonb(NEW)-ARRAY['status','reason','version','updated_at','updated_by']<>to_jsonb(OLD)-ARRAY['status','reason','version','updated_at','updated_by']) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已确认成本快照不可改写，请作废重算'; END IF;
  END IF;
  NEW.version=OLD.version+1;NEW.created_at=OLD.created_at;NEW.created_by=OLD.created_by;
 ELSE
  IF NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='先保存草稿再确认'; END IF;
  NEW.version=1;NEW.created_at=now();NEW.created_by=COALESCE(current_setting('app.actor',true),current_user);
 END IF;
 NEW.updated_at=now();NEW.updated_by=COALESCE(current_setting('app.actor',true),current_user);
 IF NEW.status IN ('已作废','已停用') AND trim(NEW.reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请填写原因'; END IF;
 IF TG_TABLE_NAME='technical_documents' THEN
  IF NEW.status='已发布' THEN
   IF trim(NEW.content)='' AND NEW.file_data IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请提供技术内容或技术文件'; END IF;
   IF EXISTS(SELECT 1 FROM technical_documents d WHERE d.product_id=NEW.product_id AND d.kind=NEW.kind AND d.code=NEW.code AND d.document_id<>NEW.document_id AND d.status='已发布' AND daterange(d.effective_from,d.effective_to,'[]') && daterange(NEW.effective_from,NEW.effective_to,'[]')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同编号技术资料有效期重叠，请先停用旧版本'; END IF;
  END IF;
 ELSE
  SELECT * INTO w FROM production_work_orders WHERE work_order_id=NEW.work_order_id;
  IF NEW.status='已确认' THEN
   IF w.status<>'已完工' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请在工单完工后确认实际成本'; END IF;
   SELECT t.minutes,t.good_quantity INTO minutes,good FROM work_order_totals t WHERE t.work_order_id=NEW.work_order_id;
   IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.rates) a GROUP BY a->>'item_id' HAVING count(*)>1) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料单价不可重复'; END IF;
   FOR r IN SELECT g.item_id,i.item_name,i.unit,-sum(g.quantity) AS quantity FROM inventory_ledger g JOIN inventory_documents d USING(document_id) JOIN inventory_items i USING(item_id) WHERE d.work_order_id=NEW.work_order_id AND d.kind IN ('生产领料','生产退料') AND d.status='已过账' AND g.reverses_id IS NULL GROUP BY g.item_id,i.item_name,i.unit LOOP
    SELECT value INTO x FROM jsonb_array_elements(NEW.rates) WHERE (value->>'item_id')::uuid=r.item_id;
    IF x IS NULL OR COALESCE((x->>'price')::numeric,-1)<0 OR (x->>'price')::numeric>999999999 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请补齐全部实际领用物料的核算单价'; END IF;
    amount=amount+r.quantity*(x->>'price')::numeric;
    material=material||jsonb_build_array(jsonb_build_object('item_id',r.item_id,'name',r.item_name,'quantity',r.quantity,'unit',r.unit,'price',x->>'price','amount',r.quantity*(x->>'price')::numeric));
   END LOOP;
   NEW.snapshot=jsonb_build_object('currency','CNY','materials',material,'material_amount',round(amount,4),'minutes',minutes,'good_quantity',good,'scrap_quantity',(SELECT scrap_quantity FROM work_order_totals WHERE work_order_id=NEW.work_order_id),'labor_amount',round(minutes/60*NEW.hourly_rate,4),'outsourcing',NEW.outsourcing,'overhead',NEW.overhead,'total',round(amount+minutes/60*NEW.hourly_rate+NEW.outsourcing+NEW.overhead,4),'calculated_at',now());
  ELSIF NEW.status='草稿' THEN NEW.snapshot='{}'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER technical_guard BEFORE INSERT OR UPDATE OR DELETE ON technical_documents FOR EACH ROW EXECUTE FUNCTION technical_cost_guard();
CREATE TRIGGER cost_guard BEFORE INSERT OR UPDATE OR DELETE ON work_order_costs FOR EACH ROW EXECUTE FUNCTION technical_cost_guard();
CREATE TRIGGER technical_audit AFTER INSERT OR UPDATE ON technical_documents FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('document_id');
CREATE TRIGGER cost_audit AFTER INSERT OR UPDATE ON work_order_costs FOR EACH ROW EXECUTE FUNCTION fulfillment_audit('cost_id');
CREATE FUNCTION public.bind_work_order_documents() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 IF OLD.status='草稿' AND NEW.status='已下达' THEN
  INSERT INTO work_order_documents(work_order_id,document_id)
  SELECT NEW.work_order_id,d.document_id FROM technical_documents d JOIN orders o ON o.product_id=d.product_id
  WHERE o.order_id=NEW.order_id AND d.status='已发布' AND d.effective_from<=(now() AT TIME ZONE 'Asia/Shanghai')::date AND (d.effective_to IS NULL OR d.effective_to>=(now() AT TIME ZONE 'Asia/Shanghai')::date);
 END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER bind_technical AFTER UPDATE ON production_work_orders FOR EACH ROW EXECUTE FUNCTION bind_work_order_documents();
CREATE TRIGGER bound_docs_immutable BEFORE UPDATE OR DELETE ON work_order_documents FOR EACH ROW EXECUTE FUNCTION inventory_immutable();
GRANT SELECT ON technical_documents,work_order_documents,work_order_costs TO dsh_operator;
GRANT SELECT,INSERT,UPDATE ON technical_documents,work_order_costs TO mcp_writer;
GRANT SELECT ON work_order_documents TO mcp_writer;
COMMIT;
