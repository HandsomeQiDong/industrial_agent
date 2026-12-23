BEGIN;
CREATE OR REPLACE FUNCTION public.guard_sales_order_header() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE q quotations;
BEGIN
 PERFORM public.inventory_lock_for_write();
 IF TG_OP='UPDATE' THEN
  IF (NEW.order_id,NEW.pricing_mode,NEW.source_quotation_id,NEW.created_at,NEW.created_by) IS DISTINCT FROM
     (OLD.order_id,OLD.pricing_mode,OLD.source_quotation_id,OLD.created_at,OLD.created_by) THEN
   RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='订单表头身份、来源及计价口径不可改写'; END IF;
  NEW.version=OLD.version+1;NEW.updated_at=clock_timestamp();NEW.updated_by=public.execution_actor();
 END IF;
 IF NEW.pricing_mode='legacy' AND NEW.shipping_fee IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='历史订单运费归属待核对，不可直接改为完整计价单据';END IF;
 IF NEW.pricing_mode='standard' THEN
  IF NEW.shipping_fee IS NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='标准订单须明确订单级运费'; END IF;
  IF NEW.source_quotation_id IS NOT NULL THEN
   SELECT * INTO q FROM quotations WHERE quotation_id=NEW.source_quotation_id;
   IF q.status<>'已接受' OR q.currency<>'CNY' OR (NEW.shipping_fee,NEW.payment_terms) IS DISTINCT FROM(q.shipping_fee,q.payment_terms) THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='报价转单的运费和商务条款须沿用接受版本';END IF;
  END IF;
 END IF;
 RETURN NEW;
END $$;
COMMIT;
