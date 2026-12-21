BEGIN;
LOCK TABLE product_categories, product_attribute_templates, products IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
 IF EXISTS(SELECT FROM auth.sales_schema_backup b LEFT JOIN (
 SELECT 'category' kind,category_id id,attribute_schema fields,version FROM product_categories
 UNION ALL SELECT 'template',template_id,attribute_schema,version FROM product_attribute_templates
 UNION ALL SELECT 'product',product_id,attribute_schema,version FROM products
 ) r ON (r.kind,r.id)=(b.relation_name,b.ref)
 WHERE r.fields IS DISTINCT FROM b.cleaned OR r.version<>b.original_version+1) THEN
  RAISE EXCEPTION '备份后已有修改，须人工核对';
 END IF;
 EXECUTE (SELECT src FROM auth.sales_original_composer);
END $$;
DROP TRIGGER check_035 ON product_attribute_templates;
DROP TRIGGER a_check_035 ON product_categories;
DROP FUNCTION public.sales_parameter_guard();
DROP FUNCTION public.sales_normalize_parameters(jsonb,boolean);
UPDATE product_categories SET attribute_schema=b.original FROM auth.sales_schema_backup b
 WHERE b.relation_name='category' AND category_id=b.ref;
UPDATE product_attribute_templates SET attribute_schema=b.original FROM auth.sales_schema_backup b
 WHERE b.relation_name='template' AND template_id=b.ref;
ALTER TABLE products DISABLE TRIGGER product_rules;
ALTER TABLE products DISABLE TRIGGER product_stock_sync;
UPDATE products p SET attribute_schema=b.original,template_signature=b.signature,version=p.version+1
 FROM auth.sales_schema_backup b WHERE b.relation_name='product' AND p.product_id=b.ref;
ALTER TABLE products ENABLE TRIGGER product_stock_sync;
ALTER TABLE products ENABLE TRIGGER product_rules;
DROP TABLE auth.sales_original_composer,auth.sales_schema_backup;
COMMIT;
