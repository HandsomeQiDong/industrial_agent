BEGIN;
-- One physical warehouse. This row serializes stock postings even at REPEATABLE READ.
CREATE TABLE public.inventory_control(id SMALLINT PRIMARY KEY CHECK(id=1), warehouse_name VARCHAR(100) NOT NULL, revision BIGINT NOT NULL DEFAULT 1);
INSERT INTO public.inventory_control(id,warehouse_name) VALUES(1,'主仓库');
CREATE SEQUENCE public.inventory_number_seq AS BIGINT;
CREATE FUNCTION public.inventory_number() RETURNS TEXT LANGUAGE sql VOLATILE AS $$
 SELECT to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,GREATEST(6,length(n)),'0') FROM (SELECT nextval('public.inventory_number_seq')::text n) s
$$;
CREATE TABLE public.inventory_racks(
 rack_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), rack_code VARCHAR(50) NOT NULL UNIQUE,
 rack_name VARCHAR(100) NOT NULL CHECK(btrim(rack_name)<>''), is_active BOOLEAN NOT NULL DEFAULT TRUE,
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=2000), version BIGINT NOT NULL DEFAULT 1,
 created_by TEXT NOT NULL DEFAULT '',updated_by TEXT NOT NULL DEFAULT '',created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX inventory_rack_names ON public.inventory_racks(lower(rack_name));
CREATE TABLE public.inventory_items(
 item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),item_code VARCHAR(50) NOT NULL UNIQUE,
 product_id UUID UNIQUE REFERENCES public.products(product_id),item_name VARCHAR(100) NOT NULL CHECK(btrim(item_name)<>''),model VARCHAR(100) NOT NULL DEFAULT '',
 category VARCHAR(10) NOT NULL CHECK(category IN ('原材料','半成品','成品')),
 sourcing VARCHAR(10) NOT NULL DEFAULT '外购' CHECK(sourcing IN ('外购','自制','外购/自制')),
 unit VARCHAR(20) NOT NULL CHECK(btrim(unit)<>''),quantity_precision SMALLINT NOT NULL DEFAULT 0 CHECK(quantity_precision BETWEEN 0 AND 6),
 batch_tracked BOOLEAN NOT NULL DEFAULT TRUE,default_rack_id UUID REFERENCES public.inventory_racks(rack_id),is_active BOOLEAN NOT NULL DEFAULT TRUE,
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=2000),version BIGINT NOT NULL DEFAULT 1,
 created_by TEXT NOT NULL DEFAULT '',updated_by TEXT NOT NULL DEFAULT '',created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK(category<>'成品' OR product_id IS NOT NULL),CHECK(product_id IS NULL OR category='成品')
);
CREATE INDEX inventory_items_list ON public.inventory_items(category,updated_at DESC);
CREATE INDEX inventory_items_rack ON public.inventory_items(default_rack_id);
CREATE TABLE public.inventory_batches(
 batch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),batch_code VARCHAR(50) NOT NULL UNIQUE,item_id UUID NOT NULL REFERENCES public.inventory_items(item_id),
 supplier_name VARCHAR(100) NOT NULL DEFAULT '',supplier_batch VARCHAR(100) NOT NULL DEFAULT '',furnace_number VARCHAR(100) NOT NULL DEFAULT '',
 received_date DATE NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date,
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=2000),version BIGINT NOT NULL DEFAULT 1,
 created_by TEXT NOT NULL DEFAULT '',updated_by TEXT NOT NULL DEFAULT '',created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX inventory_batches_item ON public.inventory_batches(item_id,created_at DESC);
