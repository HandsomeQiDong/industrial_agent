BEGIN;
-- Configuration lives outside public business records and survives business-data resets.
CREATE TABLE auth.base_data (
 category VARCHAR(12) NOT NULL CHECK(category IN ('currency','unit')),
 code VARCHAR(20) NOT NULL CHECK(length(btrim(code))>0),
 name VARCHAR(40) NOT NULL, group_name VARCHAR(20) NOT NULL DEFAULT '',
 is_active BOOLEAN NOT NULL DEFAULT TRUE, is_default BOOLEAN NOT NULL DEFAULT FALSE,
 sort_order INTEGER NOT NULL DEFAULT 0 CHECK(sort_order BETWEEN 0 AND 9999),
 version BIGINT NOT NULL DEFAULT 1,
 PRIMARY KEY(category,code), CHECK(NOT is_default OR is_active),
 CHECK(category<>'currency' OR code ~ '^[A-Z]{3}$')
);
CREATE UNIQUE INDEX base_data_one_default ON auth.base_data(category) WHERE is_default;
INSERT INTO auth.base_data(category,code,name,sort_order,is_default) VALUES
 ('currency','CNY','人民币',10,TRUE),('currency','USD','美元',20,FALSE),
 ('currency','EUR','欧元',30,FALSE),('currency','HKD','港币',40,FALSE),
 ('currency','JPY','日元',50,FALSE),('currency','GBP','英镑',60,FALSE);
INSERT INTO auth.base_data(category,code,name,group_name,sort_order,is_default)
 SELECT 'unit',name,name,group_name,ordinality*10,name='台'
 FROM unnest(ARRAY['台','件','套','个','只','支','根','毫米','厘米','米','平方米','立方米','升','克','千克','吨','批','箱','包','卷'],
 ARRAY['数量','数量','数量','数量','数量','数量','数量','长度','长度','长度','面积','体积','体积','重量','重量','重量','包装','包装','包装','包装'])
 WITH ORDINALITY AS units(name,group_name,ordinality);
-- Preserve unknown historical units, without allowing them in new business input.
INSERT INTO auth.base_data(category,code,name,group_name,is_active)
 SELECT DISTINCT 'unit',unit,unit,'历史',FALSE FROM (
 SELECT unit FROM public.quotation_items UNION SELECT unit FROM public.product_boms
 ) legacy WHERE unit IS NOT NULL AND length(btrim(unit))>0
 ON CONFLICT DO NOTHING;
CREATE TABLE auth.base_data_audit (
 audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 actor VARCHAR(100) NOT NULL, reason TEXT NOT NULL,
 before_data JSONB NOT NULL, after_data JSONB NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE FUNCTION auth.protect_base_data() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,auth AS $$
BEGIN
 IF TG_OP='DELETE' OR (NEW.category,NEW.code,NEW.name,NEW.group_name) IS DISTINCT FROM (OLD.category,OLD.code,OLD.name,OLD.group_name) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='基础数据编码和名称不可删除或改写，请使用启用或停用';
 END IF;
 NEW.version=OLD.version+1;
 INSERT INTO auth.base_data_audit(actor,reason,before_data,after_data) VALUES(
 COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'数据库维护'),
 COALESCE(NULLIF(current_setting('app.user_reason',TRUE),''),'数据库维护'),to_jsonb(OLD),to_jsonb(NEW));
 RETURN NEW;
END $$;
CREATE TRIGGER protect_base_data BEFORE UPDATE OR DELETE ON auth.base_data FOR EACH ROW EXECUTE FUNCTION auth.protect_base_data();
CREATE FUNCTION auth.require_base_data_default() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM auth.base_data WHERE category=NEW.category AND is_default AND is_active) THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='每类基础数据必须保留一个启用的默认值';
 END IF; RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER base_data_default AFTER UPDATE ON auth.base_data DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION auth.require_base_data_default();
