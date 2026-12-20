-- Apply after 031. Reuse the immutable unit codes from 018 and order precision from 031.
-- NUMERIC without typmod plus a scale check rejects excess precision instead of rounding it.
BEGIN;
DO $$
DECLARE generated RECORD;
BEGIN
 IF (SELECT atttypid='numeric'::regtype FROM pg_attribute
     WHERE attrelid='public.quotation_items'::regclass AND attname='quantity') THEN
  RETURN;
 END IF;
 LOCK TABLE public.quotation_items IN ACCESS EXCLUSIVE MODE;
 CREATE TEMP TABLE quote_quantity_generated ON COMMIT DROP AS
 SELECT a.attname,format_type(a.atttypid,a.atttypmod) AS data_type,
        pg_get_expr(d.adbin,d.adrelid) AS expression,col_description(a.attrelid,a.attnum) AS description
 FROM pg_attribute a JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 WHERE a.attrelid='public.quotation_items'::regclass AND a.attgenerated<>'';
 FOR generated IN SELECT * FROM quote_quantity_generated LOOP
  EXECUTE format('ALTER TABLE public.quotation_items DROP COLUMN %I',generated.attname);
 END LOOP;
 ALTER TABLE public.quotation_items ALTER COLUMN quantity TYPE NUMERIC USING quantity::numeric;
 ALTER TABLE public.quotation_items ADD CONSTRAINT quotation_items_quantity_precision CHECK
  (quantity>0 AND quantity<=2147483647 AND scale(trim_scale(quantity))<=6),
 ADD CONSTRAINT quotation_items_quantity_unit_precision CHECK
  (unit IN ('毫米','厘米','米','平方米','立方米','升','克','千克','吨') OR quantity=trunc(quantity));
 FOR generated IN SELECT * FROM quote_quantity_generated LOOP
  EXECUTE format('ALTER TABLE public.quotation_items ADD COLUMN %I %s GENERATED ALWAYS AS (%s) STORED',
   generated.attname,generated.data_type,generated.expression);
  EXECUTE format('COMMENT ON COLUMN public.quotation_items.%I IS %L',generated.attname,generated.description);
 END LOOP;
END $$;
COMMIT;
