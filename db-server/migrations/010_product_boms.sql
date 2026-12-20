BEGIN;
CREATE SEQUENCE IF NOT EXISTS public.product_bom_number_seq AS BIGINT;
CREATE TABLE public.product_boms (
    bom_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bom_code VARCHAR(50) NOT NULL DEFAULT ('BOM-' || nextval('public.product_bom_number_seq')::text),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision>0),
    previous_version_id UUID REFERENCES public.product_boms(bom_id),
    product_code VARCHAR(50) NOT NULL CHECK (btrim(product_code)<>''),
    product_name VARCHAR(100) NOT NULL CHECK (btrim(product_name)<>''),
    product_model VARCHAR(100) NOT NULL DEFAULT '',
    base_quantity NUMERIC(18,6) NOT NULL DEFAULT 1 CHECK (base_quantity>0),
    unit VARCHAR(20) NOT NULL DEFAULT '台' CHECK (btrim(unit)<>''),
    customer_id UUID REFERENCES public.customers(customer_id),
    status VARCHAR(20) NOT NULL DEFAULT '草稿' CHECK (status IN ('草稿','已审核','已启用','已停用')),
    valid_from DATE NOT NULL DEFAULT CURRENT_DATE,
    valid_to DATE CHECK (valid_to IS NULL OR valid_to>=valid_from),
    components JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(components)='array' AND jsonb_array_length(components)<=200),
    change_reason TEXT NOT NULL DEFAULT '',
    remark TEXT NOT NULL DEFAULT '',
    created_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
    updated_by VARCHAR(100) NOT NULL DEFAULT 'MCP/数据库',
    approved_by VARCHAR(100),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(bom_code,revision)
);
COMMENT ON TABLE public.product_boms IS '产品BOM版本；components保存同一版本的多层子件明细，整单原子保存';
CREATE INDEX product_boms_customer ON public.product_boms(customer_id);
CREATE INDEX product_boms_previous ON public.product_boms(previous_version_id);
CREATE INDEX product_boms_list ON public.product_boms(updated_at DESC,bom_id);
CREATE UNIQUE INDEX product_boms_one_active ON public.product_boms
    (upper(product_code),product_model,COALESCE(customer_id,'00000000-0000-0000-0000-000000000000'::uuid)) WHERE status='已启用';