GRANT SELECT ON auth.base_data TO mcp_reader,mcp_writer;
GRANT UPDATE(is_active,is_default,sort_order) ON auth.base_data TO mcp_writer;
-- Database defaults also serve MCP and SQL clients that omit a choice.
CREATE FUNCTION auth.base_data_default(kind TEXT) RETURNS VARCHAR LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,auth AS $$
 SELECT code FROM auth.base_data WHERE category=kind AND is_default AND is_active
$$;
REVOKE ALL ON FUNCTION auth.base_data_default(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.base_data_default(TEXT) TO mcp_writer;
ALTER TABLE public.quotations ALTER COLUMN currency SET DEFAULT auth.base_data_default('currency');
ALTER TABLE public.quotation_items ALTER COLUMN unit SET DEFAULT auth.base_data_default('unit');
-- Existing CNY column is retained; no historical quotation is rewritten.
ALTER TABLE public.quotations DROP CONSTRAINT quotations_currency_check;


CREATE FUNCTION auth.validate_quote_base_data() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,auth AS $$
DECLARE category_name TEXT; choice TEXT; prior_choice TEXT; valid BOOLEAN;
BEGIN
 IF TG_TABLE_NAME='quotations' THEN
  category_name='currency';choice=NEW.currency;
  IF TG_OP='UPDATE' THEN prior_choice=OLD.currency; END IF;
 ELSE
  category_name='unit';choice=NEW.unit;
  IF TG_OP='UPDATE' AND NEW.product=OLD.product AND COALESCE(NEW.product_model,'')=COALESCE(OLD.product_model,'') THEN prior_choice=OLD.unit; END IF;
 END IF;
 IF choice IS NOT DISTINCT FROM prior_choice THEN RETURN NEW; END IF;
 SELECT is_active INTO valid FROM auth.base_data WHERE category=category_name AND code=choice FOR SHARE;
 IF valid IS TRUE THEN RETURN NEW; END IF;
 -- Revision starts from the previous version, including its historical choices.
 IF TG_OP='INSERT' AND TG_TABLE_NAME='quotations' THEN
  IF NEW.revision>1 AND EXISTS(SELECT 1 FROM public.quotations WHERE quotation_number=NEW.quotation_number AND revision=NEW.revision-1 AND currency=choice) THEN RETURN NEW; END IF;
 ELSIF TG_OP='INSERT' AND TG_TABLE_NAME='quotation_items' THEN
  IF EXISTS(SELECT 1 FROM public.quotations q JOIN public.quotations p ON p.quotation_number=q.quotation_number AND p.revision=q.revision-1
   JOIN public.quotation_items i ON i.quotation_id=p.quotation_id
   WHERE q.quotation_id=NEW.quotation_id AND i.product=NEW.product AND COALESCE(i.product_model,'')=COALESCE(NEW.product_model,'') AND i.unit=choice) THEN RETURN NEW; END IF;
 END IF;
 RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=CASE WHEN category_name='currency' THEN '币种未启用，请选择启用的币种' ELSE '计量单位未启用，请选择启用的计量单位' END;
END $$;
CREATE TRIGGER b_quote_currency BEFORE INSERT OR UPDATE ON public.quotations FOR EACH ROW EXECUTE FUNCTION auth.validate_quote_base_data();
CREATE TRIGGER b_quote_unit BEFORE INSERT OR UPDATE ON public.quotation_items FOR EACH ROW EXECUTE FUNCTION auth.validate_quote_base_data();
-- Orders currently aggregate CNY only. Never silently convert a foreign-currency quotation.
CREATE FUNCTION public.guard_foreign_quote_order() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.source_quotation_item_id IS NOT NULL AND EXISTS(SELECT 1 FROM public.quotation_items i JOIN public.quotations q USING(quotation_id) WHERE i.item_id=NEW.source_quotation_item_id AND q.currency<>'CNY') THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='销售订单当前仅支持人民币，外币报价暂不可转单';
 END IF; RETURN NEW;
END $$;
CREATE TRIGGER b_foreign_quote_order BEFORE INSERT OR UPDATE ON public.orders FOR EACH ROW EXECUTE FUNCTION public.guard_foreign_quote_order();
REVOKE ALL ON FUNCTION auth.protect_base_data(),auth.validate_quote_base_data() FROM PUBLIC;
COMMIT;
