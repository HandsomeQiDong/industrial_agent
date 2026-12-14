BEGIN;
-- Reservations are separate from business records and survive cancelled forms.
CREATE TABLE auth.number_reservations(
 token UUID PRIMARY KEY DEFAULT gen_random_uuid(),user_id UUID NOT NULL REFERENCES auth.users(user_id),
 kind TEXT NOT NULL,number TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),consumed_at TIMESTAMPTZ,
 UNIQUE(kind,number)
);
CREATE FUNCTION auth.number_kind(kind TEXT) RETURNS JSONB LANGUAGE sql IMMUTABLE AS $$
 SELECT jsonb_build_object('table',v.t,'field',v.f,'sequence',v.s,'prefix',v.p) FROM (VALUES
 ('customers','customers','customer_code','customer_number_seq',''),
 ('orders','orders','order_id','order_number_seq',''),
 ('quotations','quotations','quotation_number',NULL,'QUO-'),
 ('boms','product_boms','bom_code','product_bom_number_seq','BOM-'),
 ('production-plans','production_plans','plan_number','production_plan_number_seq','PP-'),
 ('work-orders','production_work_orders','work_order_number','production_work_order_number_seq','WO-'),
 ('products','products','product_code','product_number_seq',''),
 ('categories','product_categories','category_code','product_category_number_seq',''),
 ('templates','product_attribute_templates','template_code','product_template_number_seq',''),
 ('racks','inventory_racks','rack_code','inventory_number_seq',''),
 ('batches','inventory_batches','batch_code','inventory_number_seq',''),
 ('documents','inventory_documents','document_number','inventory_number_seq','')
 ) v(k,t,f,s,p) WHERE v.k=kind
$$;
CREATE FUNCTION auth.reserve_number(kind TEXT,uid UUID,prior UUID DEFAULT NULL) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,auth,public AS $$
DECLARE spec JSONB=auth.number_kind(kind);r auth.number_reservations;n TEXT;occupied BOOLEAN;
BEGIN
 IF spec IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='不支持的编号类型';END IF;
 IF NOT EXISTS(SELECT 1 FROM auth.users WHERE user_id=uid AND is_active AND NOT must_change_password AND role IN ('admin','operator'))
 OR (kind IN ('categories','templates') AND NOT EXISTS(SELECT 1 FROM auth.users WHERE user_id=uid AND role='admin'))
 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='当前账号无权申请此编号';END IF;
 IF prior IS NOT NULL THEN
  SELECT * INTO r FROM auth.number_reservations WHERE token=prior AND user_id=uid AND number_reservations.kind=reserve_number.kind FOR UPDATE;
  IF r IS NULL OR r.consumed_at IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='草稿编号无效或已使用，请核对已保存记录';END IF;
  RETURN jsonb_build_object('token',r.token,'number',r.number);
 END IF;
 LOOP
  IF kind='quotations' THEN n='QUO-'||upper(substr(replace(gen_random_uuid()::text,'-',''),1,16));
  ELSE
   n=nextval(('public.'||(spec->>'sequence'))::regclass)::text;
   n=CASE WHEN kind='boms' THEN 'BOM-'||n ELSE (spec->>'prefix')||to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'||lpad(n,greatest(6,length(n)),'0') END;
  END IF;
  EXECUTE format('SELECT EXISTS(SELECT 1 FROM public.%I WHERE %I=$1)',spec->>'table',spec->>'field') INTO occupied USING n;
  IF kind='orders' AND NOT occupied THEN occupied=EXISTS(SELECT 1 FROM public.sales_order_headers WHERE order_id=n);END IF;
  IF kind='products' AND NOT occupied THEN occupied=EXISTS(SELECT 1 FROM public.inventory_items WHERE item_code=n);END IF;
  IF occupied THEN CONTINUE;END IF;
  INSERT INTO auth.number_reservations(user_id,kind,number) VALUES(uid,kind,n) ON CONFLICT DO NOTHING RETURNING * INTO r;
  EXIT WHEN r.token IS NOT NULL;
 END LOOP;
 RETURN jsonb_build_object('token',r.token,'number',r.number);
END $$;
CREATE FUNCTION auth.reservation_kind(value UUID,uid UUID) RETURNS TEXT LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,auth AS $$
 SELECT kind FROM auth.number_reservations WHERE token=value AND user_id=uid
$$;
CREATE FUNCTION public.apply_reserved_number() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,auth,public AS $$
DECLARE r auth.number_reservations;spec JSONB;v JSONB=to_jsonb(NEW);previous TEXT;
BEGIN
 IF NULLIF(current_setting('app.number_token',TRUE),'') IS NULL OR current_setting('app.number_claimed',TRUE)='1' THEN RETURN NEW;END IF;
 SELECT * INTO r FROM auth.number_reservations WHERE token=NULLIF(current_setting('app.number_token',TRUE),'')::uuid
 AND user_id=NULLIF(current_setting('app.number_user',TRUE),'')::uuid FOR UPDATE;
 IF r IS NULL OR r.consumed_at IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='预留编号无效或已使用，输入已保留';END IF;
 spec=auth.number_kind(r.kind);
 IF spec->>'table'<>TG_TABLE_NAME THEN RETURN NEW;END IF;
 IF TG_TABLE_NAME IN ('quotations','product_boms') AND (v->>'revision')::int>1 THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='修订沿用原编号，不使用新编号';END IF;
 previous=v->>(spec->>'field');
 IF TG_TABLE_NAME='orders' AND v->>'sales_order_id'=previous THEN v=jsonb_set(v,'{sales_order_id}',to_jsonb(r.number));END IF;
 v=jsonb_set(v,ARRAY[spec->>'field'],to_jsonb(r.number));
 NEW=jsonb_populate_record(NEW,v);
 UPDATE auth.number_reservations SET consumed_at=clock_timestamp() WHERE token=r.token;
 PERFORM set_config('app.number_claimed','1',TRUE);
 RETURN NEW;
END $$;
DO $$ DECLARE entry RECORD;BEGIN FOR entry IN SELECT value AS spec FROM unnest(ARRAY['customers','orders','quotations','boms','production-plans','work-orders','products','categories','templates','racks','batches','documents']) k CROSS JOIN LATERAL(SELECT auth.number_kind(k) AS value) s LOOP
 EXECUTE format('CREATE TRIGGER zz_reserved_number BEFORE INSERT ON public.%I FOR EACH ROW EXECUTE FUNCTION public.apply_reserved_number()',entry.spec->>'table');
END LOOP;END $$;
REVOKE ALL ON auth.number_reservations FROM PUBLIC;
REVOKE ALL ON FUNCTION auth.reserve_number(TEXT,UUID,UUID),auth.reservation_kind(UUID,UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.reserve_number(TEXT,UUID,UUID),auth.reservation_kind(UUID,UUID) TO mcp_writer;
COMMIT;
