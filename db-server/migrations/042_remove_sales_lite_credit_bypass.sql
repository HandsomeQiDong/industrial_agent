BEGIN;
-- Remove the workbench-only bypass while retaining the existing credit rules and data.
CREATE OR REPLACE FUNCTION auth.sales_credit_check() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public,pg_temp AS $$
DECLARE lim numeric; used numeric; late numeric;
BEGIN
 IF TG_TABLE_NAME='sales_order_headers' THEN
  IF NEW.shipping_fee IS NOT DISTINCT FROM OLD.shipping_fee THEN RETURN NULL; END IF;
  SELECT c.credit_limit INTO lim FROM customers c JOIN sales_order_register d USING(customer_id)
    WHERE d.order_id=NEW.order_id FOR UPDATE OF c;
  SELECT sum(b.outstanding),sum(b.overdue) INTO used,late FROM auth.sales_balances b
    WHERE b.status<>'已取消' AND b.customer_id=(SELECT customer_id FROM sales_order_register WHERE order_id=NEW.order_id);
 ELSE
  IF NEW.customer_id IS NULL OR NEW.status='已取消' THEN RETURN NULL; END IF;
  IF TG_OP='UPDATE' AND NEW.customer_id IS NOT DISTINCT FROM OLD.customer_id AND NEW.status IS DISTINCT FROM '已取消' AND OLD.status<>'已取消'
   AND (NEW.line_net_amount,NEW.line_tax_amount) IS NOT DISTINCT FROM (OLD.line_net_amount,OLD.line_tax_amount) THEN RETURN NULL; END IF;
  SELECT credit_limit INTO lim FROM customers WHERE customer_id=NEW.customer_id FOR UPDATE;
  SELECT sum(outstanding),sum(overdue) INTO used,late FROM auth.sales_balances WHERE customer_id=NEW.customer_id AND status<>'已取消';
 END IF;
 IF late>0 OR used>lim THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE=CASE WHEN late>0 THEN '客户存在逾期应收，请先核对回款' ELSE '订单将超出客户信用额度，请联系财务' END;
 END IF;
 RETURN NULL;
END $$;
COMMIT;