CREATE FUNCTION public.validate_bom_components(lines JSONB, mother_code TEXT, strict BOOLEAN) RETURNS VOID
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE item JSONB; ancestor JSONB; cursor_id UUID; visited UUID[]; amount NUMERIC; identifier UUID;
BEGIN
  IF jsonb_typeof(lines)<>'array' OR jsonb_array_length(lines)>200 THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM子项必须为明细数组，最多200行';
  END IF;
  IF strict AND jsonb_array_length(lines)=0 THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='审核前请至少添加一行子件物料';
  END IF;
  IF (SELECT count(DISTINCT (row->>'line_id')::uuid) FROM jsonb_array_elements(lines) row)<>jsonb_array_length(lines) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='子项行标识缺失或重复';
  END IF;
  FOR item IN SELECT value FROM jsonb_array_elements(lines) LOOP
    IF jsonb_typeof(item)<>'object' OR NOT (item ?& ARRAY['line_id','material_code','material_name','unit','quantity']) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='子项缺少物料编码、名称、单位、用量或行标识';
    END IF;
    identifier=(item->>'line_id')::uuid;
    IF EXISTS (SELECT 1 FROM jsonb_object_keys(item) k WHERE k NOT IN
      ('line_id','parent_line_id','material_code','material_name','model','kind','quantity','unit','loss_percent','fixed_loss','remark'))
      OR (item ? 'model' AND jsonb_typeof(item->'model')<>'string')
      OR (item ? 'kind' AND jsonb_typeof(item->'kind')<>'string')
      OR (item ? 'remark' AND jsonb_typeof(item->'remark')<>'string')
      OR length(COALESCE(item->>'remark',''))>2000 THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM子项含未知字段或规格、类型、说明格式无效';
    END IF;
    IF jsonb_typeof(item->'material_code')<>'string' OR jsonb_typeof(item->'material_name')<>'string' OR jsonb_typeof(item->'unit')<>'string'
      OR COALESCE(btrim(item->>'material_code'),'')='' OR length(item->>'material_code')>50
      OR COALESCE(btrim(item->>'material_name'),'')='' OR length(item->>'material_name')>100
      OR COALESCE(btrim(item->>'unit'),'')='' OR length(item->>'unit')>20
      OR length(COALESCE(item->>'model',''))>100
      OR COALESCE(item->>'kind','外购件') NOT IN ('原材料','外购件','自制件') THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='子项物料编码、名称、规格、单位或类型无效';
    END IF;
    IF upper(btrim(item->>'material_code'))=upper(btrim(mother_code)) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='母件不能作为自身的子件，请检查物料编码';
    END IF;
    amount=(item->>'quantity')::numeric;
    IF amount IS NULL OR amount<=0 OR amount>=1000000000000 OR scale(amount)>6 THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='子件标准用量须大于0，最多6位小数';
    END IF;
    amount=CASE WHEN item ? 'loss_percent' THEN (item->>'loss_percent')::numeric ELSE 0 END;
    IF amount IS NULL OR amount<0 OR amount>100 OR scale(amount)>4 THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='损耗率须在0至100之间，最多4位小数';
    END IF;
    amount=CASE WHEN item ? 'fixed_loss' THEN (item->>'fixed_loss')::numeric ELSE 0 END;
    IF amount IS NULL OR amount<0 OR amount>=1000000000000 OR scale(amount)>6 THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='固定损耗不得小于0，最多6位小数';
    END IF;
    cursor_id=(item->>'parent_line_id')::uuid;
    visited=ARRAY[(item->>'line_id')::uuid];
    WHILE cursor_id IS NOT NULL LOOP
      identifier=cursor_id::uuid;
      IF cursor_id=ANY(visited) OR cardinality(visited)>=10 THEN
        RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM存在循环引用或超过10层';
      END IF;
      SELECT value INTO ancestor FROM jsonb_array_elements(lines) WHERE (value->>'line_id')::uuid=cursor_id;
      IF ancestor IS NULL OR COALESCE(ancestor->>'kind','外购件')<>'自制件' THEN
        RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='上级子项不存在或不是自制件';
      END IF;
      IF upper(btrim(ancestor->>'material_code'))=upper(btrim(item->>'material_code')) THEN
        RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='同一物料不能出现在自身下级，请检查物料编码';
      END IF;
      visited=array_append(visited,cursor_id);
      cursor_id=(ancestor->>'parent_line_id')::uuid;
    END LOOP;
    IF strict AND item->>'kind'='自制件' AND NOT EXISTS
      (SELECT 1 FROM jsonb_array_elements(lines) row WHERE (row->>'parent_line_id')::uuid=(item->>'line_id')::uuid) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='自制件须维护下级组成；整体外购时请改为外购件';
    END IF;
  END LOOP;
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM子项的行标识、数量或损耗格式无效';
END $$;

