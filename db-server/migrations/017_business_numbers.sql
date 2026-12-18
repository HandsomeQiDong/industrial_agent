BEGIN;

-- Numbers are allocated at INSERT, not in forms. Existing numbers are untouched.
CREATE SEQUENCE public.customer_number_seq AS BIGINT;
GRANT USAGE ON SEQUENCE public.customer_number_seq TO mcp_writer;

-- Defaults run before triggers and cannot distinguish an explicit caller value.
ALTER TABLE public.orders ALTER COLUMN order_id DROP DEFAULT;
ALTER TABLE public.product_boms ALTER COLUMN bom_code DROP DEFAULT;
ALTER TABLE public.production_plans ALTER COLUMN plan_number DROP DEFAULT;
ALTER TABLE public.production_work_orders ALTER COLUMN work_order_number DROP DEFAULT;

CREATE FUNCTION public.enforce_business_number() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE
  field_name TEXT=TG_ARGV[0];
  supplied TEXT=to_jsonb(NEW)->>field_name;
  number TEXT;
  serial_number TEXT;
  occupied BOOLEAN;
BEGIN
  IF TG_OP='UPDATE' THEN
    IF supplied IS DISTINCT FROM (to_jsonb(OLD)->>field_name) THEN
      RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='系统编号生成后不可修改';
    END IF;
    RETURN NEW;
  END IF;

  -- The existing revision triggers validate the predecessor, status and reason.
  IF TG_TABLE_NAME IN ('quotations','product_boms') AND (to_jsonb(NEW)->>'revision')::int>1 THEN
    RETURN NEW;
  END IF;
  IF supplied IS NOT NULL THEN
    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='编号由系统自动生成，新增时请勿填写';
  END IF;
  LOOP
    CASE TG_TABLE_NAME
      WHEN 'customers' THEN
        serial_number=nextval('public.customer_number_seq')::text;
        number=to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD')||'-'
          ||lpad(serial_number,greatest(6,length(serial_number)),'0');
      WHEN 'orders' THEN number=public.next_order_number();
      WHEN 'quotations' THEN number='QUO-'||upper(substr(replace(gen_random_uuid()::text,'-',''),1,16));
      WHEN 'product_boms' THEN number='BOM-'||nextval('public.product_bom_number_seq')::text;
      WHEN 'production_plans' THEN number=public.next_production_plan_number();
      WHEN 'production_work_orders' THEN number=public.next_work_order_number();
    END CASE;
    -- Skip historical numbers without changing them or resetting existing sequences.
    EXECUTE format('SELECT EXISTS(SELECT 1 FROM public.%I WHERE %I=$1)',TG_TABLE_NAME,field_name)
      INTO occupied USING number;
    EXIT WHEN NOT occupied;
  END LOOP;
  NEW=jsonb_populate_record(NEW,jsonb_build_object(field_name,number));
  RETURN NEW;
END $$;

-- Alphabetical ordering ensures allocation precedes business and linkage checks.
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.customers
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('customer_code');
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.orders
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('order_id');
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.quotations
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('quotation_number');
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.product_boms
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('bom_code');
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.production_plans
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('plan_number');
CREATE TRIGGER a_business_number BEFORE INSERT OR UPDATE ON public.production_work_orders
  FOR EACH ROW EXECUTE FUNCTION public.enforce_business_number('work_order_number');

COMMIT;