CREATE TABLE public.inventory_documents(
 document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),document_number VARCHAR(50) NOT NULL UNIQUE,
 kind VARCHAR(20) NOT NULL CHECK(kind IN ('期初入库','采购入库','生产入库','其他入库','生产领料','生产退料','销售出库','其他出库','货架移位','盘点调整')),
 business_date DATE NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date,
 order_id VARCHAR(50) REFERENCES public.orders(order_id),work_order_id UUID REFERENCES public.production_work_orders(work_order_id),
 lines JSONB NOT NULL CHECK(jsonb_typeof(lines)='array' AND jsonb_array_length(lines) BETWEEN 1 AND 100),
 status VARCHAR(10) NOT NULL DEFAULT '草稿' CHECK(status IN ('草稿','已过账','已冲销')),
 remark TEXT NOT NULL DEFAULT '' CHECK(length(remark)<=2000),reason TEXT NOT NULL DEFAULT '' CHECK(length(reason)<=2000),
 version BIGINT NOT NULL DEFAULT 1,created_by TEXT NOT NULL DEFAULT '',updated_by TEXT NOT NULL DEFAULT '',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),posted_at TIMESTAMPTZ,reversed_at TIMESTAMPTZ
);
CREATE INDEX inventory_documents_list ON public.inventory_documents(business_date DESC,created_at DESC);
CREATE INDEX inventory_documents_order ON public.inventory_documents(order_id);
CREATE INDEX inventory_documents_work_order ON public.inventory_documents(work_order_id);
CREATE TABLE public.inventory_balances(
 balance_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),item_id UUID NOT NULL REFERENCES public.inventory_items(item_id),rack_id UUID NOT NULL REFERENCES public.inventory_racks(rack_id),batch_id UUID REFERENCES public.inventory_batches(batch_id),
 lot_key UUID GENERATED ALWAYS AS (COALESCE(batch_id,'00000000-0000-0000-0000-000000000000'::uuid)) STORED,
 quantity NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK(quantity>=0),version BIGINT NOT NULL DEFAULT 1,
 UNIQUE(item_id,rack_id,lot_key)
);
CREATE INDEX inventory_balances_rack ON public.inventory_balances(rack_id);
CREATE INDEX inventory_balances_batch ON public.inventory_balances(batch_id);
CREATE TABLE public.inventory_ledger(
 ledger_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),document_id UUID NOT NULL REFERENCES public.inventory_documents(document_id),line_id UUID NOT NULL,
 item_id UUID NOT NULL REFERENCES public.inventory_items(item_id),rack_id UUID NOT NULL REFERENCES public.inventory_racks(rack_id),batch_id UUID REFERENCES public.inventory_batches(batch_id),
 quantity NUMERIC(18,6) NOT NULL CHECK(quantity<>0),balance_after NUMERIC(18,6) NOT NULL CHECK(balance_after>=0),
 item_snapshot JSONB NOT NULL,source_ledger_id UUID REFERENCES public.inventory_ledger(ledger_id),reverses_id UUID UNIQUE REFERENCES public.inventory_ledger(ledger_id),
 created_by TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX inventory_ledger_document ON public.inventory_ledger(document_id);
CREATE INDEX inventory_ledger_item ON public.inventory_ledger(item_id,created_at DESC);
CREATE INDEX inventory_ledger_batch ON public.inventory_ledger(batch_id,created_at);
CREATE INDEX inventory_ledger_source ON public.inventory_ledger(source_ledger_id);
CREATE TABLE public.inventory_trace_links(
 output_ledger_id UUID NOT NULL REFERENCES public.inventory_ledger(ledger_id),input_ledger_id UUID NOT NULL REFERENCES public.inventory_ledger(ledger_id),
 quantity NUMERIC(18,6) NOT NULL CHECK(quantity>0),PRIMARY KEY(output_ledger_id,input_ledger_id)
);
CREATE INDEX inventory_trace_input ON public.inventory_trace_links(input_ledger_id);
CREATE TABLE public.inventory_attachments(
 attachment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),batch_id UUID NOT NULL REFERENCES public.inventory_batches(batch_id),
 file_name VARCHAR(200) NOT NULL,file_type VARCHAR(50) NOT NULL CHECK(file_type IN ('application/pdf','image/png','image/jpeg')),
 content BYTEA NOT NULL CHECK(octet_length(content) BETWEEN 1 AND 5242880),created_by TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX inventory_attachments_batch ON public.inventory_attachments(batch_id);
CREATE TABLE public.inventory_changes(change_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,entity TEXT NOT NULL,record_id UUID NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,before_data JSONB,after_data JSONB,created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp());
CREATE INDEX inventory_changes_record ON public.inventory_changes(entity,record_id,created_at DESC);

CREATE FUNCTION public.inventory_lock() RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
BEGIN
 PERFORM pg_advisory_xact_lock(724021001);
 UPDATE inventory_control SET revision=revision+1 WHERE id=1;