CREATE FUNCTION public.enforce_product_bom_rules() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE previous product_boms; today DATE=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
  IF TG_OP='DELETE' THEN
    IF OLD.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='只可删除草稿，已审核BOM请停用'; END IF;
    RETURN OLD;
  END IF;
  IF TG_OP='INSERT' THEN
    IF NEW.status<>'草稿' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='新增BOM必须从草稿开始'; END IF;
    NEW.approved_by=NULL; NEW.approved_at=NULL;
    IF NEW.revision=1 AND NEW.previous_version_id IS NOT NULL THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='首版BOM不能指定上个版本';
    END IF;
    IF NEW.revision>1 THEN
      SELECT * INTO previous FROM product_boms WHERE bom_id=NEW.previous_version_id FOR UPDATE;
      IF previous IS NULL OR previous.status='草稿' OR previous.bom_code<>NEW.bom_code
        OR previous.revision+1<>NEW.revision OR btrim(NEW.change_reason)=''
        OR EXISTS(SELECT 1 FROM product_boms WHERE bom_code=NEW.bom_code AND revision>previous.revision) THEN
        RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='须从最新已审核版本修订，并填写变更原因';
      END IF;
    END IF;
  ELSE
    IF (NEW.bom_id,NEW.bom_code,NEW.revision,NEW.previous_version_id,NEW.created_by,NEW.created_at) IS DISTINCT FROM
       (OLD.bom_id,OLD.bom_code,OLD.revision,OLD.previous_version_id,OLD.created_by,OLD.created_at) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM编号、版本、来源及创建信息不可修改';
    END IF;
    IF OLD.status<>'草稿' AND (to_jsonb(NEW)-ARRAY['status','updated_by','updated_at','approved_by','approved_at']) IS DISTINCT FROM
       (to_jsonb(OLD)-ARRAY['status','updated_by','updated_at','approved_by','approved_at']) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已审核BOM内容冻结，请通过修订生成新版本';
    END IF;
    IF NEW.status<>OLD.status AND NOT (
      (OLD.status='草稿' AND NEW.status='已审核') OR
      (OLD.status='已审核' AND NEW.status IN ('已启用','已停用')) OR
      (OLD.status='已启用' AND NEW.status='已停用') OR
      (OLD.status='已停用' AND NEW.status='已启用')) THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='当前BOM状态不支持此操作';
    END IF;
    NEW.approved_at=OLD.approved_at; NEW.approved_by=OLD.approved_by;
    IF OLD.status='草稿' AND NEW.status='已审核' THEN
      NEW.approved_at=clock_timestamp(); NEW.approved_by=NEW.updated_by;
    END IF;
  END IF;
  PERFORM validate_bom_components(NEW.components,NEW.product_code,NEW.status<>'草稿');
  IF NEW.status='已启用' AND NEW.status IS DISTINCT FROM OLD.status AND
    (NEW.valid_from>today OR (NEW.valid_to IS NOT NULL AND NEW.valid_to<today)) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='BOM不在有效期内，请修订有效期后启用';
  END IF;
  NEW.updated_at=clock_timestamp();
  RETURN NEW;
END $$;
CREATE TRIGGER product_boms_rules BEFORE INSERT OR UPDATE OR DELETE ON public.product_boms
FOR EACH ROW EXECUTE FUNCTION public.enforce_product_bom_rules();

ALTER TABLE public.orders ADD COLUMN bom_id UUID REFERENCES public.product_boms(bom_id);
CREATE INDEX orders_bom ON public.orders(bom_id);
CREATE FUNCTION public.enforce_order_bom_link() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE bom product_boms; today DATE=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date;
BEGIN
  IF TG_OP='UPDATE' AND OLD.status IN ('已交付','已取消') AND NEW.bom_id IS DISTINCT FROM OLD.bom_id THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='已交付或已取消订单的BOM关联不可更换';
  END IF;
  IF NEW.bom_id IS NULL THEN RETURN NEW; END IF;
  SELECT * INTO bom FROM product_boms WHERE bom_id=NEW.bom_id FOR SHARE;
  IF bom IS NULL THEN RAISE EXCEPTION USING ERRCODE='23503',MESSAGE='关联BOM不存在'; END IF;
  IF TG_OP='INSERT' OR NEW.bom_id IS DISTINCT FROM OLD.bom_id THEN
    IF bom.status<>'已启用' OR bom.valid_from>today OR (bom.valid_to IS NOT NULL AND bom.valid_to<today)
      OR NEW.status IN ('已取消','已交付') THEN
      RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='仅未完成订单可关联有效期内已启用的BOM';
    END IF;
  END IF;
  IF btrim(NEW.product)<>bom.product_name OR btrim(COALESCE(NEW.product_model,''))<>bom.product_model
    OR NEW.unit<>bom.unit OR (bom.customer_id IS NOT NULL AND NEW.customer_id IS DISTINCT FROM bom.customer_id) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单产品名称、规格、单位或客户与BOM不一致，请先解除关联再修改';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER orders_bom_link BEFORE INSERT OR UPDATE ON public.orders
FOR EACH ROW EXECUTE FUNCTION public.enforce_order_bom_link();
GRANT SELECT ON public.product_boms TO dsh_operator;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.product_boms TO mcp_writer;
GRANT USAGE ON SEQUENCE public.product_bom_number_seq TO mcp_writer;
COMMIT;
