-- Sales quantities use exact decimals for measured units. Apply once after 023.
-- The transaction preserves IDs, references, computed amounts, view definitions and grants.
BEGIN;
DO $$
DECLARE generated RECORD; v RECORD; permission RECORD;
BEGIN
 IF (SELECT atttypid='numeric'::regtype FROM pg_attribute WHERE attrelid='public.orders'::regclass AND attname='quantity') THEN
  RETURN;
 END IF;
 LOCK TABLE public.orders IN ACCESS EXCLUSIVE MODE;
 CREATE TEMP TABLE quantity_views ON COMMIT DROP AS
 SELECT c.oid,c.relname,pg_get_viewdef(c.oid,true) AS definition,pg_get_userbyid(c.relowner) AS owner,c.reloptions
 FROM pg_class c WHERE c.oid IN ('public.sales_order_register'::regclass,'public.sales_order_lines'::regclass);
 CREATE TEMP TABLE quantity_view_grants ON COMMIT DROP AS
 SELECT saved_view.relname,a.grantee,a.privilege_type,a.is_grantable FROM quantity_views saved_view JOIN pg_class c ON c.oid=saved_view.oid
 CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a;
 CREATE TEMP TABLE quantity_generated ON COMMIT DROP AS
 SELECT a.attname,format_type(a.atttypid,a.atttypmod) AS data_type,pg_get_expr(d.adbin,d.adrelid) AS expression,
 col_description(a.attrelid,a.attnum) AS description
 FROM pg_attribute a JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 WHERE a.attrelid='public.orders'::regclass AND a.attname IN ('amount','line_net_amount','line_tax_amount');
 DROP VIEW public.sales_order_register,public.sales_order_lines;
 FOR generated IN SELECT * FROM quantity_generated LOOP
  EXECUTE format('ALTER TABLE public.orders DROP COLUMN %I',generated.attname);
 END LOOP;
 ALTER TABLE public.orders ALTER COLUMN quantity TYPE NUMERIC USING quantity::numeric;
 ALTER TABLE public.orders ADD CONSTRAINT orders_quantity_precision CHECK
  (quantity>0 AND quantity<=2147483647 AND scale(trim_scale(quantity))<=6),
 ADD CONSTRAINT orders_quantity_unit_precision CHECK
  (unit IN ('毫米','厘米','米','平方米','立方米','升','克','千克','吨') OR quantity=trunc(quantity));
 FOR generated IN SELECT * FROM quantity_generated LOOP
  EXECUTE format('ALTER TABLE public.orders ADD COLUMN %I %s GENERATED ALWAYS AS (%s) STORED',generated.attname,generated.data_type,generated.expression);
  EXECUTE format('COMMENT ON COLUMN public.orders.%I IS %L',generated.attname,generated.description);
 END LOOP;
 FOR v IN SELECT * FROM quantity_views LOOP
  EXECUTE format('CREATE VIEW public.%I %s AS %s',v.relname,
   CASE WHEN v.reloptions IS NULL THEN '' ELSE 'WITH ('||array_to_string(v.reloptions,',')||')' END,v.definition);
  EXECUTE format('ALTER VIEW public.%I OWNER TO %I',v.relname,v.owner);
 END LOOP;
 FOR permission IN SELECT * FROM quantity_view_grants LOOP
  EXECUTE format('GRANT %s ON public.%I TO %s %s',permission.privilege_type,permission.relname,
   CASE WHEN permission.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(permission.grantee)) END,
   CASE WHEN permission.is_grantable THEN 'WITH GRANT OPTION' ELSE '' END);
 END LOOP;
END $$;
COMMIT;