END $$;
CREATE FUNCTION public.inventory_master_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE key_name TEXT=TG_ARGV[0]; code_name TEXT=TG_ARGV[1]; v JSONB=to_jsonb(NEW); oldv JSONB; p products; i inventory_items; actor TEXT=COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库');
BEGIN
 PERFORM inventory_lock();
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='库存档案保留追溯，请使用停用，不可删除'; END IF;
 IF TG_OP='INSERT' THEN
  IF v->>code_name IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='编号由系统自动生成，请勿填写'; END IF;
  v=v||jsonb_build_object(code_name,inventory_number(),'version',1,'created_by',actor,'created_at',clock_timestamp());
 ELSE
  oldv=to_jsonb(OLD);
  IF v->key_name IS DISTINCT FROM oldv->key_name OR v->code_name IS DISTINCT FROM oldv->code_name THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='系统编号和标识不可修改'; END IF;
  v=v||jsonb_build_object('version',OLD.version+1,'created_by',OLD.created_by,'created_at',OLD.created_at);
 END IF;
 IF TG_TABLE_NAME='inventory_items' THEN
  IF TG_OP='UPDATE' AND EXISTS(SELECT 1 FROM inventory_documents d CROSS JOIN LATERAL jsonb_array_elements(d.lines) l WHERE (l->>'item_id')::uuid=OLD.item_id) AND
    (v-'item_name'-'remark'-'is_active'-'default_rack_id'-'version'-'created_by'-'updated_by'-'created_at'-'updated_at') IS DISTINCT FROM (oldv-'item_name'-'remark'-'is_active'-'default_rack_id'-'version'-'created_by'-'updated_by'-'created_at'-'updated_at') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料已有库存单据，类别、规格、单位、精度和批次规则不可修改';
  END IF;
  IF TG_OP='UPDATE' AND EXISTS(SELECT 1 FROM product_boms b CROSS JOIN LATERAL jsonb_array_elements(b.components) l WHERE l->>'item_id'=OLD.item_id::text) AND (NEW.item_name,NEW.model,NEW.unit,NEW.product_id,NEW.category,NEW.quantity_precision,NEW.batch_tracked) IS DISTINCT FROM (OLD.item_name,OLD.model,OLD.unit,OLD.product_id,OLD.category,OLD.quantity_precision,OLD.batch_tracked) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料已被BOM引用，名称及关键规格不可改写'; END IF;
  IF NEW.product_id IS NOT NULL THEN
   SELECT * INTO p FROM products WHERE product_id=NEW.product_id FOR UPDATE;
   IF NOT FOUND OR (TG_OP='INSERT' AND NOT p.is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的产品档案'; END IF;
   IF TG_OP='INSERT' OR NEW.product_id IS DISTINCT FROM OLD.product_id THEN
    v=v||jsonb_build_object('item_name',p.product_name,'model',p.product_model,'unit',p.unit);
    UPDATE products SET reference_epoch=reference_epoch+1 WHERE product_id=p.product_id;
   ELSIF (NEW.model,NEW.unit) IS DISTINCT FROM (OLD.model,OLD.unit) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='成品规格和单位来自产品档案';
   END IF;
  END IF;
  IF TG_OP='INSERT' OR NEW.unit IS DISTINCT FROM OLD.unit OR (NEW.is_active AND NOT OLD.is_active) THEN
   IF NOT EXISTS(SELECT 1 FROM auth.base_data WHERE category='unit' AND code=v->>'unit' AND is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用的基本单位'; END IF;
  END IF;
 ELSIF TG_TABLE_NAME='inventory_batches' THEN
  SELECT * INTO i FROM inventory_items WHERE item_id=NEW.item_id FOR UPDATE;
  IF NOT FOUND OR NOT i.batch_tracked OR NOT i.is_active THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择启用批次管理的有效物料'; END IF;
  IF TG_OP='UPDATE' AND EXISTS(SELECT 1 FROM inventory_ledger WHERE batch_id=OLD.batch_id) AND (v-'remark'-'version'-'created_by'-'updated_by'-'created_at'-'updated_at') IS DISTINCT FROM (oldv-'remark'-'version'-'created_by'-'updated_by'-'created_at'-'updated_at') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已使用批次的来源资料不可改写，可补充备注和附件'; END IF;
 END IF;
 v=v||jsonb_build_object('updated_by',actor,'updated_at',clock_timestamp());
 NEW=jsonb_populate_record(NEW,v); RETURN NEW;
END $$;
CREATE TRIGGER inventory_master BEFORE INSERT OR UPDATE OR DELETE ON public.inventory_racks FOR EACH ROW EXECUTE FUNCTION public.inventory_master_guard('rack_id','rack_code');
CREATE TRIGGER inventory_master BEFORE INSERT OR UPDATE OR DELETE ON public.inventory_items FOR EACH ROW EXECUTE FUNCTION public.inventory_master_guard('item_id','item_code');
CREATE TRIGGER inventory_master BEFORE INSERT OR UPDATE OR DELETE ON public.inventory_batches FOR EACH ROW EXECUTE FUNCTION public.inventory_master_guard('batch_id','batch_code');
CREATE OR REPLACE FUNCTION public.product_referenced(identifier UUID) RETURNS BOOLEAN LANGUAGE sql VOLATILE SET search_path=public,pg_temp AS $$
 SELECT EXISTS(SELECT 1 FROM quotation_items WHERE product_id=identifier) OR EXISTS(SELECT 1 FROM orders WHERE product_id=identifier) OR EXISTS(SELECT 1 FROM product_boms WHERE product_id=identifier) OR EXISTS(SELECT 1 FROM inventory_items WHERE product_id=identifier)
$$;

-- Only the guarded document transition may create balance changes and ledger entries.
CREATE FUNCTION public.inventory_move(doc UUID,line UUID,item UUID,rack UUID,batch UUID,amount NUMERIC,source UUID DEFAULT NULL,reversal UUID DEFAULT NULL) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE result UUID; after_qty NUMERIC; actor TEXT=COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库');
BEGIN
 IF amount=0 THEN RETURN NULL; END IF;
 INSERT INTO inventory_balances(item_id,rack_id,batch_id) VALUES(item,rack,batch) ON CONFLICT(item_id,rack_id,lot_key) DO NOTHING;
 UPDATE inventory_balances SET quantity=quantity+amount,version=version+1 WHERE item_id=item AND rack_id=rack AND lot_key=COALESCE(batch,'00000000-0000-0000-0000-000000000000'::uuid) AND quantity+amount>=0 RETURNING quantity INTO after_qty;
 IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='该货架、批次库存不足，请刷新库存或核对领用批次'; END IF;
 INSERT INTO inventory_ledger(document_id,line_id,item_id,rack_id,batch_id,quantity,balance_after,item_snapshot,source_ledger_id,reverses_id,created_by)
  SELECT doc,line,item,rack,batch,amount,after_qty,jsonb_build_object('item_code',i.item_code,'item_name',i.item_name,'model',i.model,'unit',i.unit,'category',i.category),source,reversal,actor FROM inventory_items i WHERE i.item_id=item RETURNING ledger_id INTO result;
 RETURN result;
END $$;
CREATE FUNCTION public.inventory_document_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE l JSONB; x JSONB; i inventory_items; b inventory_batches; balance inventory_balances; source inventory_ledger; wo production_work_orders; ord orders;
 qty NUMERIC; delta NUMERIC; amount NUMERIC; used NUMERIC; new_ledger UUID; lot UUID; rack UUID; dest UUID; line UUID; qversion BIGINT; entry inventory_ledger;
 actor TEXT=COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库');
BEGIN
 PERFORM inventory_lock();
 IF TG_OP='DELETE' THEN
  IF OLD.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已过账单据不可删除，请冲销'; END IF; RETURN OLD;
 END IF;
 IF TG_OP='INSERT' THEN
  IF NEW.document_number IS NOT NULL OR NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新增单据从草稿开始，编号自动生成'; END IF;
  NEW.document_number=inventory_number();NEW.created_by=actor;NEW.created_at=clock_timestamp();NEW.version=1;NEW.posted_at=NULL;NEW.reversed_at=NULL;
 ELSE
  IF (NEW.document_id,NEW.document_number,NEW.created_by,NEW.created_at) IS DISTINCT FROM (OLD.document_id,OLD.document_number,OLD.created_by,OLD.created_at) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='单据编号和创建信息不可修改'; END IF;
  IF OLD.status<>'草稿' AND (to_jsonb(NEW)-'status'-'reason'-'version'-'updated_at'-'updated_by'-'posted_at'-'reversed_at') IS DISTINCT FROM (to_jsonb(OLD)-'status'-'reason'-'version'-'updated_at'-'updated_by'-'posted_at'-'reversed_at') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已过账单据不可改写，请冲销后重新录入'; END IF;
  IF NEW.status<>OLD.status AND NOT ((OLD.status='草稿' AND NEW.status='已过账') OR (OLD.status='已过账' AND NEW.status='已冲销')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='单据状态流转无效'; END IF;
  IF OLD.status='已冲销' OR (OLD.status='已过账' AND NEW.status=OLD.status) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='正式单据不可重复确认或修改'; END IF;
  NEW.version=OLD.version+1;NEW.posted_at=OLD.posted_at;NEW.reversed_at=OLD.reversed_at;
 END IF;
 NEW.updated_by=actor;NEW.updated_at=clock_timestamp();
 IF jsonb_typeof(NEW.lines)<>'array' OR jsonb_array_length(NEW.lines) NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='单据须包含1至100行明细'; END IF;
 IF (SELECT count(DISTINCT (value->>'line_id')::uuid) FROM jsonb_array_elements(NEW.lines))<>jsonb_array_length(NEW.lines) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='明细行标识缺失或重复'; END IF;
 IF NEW.status='已冲销' THEN
  IF btrim(NEW.reason)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='冲销必须填写原因'; END IF;
  IF OLD.kind IN ('期初入库','采购入库','生产入库','其他入库','生产退料') AND EXISTS(
    SELECT 1 FROM inventory_ledger original JOIN inventory_ledger used ON used.item_id=original.item_id AND used.batch_id IS NOT DISTINCT FROM original.batch_id AND used.created_at>original.created_at
    JOIN inventory_documents downstream ON downstream.document_id=used.document_id
    WHERE original.document_id=NEW.document_id AND original.quantity>0 AND used.quantity<0 AND used.reverses_id IS NULL AND downstream.status='已过账' AND downstream.kind<>'货架移位') THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='该入库物料或批次已有后续出库，请先冲销后续单据，保留准确追溯关系';
  END IF;
  IF EXISTS(SELECT 1 FROM inventory_ledger a JOIN inventory_ledger z ON z.source_ledger_id=a.ledger_id JOIN inventory_documents d ON d.document_id=z.document_id WHERE a.document_id=NEW.document_id AND d.status='已过账') OR
     EXISTS(SELECT 1 FROM inventory_trace_links t JOIN inventory_ledger a ON a.ledger_id=t.input_ledger_id JOIN inventory_ledger z ON z.ledger_id=t.output_ledger_id JOIN inventory_documents d ON d.document_id=z.document_id WHERE a.document_id=NEW.document_id AND d.status='已过账') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='单据已被退料或生产入库引用，请先冲销后续单据'; END IF;
  FOR entry IN SELECT * FROM inventory_ledger WHERE document_id=NEW.document_id AND reverses_id IS NULL ORDER BY quantity ASC,ledger_id LOOP
   PERFORM inventory_move(NEW.document_id,entry.line_id,entry.item_id,entry.rack_id,entry.batch_id,-entry.quantity,NULL,entry.ledger_id);
  END LOOP;
  NEW.reversed_at=clock_timestamp();RETURN NEW;
 END IF;
 IF NEW.work_order_id IS NOT NULL THEN SELECT * INTO wo FROM production_work_orders WHERE work_order_id=NEW.work_order_id FOR UPDATE; END IF;
 IF NEW.order_id IS NOT NULL THEN SELECT * INTO ord FROM orders WHERE order_id=NEW.order_id FOR UPDATE; END IF;
 IF NEW.status='已过账' THEN
  IF NEW.business_date>(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不能对未来日期的单据过账'; END IF;
  IF NEW.kind IN ('生产领料','生产退料','生产入库') AND (wo.work_order_id IS NULL OR wo.status='已取消') THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='生产单据须关联未取消的生产工单'; END IF;
  IF NEW.kind='销售出库' AND (ord.order_id IS NULL OR ord.status IN ('已取消','已交付')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='销售出库须关联未完成的销售订单'; END IF;
  IF wo.work_order_id IS NOT NULL AND NEW.order_id IS NOT NULL AND NEW.order_id<>wo.order_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='生产工单与来源订单不一致'; END IF;
 END IF;
 FOR l IN SELECT value FROM jsonb_array_elements(NEW.lines) LOOP
  IF jsonb_typeof(l)<>'object' OR EXISTS(SELECT 1 FROM jsonb_object_keys(l) k WHERE k NOT IN ('line_id','item_id','rack_id','batch_id','to_rack_id','quantity','expected_quantity','expected_version','source_ledger_id','inputs','remark')) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='库存明细字段无效'; END IF;
  line=(l->>'line_id')::uuid;rack=(l->>'rack_id')::uuid;lot=(l->>'batch_id')::uuid;dest=(l->>'to_rack_id')::uuid;qty=(l->>'quantity')::numeric;
  SELECT * INTO i FROM inventory_items WHERE item_id=(l->>'item_id')::uuid FOR UPDATE;
  IF i.item_id IS NULL OR rack IS NULL OR qty IS NULL OR qty<0 OR qty>=1000000000000 OR qty<>round(qty,i.quantity_precision) OR (NEW.kind<>'盘点调整' AND qty=0) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择物料、货架，并按基本单位精度填写有效数量'; END IF;
  IF i.batch_tracked<>(lot IS NOT NULL) OR (lot IS NOT NULL AND NOT EXISTS(SELECT 1 FROM inventory_batches WHERE batch_id=lot AND item_id=i.item_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='批次与物料不匹配，启用批次管理的物料必须指定批次'; END IF;
  IF NOT EXISTS(SELECT 1 FROM inventory_racks WHERE rack_id=rack) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='货架不存在'; END IF;
  IF NEW.status='草稿' THEN CONTINUE; END IF;
  IF NOT i.is_active OR NOT EXISTS(SELECT 1 FROM inventory_racks WHERE rack_id=rack AND is_active) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='物料或货架已停用，请先恢复启用'; END IF;
  IF NEW.kind<>'货架移位' AND dest IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅货架移位可指定目标货架'; END IF;
  IF NEW.kind<>'生产退料' AND l->>'source_ledger_id' IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅生产退料可引用原领料流水'; END IF;
  IF NEW.kind<>'生产入库' AND jsonb_array_length(COALESCE(l->'inputs','[]'))>0 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅生产入库可分配投入批次'; END IF;
  delta=CASE WHEN NEW.kind IN ('生产领料','销售出库','其他出库','货架移位') THEN -qty ELSE qty END;
  IF NEW.kind='货架移位' AND (dest IS NULL OR dest=rack OR NOT EXISTS(SELECT 1 FROM inventory_racks WHERE rack_id=dest AND is_active)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='请选择不同且启用的目标货架'; END IF;
  IF NEW.kind='盘点调整' THEN
   IF (SELECT count(*) FROM jsonb_array_elements(NEW.lines) counted(value) WHERE counted.value->>'item_id'=l->>'item_id' AND counted.value->>'rack_id'=l->>'rack_id' AND counted.value->>'batch_id' IS NOT DISTINCT FROM l->>'batch_id')>1 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同一物料、货架和批次只能填写一行盘点记录'; END IF;
   SELECT * INTO balance FROM inventory_balances WHERE item_id=i.item_id AND rack_id=rack AND lot_key=COALESCE(lot,'00000000-0000-0000-0000-000000000000'::uuid);
   IF l->>'expected_quantity' IS NULL OR l->>'expected_version' IS NULL OR (l->>'expected_quantity')::numeric<>COALESCE(balance.quantity,0) OR (l->>'expected_version')::bigint<>COALESCE(balance.version,0) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='盘点范围发生出入库变化，请重新读取账面数量并复核实盘数'; END IF;
   delta=qty-COALESCE(balance.quantity,0);
  END IF;
  IF NEW.kind='销售出库' THEN
   IF i.product_id IS NULL OR i.product_id IS DISTINCT FROM ord.product_id THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='出库成品须关联订单的同一产品档案'; END IF;
   SELECT COALESCE(-sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.order_id=NEW.order_id AND d.kind='销售出库' AND g.reverses_id IS NULL AND d.status='已过账';
   -- Earlier lines of this posting are included explicitly while this header is still a draft.
   SELECT used+COALESCE(-sum(quantity),0) INTO used FROM inventory_ledger WHERE document_id=NEW.document_id;
   IF used+qty>ord.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='累计销售出库数量不能超过订单数量'; END IF;
  ELSIF NEW.kind='生产入库' AND i.category='成品' THEN
   IF i.product_id IS DISTINCT FROM (SELECT o.product_id FROM orders o WHERE o.order_id=wo.order_id) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='入库成品须关联工单来源订单的产品'; END IF;
   SELECT COALESCE(sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_documents d USING(document_id) JOIN inventory_items m USING(item_id) WHERE d.work_order_id=NEW.work_order_id AND d.kind='生产入库' AND m.category='成品' AND g.reverses_id IS NULL AND d.status='已过账';
   SELECT used+COALESCE(sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_items m USING(item_id) WHERE g.document_id=NEW.document_id AND m.category='成品';
   IF used+qty>COALESCE((SELECT good_quantity FROM work_order_totals WHERE work_order_id=wo.work_order_id),0) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='累计成品入库数量不能超过工单已报工的合格数量'; END IF;
  ELSIF NEW.kind='生产退料' THEN
   SELECT g.* INTO source FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE g.ledger_id=(l->>'source_ledger_id')::uuid AND d.kind='生产领料' AND d.status='已过账' AND d.work_order_id=NEW.work_order_id AND g.reverses_id IS NULL;
   IF source.ledger_id IS NULL OR source.item_id<>i.item_id OR source.batch_id IS DISTINCT FROM lot THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='退料须关联同工单、同物料和同批次的有效领料流水'; END IF;
   SELECT COALESCE(sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE g.source_ledger_id=source.ledger_id AND d.status='已过账';
   SELECT used+COALESCE(sum(quantity),0) INTO used FROM inventory_ledger WHERE document_id=NEW.document_id AND source_ledger_id=source.ledger_id;
   SELECT used+COALESCE(sum(t.quantity),0) INTO used FROM inventory_trace_links t JOIN inventory_ledger g ON g.ledger_id=t.output_ledger_id JOIN inventory_documents d USING(document_id) WHERE t.input_ledger_id=source.ledger_id AND d.status='已过账';
   IF used+qty>-source.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='退料数量超过尚未分配产出的领料数量'; END IF;
  END IF;
  new_ledger=inventory_move(NEW.document_id,line,i.item_id,rack,lot,delta,CASE WHEN NEW.kind='生产退料' THEN source.ledger_id END);
  IF NEW.kind='货架移位' THEN PERFORM inventory_move(NEW.document_id,line,i.item_id,dest,lot,qty); END IF;
  IF NEW.kind='生产入库' THEN
   FOR x IN SELECT value FROM jsonb_array_elements(COALESCE(l->'inputs','[]')) LOOP
    amount=(x->>'quantity')::numeric;
    SELECT g.* INTO source FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE g.ledger_id=(x->>'issue_ledger_id')::uuid AND d.kind='生产领料' AND d.work_order_id=NEW.work_order_id AND d.status='已过账' AND g.reverses_id IS NULL;
    IF source.ledger_id IS NULL OR amount IS NULL OR amount<=0 OR amount<>round(amount,(SELECT quantity_precision FROM inventory_items WHERE item_id=source.item_id)) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='投入批次须来自同一工单的有效领料，分配数量须符合单位精度'; END IF;
    SELECT COALESCE(sum(t.quantity),0) INTO used FROM inventory_trace_links t JOIN inventory_ledger g ON g.ledger_id=t.output_ledger_id JOIN inventory_documents d USING(document_id) WHERE t.input_ledger_id=source.ledger_id AND (d.status='已过账' OR d.document_id=NEW.document_id);
    SELECT used+COALESCE(sum(g.quantity),0) INTO used FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE g.source_ledger_id=source.ledger_id AND d.status='已过账';
    IF used+amount>-source.quantity THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='投入分配超过该领料批次扣除退料后的剩余数量'; END IF;
    INSERT INTO inventory_trace_links(output_ledger_id,input_ledger_id,quantity) VALUES(new_ledger,source.ledger_id,amount);
   END LOOP;
  END IF;
 END LOOP;
 IF NEW.status='已过账' THEN NEW.posted_at=clock_timestamp(); END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER inventory_document BEFORE INSERT OR UPDATE OR DELETE ON public.inventory_documents FOR EACH ROW EXECUTE FUNCTION public.inventory_document_guard();
-- A BEFORE trigger posts the new header before its new status is visible, but its FK already exists on UPDATE.
CREATE FUNCTION public.inventory_audit() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE v JSONB=CASE WHEN TG_OP='DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
BEGIN
 INSERT INTO inventory_changes(entity,record_id,action,actor,before_data,after_data) VALUES(TG_TABLE_NAME,(v->>TG_ARGV[0])::uuid,TG_OP,COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库'),CASE WHEN TG_OP<>'INSERT' THEN to_jsonb(OLD) END,CASE WHEN TG_OP<>'DELETE' THEN to_jsonb(NEW) END);RETURN NULL;
END $$;
CREATE TRIGGER inventory_audit AFTER INSERT OR UPDATE OR DELETE ON public.inventory_items FOR EACH ROW EXECUTE FUNCTION public.inventory_audit('item_id');
CREATE TRIGGER inventory_audit AFTER INSERT OR UPDATE OR DELETE ON public.inventory_racks FOR EACH ROW EXECUTE FUNCTION public.inventory_audit('rack_id');
CREATE TRIGGER inventory_audit AFTER INSERT OR UPDATE OR DELETE ON public.inventory_batches FOR EACH ROW EXECUTE FUNCTION public.inventory_audit('batch_id');
CREATE TRIGGER inventory_audit AFTER INSERT OR UPDATE OR DELETE ON public.inventory_documents FOR EACH ROW EXECUTE FUNCTION public.inventory_audit('document_id');
CREATE FUNCTION public.inventory_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='库存流水与审计不可修改或删除'; END $$;
CREATE TRIGGER inventory_immutable BEFORE UPDATE OR DELETE ON public.inventory_ledger FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();
CREATE TRIGGER inventory_immutable BEFORE UPDATE OR DELETE ON public.inventory_trace_links FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();
CREATE TRIGGER inventory_immutable BEFORE UPDATE OR DELETE ON public.inventory_changes FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();
CREATE TRIGGER inventory_immutable BEFORE UPDATE OR DELETE ON public.inventory_attachments FOR EACH ROW EXECUTE FUNCTION public.inventory_immutable();

-- Preserve legacy BOM components. New explicit links are checked without guessing by name.
ALTER FUNCTION public.validate_bom_components(JSONB,TEXT,BOOLEAN) RENAME TO validate_bom_components_019;
CREATE FUNCTION public.validate_bom_components(lines JSONB,mother_code TEXT,strict BOOLEAN) RETURNS VOID LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE stripped JSONB; l JSONB; i inventory_items;
BEGIN
 -- Entity-specific automatic numbers can coincide; linked identities use UUIDs for cycle checks.
 SELECT COALESCE(jsonb_agg(CASE WHEN value->>'item_id' IS NULL THEN value-'item_id' ELSE
  (value-'item_id')||jsonb_build_object('material_code',CASE WHEN EXISTS(SELECT 1 FROM inventory_items m JOIN products p ON p.product_id=m.product_id WHERE m.item_id=(value->>'item_id')::uuid AND p.product_code=mother_code) THEN mother_code ELSE 'I-'||(value->>'item_id') END) END),'[]') INTO stripped FROM jsonb_array_elements(lines);
 PERFORM validate_bom_components_019(stripped,mother_code,strict);
 FOR l IN SELECT value FROM jsonb_array_elements(lines) LOOP
  IF l->>'item_id' IS NOT NULL THEN
   SELECT * INTO i FROM inventory_items WHERE item_id=(l->>'item_id')::uuid FOR SHARE;
   IF i.item_id IS NULL OR (l->>'material_code',l->>'material_name',COALESCE(l->>'model',''),l->>'unit') IS DISTINCT FROM (i.item_code,i.item_name,i.model,i.unit) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM子件须与所选物料档案的编号、名称、型号和单位一致'; END IF;
  END IF;
 END LOOP;
END $$;
CREATE FUNCTION public.inventory_lock_for_write() RETURNS VOID LANGUAGE sql SECURITY DEFINER SET search_path=public,pg_temp AS $$ SELECT inventory_lock() $$;
CREATE FUNCTION public.inventory_attach(batch UUID,name TEXT,kind TEXT,bytes BYTEA) RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE identifier UUID;
BEGIN
 IF length(name) NOT BETWEEN 1 AND 200 OR octet_length(bytes) NOT BETWEEN 1 AND 5242880 OR NOT (
  (kind='application/pdf' AND substring(bytes FROM 1 FOR 5)=decode('255044462d','hex')) OR
  (kind='image/png' AND substring(bytes FROM 1 FOR 8)=decode('89504e470d0a1a0a','hex')) OR
  (kind='image/jpeg' AND substring(bytes FROM 1 FOR 3)=decode('ffd8ff','hex'))) THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='附件须为5MB以内的PDF、PNG或JPEG'; END IF;
 PERFORM 1 FROM inventory_batches WHERE batch_id=batch FOR UPDATE;
 IF (SELECT count(*) FROM inventory_attachments WHERE batch_id=batch)>=50 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='每批次最多50个附件'; END IF;
 INSERT INTO inventory_attachments(batch_id,file_name,file_type,content,created_by) VALUES(batch,name,kind,bytes,COALESCE(NULLIF(current_setting('app.actor',true),''),'MCP/数据库')) RETURNING attachment_id INTO identifier;
 RETURN identifier;
END $$;
REVOKE ALL ON FUNCTION public.inventory_lock_for_write(),public.inventory_attach(UUID,TEXT,TEXT,BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.inventory_lock_for_write(),public.inventory_attach(UUID,TEXT,TEXT,BYTEA) TO mcp_writer;
-- A report reversal cannot take good output below already received finished stock.
CREATE FUNCTION public.inventory_report_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE good NUMERIC; received NUMERIC;
BEGIN
 IF NEW.reverses_id IS NOT NULL THEN
  PERFORM inventory_lock();
  PERFORM 1 FROM production_work_orders WHERE work_order_id=NEW.work_order_id FOR UPDATE;
  SELECT COALESCE(good_quantity,0) INTO good FROM work_order_totals WHERE work_order_id=NEW.work_order_id;
  SELECT COALESCE(sum(g.quantity),0) INTO received FROM inventory_ledger g JOIN inventory_documents d USING(document_id) JOIN inventory_items i USING(item_id) WHERE d.work_order_id=NEW.work_order_id AND d.kind='生产入库' AND d.status='已过账' AND g.reverses_id IS NULL AND i.category='成品';
  IF good-(SELECT good_quantity FROM production_reports WHERE report_id=NEW.reverses_id)<received THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='报工产出已入库，请先冲销对应生产入库单'; END IF;
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER z_inventory_report BEFORE INSERT ON public.production_reports FOR EACH ROW EXECUTE FUNCTION public.inventory_report_guard();
REVOKE ALL ON FUNCTION public.inventory_report_guard() FROM PUBLIC;
CREATE FUNCTION public.inventory_order_guard() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE shipped NUMERIC;
BEGIN
 PERFORM inventory_lock();
 SELECT COALESCE(-sum(g.quantity),0) INTO shipped FROM inventory_ledger g JOIN inventory_documents d USING(document_id) WHERE d.order_id=OLD.order_id AND d.kind='销售出库' AND d.status='已过账' AND g.reverses_id IS NULL;
 IF (NEW.customer_id,NEW.customer) IS DISTINCT FROM (OLD.customer_id,OLD.customer) AND EXISTS(SELECT 1 FROM inventory_documents WHERE order_id=OLD.order_id AND kind='销售出库' AND status IN ('已过账','已冲销')) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已有出库历史，客户资料不可改写；请另建正确客户的订单，保留原追溯记录';
 END IF;
 IF shipped>0 AND (NEW.quantity<shipped OR (NEW.product_id,NEW.product_model,NEW.unit) IS DISTINCT FROM (OLD.product_id,OLD.product_model,OLD.unit) OR NEW.status='已取消') THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单已有有效销售出库，不能减少到已出库数量以下、改换产品规格或取消；请先处理出库单';
 END IF;RETURN NEW;
END $$;
CREATE TRIGGER z_inventory_order BEFORE UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.inventory_order_guard();
REVOKE ALL ON FUNCTION public.inventory_order_guard() FROM PUBLIC;
GRANT SELECT ON public.inventory_control,public.inventory_racks,public.inventory_items,public.inventory_batches,public.inventory_documents,public.inventory_balances,public.inventory_ledger,public.inventory_trace_links,public.inventory_changes TO dsh_operator,mcp_writer;
GRANT INSERT,UPDATE ON public.inventory_racks,public.inventory_items,public.inventory_batches TO mcp_writer;
GRANT INSERT,UPDATE,DELETE ON public.inventory_documents TO mcp_writer;
GRANT SELECT ON public.inventory_attachments TO mcp_writer;
REVOKE ALL ON FUNCTION public.inventory_move(UUID,UUID,UUID,UUID,UUID,NUMERIC,UUID,UUID),public.inventory_lock(),public.inventory_master_guard(),public.inventory_document_guard(),public.inventory_audit() FROM PUBLIC;
COMMIT;
