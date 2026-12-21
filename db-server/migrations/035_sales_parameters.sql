BEGIN;
LOCK TABLE product_categories, product_attribute_templates, products IN ACCESS EXCLUSIVE MODE;
CREATE TABLE auth.sales_schema_backup (
 relation_name text, ref uuid, original jsonb NOT NULL, cleaned jsonb NOT NULL,
 signature text, original_version bigint, PRIMARY KEY(relation_name,ref)
);
CREATE FUNCTION public.sales_normalize_parameters(fields jsonb,legacy boolean DEFAULT false) RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog AS $$
DECLARE f jsonb; seen jsonb='{}'; prior jsonb; keys text[]='{}'; k text;
BEGIN
 FOR f IN SELECT value FROM jsonb_array_elements(fields) LOOP
  k=f->>'key';
  IF k IS NULL OR k='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数编码不能为空'; END IF;
  IF k='material' AND f->>'label' IN ('材质','材料牌号') THEN
    f=f||jsonb_build_object('label','材料牌号');
  END IF;
  -- These aliases coexist in the 021/022 seed catalogs. Only translate known historical labels.
  IF legacy THEN
   IF k='material' AND f->>'label'='阀体材质' THEN f=f||jsonb_build_object('label','材料牌号'); END IF;
   IF k='dn' AND f->>'label'='公称通径 DN' THEN f=f||jsonb_build_object('label','公称尺寸'); END IF;
   IF k='pressure' AND f->>'label'='公称压力' THEN f=f||jsonb_build_object('label','压力等级'); END IF;
  END IF;
  prior=seen->k;
  IF prior IS NULL THEN keys=array_append(keys,k);
  ELSE
   IF prior->>'type' IS DISTINCT FROM f->>'type' OR prior->>'label' IS DISTINCT FROM f->>'label'
     OR (prior?'unit' AND f?'unit' AND prior->>'unit'<>f->>'unit') THEN
    RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数类型、标签或单位冲突：'||k;
   END IF;
   f=f||prior||jsonb_build_object('identity',coalesce((prior->>'identity')::boolean,false) OR coalesce((f->>'identity')::boolean,false),
    'required',coalesce((prior->>'required')::boolean,false) OR coalesce((f->>'required')::boolean,false),
    'searchable',coalesce((prior->>'searchable')::boolean,false) OR coalesce((f->>'searchable')::boolean,false));
  END IF;
  seen=jsonb_set(seen,ARRAY[k],f);
 END LOOP;
 RETURN coalesce((SELECT jsonb_agg(seen->key ORDER BY n) FROM unnest(keys) WITH ORDINALITY u(key,n)),'[]');
END $$;

INSERT INTO auth.sales_schema_backup
SELECT kind,id,fields,cleaned,signature,version FROM (
 SELECT *,sales_normalize_parameters(fields,true) cleaned FROM (
  SELECT 'category' kind,category_id id,attribute_schema fields,NULL::text signature,version FROM product_categories
  UNION ALL SELECT 'template',template_id,attribute_schema,NULL,version FROM product_attribute_templates
  UNION ALL SELECT 'product',product_id,attribute_schema,template_signature,version FROM products
 ) docs
) changes WHERE fields IS DISTINCT FROM cleaned;

UPDATE product_categories SET attribute_schema=b.cleaned FROM auth.sales_schema_backup b
 WHERE b.relation_name='category' AND category_id=b.ref;
UPDATE product_attribute_templates SET attribute_schema=b.cleaned FROM auth.sales_schema_backup b
 WHERE b.relation_name='template' AND template_id=b.ref;

-- Product rules otherwise copy the old snapshot back. Do not reapply unrelated template revisions.
ALTER TABLE products DISABLE TRIGGER product_rules;
ALTER TABLE products DISABLE TRIGGER product_stock_sync;
UPDATE products p SET attribute_schema=b.cleaned,template_signature=md5(p.template_sources::text||b.cleaned::text),
 version=p.version+1 FROM auth.sales_schema_backup b WHERE b.relation_name='product' AND p.product_id=b.ref;
ALTER TABLE products ENABLE TRIGGER product_stock_sync;
ALTER TABLE products ENABLE TRIGGER product_rules;

CREATE FUNCTION public.sales_parameter_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=public,pg_temp AS $$
DECLARE conflict text;
BEGIN
 PERFORM pg_advisory_xact_lock(210021);
 NEW.attribute_schema=sales_normalize_parameters(NEW.attribute_schema);
 SELECT f->>'key' INTO conflict FROM jsonb_array_elements(NEW.attribute_schema) f,
 (SELECT attribute_schema FROM product_categories WHERE category_id IS DISTINCT FROM (to_jsonb(NEW)->>'category_id')::uuid
  UNION ALL SELECT attribute_schema FROM product_attribute_templates WHERE template_id IS DISTINCT FROM (to_jsonb(NEW)->>'template_id')::uuid) docs,
 LATERAL jsonb_array_elements(docs.attribute_schema) prior
 WHERE prior->>'key'=f->>'key' AND (prior->>'type'<>f->>'type' OR prior->>'label'<>f->>'label') LIMIT 1;
 IF conflict IS NOT NULL THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='参数模板冲突，同一编码须使用一致的类型和标签：'||conflict; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER check_035 BEFORE INSERT OR UPDATE OF attribute_schema ON product_attribute_templates FOR EACH ROW EXECUTE FUNCTION sales_parameter_guard();
CREATE TRIGGER a_check_035 BEFORE INSERT OR UPDATE OF attribute_schema ON product_categories FOR EACH ROW EXECUTE FUNCTION sales_parameter_guard();
CREATE TABLE auth.sales_original_composer AS SELECT pg_get_functiondef('public.compose_product_schema(uuid,text[])'::regprocedure) AS src;
DO $$
DECLARE src text=(SELECT s.src FROM auth.sales_original_composer s);
BEGIN
 IF strpos(src,'prior->>''type''<>field->>''type'' OR')=0 THEN RAISE EXCEPTION 'Unexpected schema composer'; END IF;
 EXECUTE replace(src,'prior->>''type''<>field->>''type'' OR','prior->>''label''<>field->>''label'' OR prior->>''type''<>field->>''type'' OR');
END $$;
COMMIT;
