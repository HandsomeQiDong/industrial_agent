-- Read-only post-022 integrity checks. First three results should be zero.
BEGIN TRANSACTION READ ONLY;
SELECT count(*) AS orphan_product_categories FROM public.products p
LEFT JOIN public.product_categories c USING(category_id)
WHERE p.category_id IS NOT NULL AND c.category_id IS NULL;
SELECT count(*) AS unlinked_inventory_items FROM public.inventory_items i
LEFT JOIN public.products p USING(product_id) WHERE p.product_id IS NULL;
SELECT count(*) AS broken_template_links FROM public.product_categories c
CROSS JOIN LATERAL unnest(c.template_ids) linked(id)
LEFT JOIN public.product_attribute_templates t ON t.template_id=linked.id
WHERE t.template_id IS NULL;
-- These are review queues, NOT migration failures. Do not guess a replacement category.
SELECT product_id,product_code,product_name,lifecycle_status,legacy_classification
FROM public.products WHERE category_id IS NULL ORDER BY product_code;
SELECT p.product_code,p.product_name,public.product_category_path(p.category_id) AS category_path
FROM public.products p WHERE p.category_id IS NOT NULL
AND NOT public.product_category_available(p.category_id,TRUE) ORDER BY p.product_code;
SELECT c.category_code,public.product_category_path(c.category_id) AS path,c.is_active,c.is_legacy,
 (SELECT count(*) FROM public.products p WHERE p.category_id=c.category_id) AS product_count
FROM public.product_categories c WHERE c.is_legacy ORDER BY c.category_code;
COMMIT;
