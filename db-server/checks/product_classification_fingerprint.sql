-- Run before AND after migration 022 while all business writes are stopped.
-- Identical counts and digests verify IDs, frozen documents and stock data were retained.
BEGIN TRANSACTION READ ONLY;
SELECT 'product_ids' AS object,count(*) AS records,
 md5(COALESCE(string_agg(product_id::text,',' ORDER BY product_id),'')) AS digest FROM public.products
UNION ALL SELECT 'inventory_items',count(*),md5(COALESCE(string_agg(md5(to_jsonb(i)::text),'' ORDER BY item_id),'')) FROM public.inventory_items i
UNION ALL SELECT 'inventory_ledger',count(*),md5(COALESCE(string_agg(md5(to_jsonb(l)::text),'' ORDER BY ledger_id),'')) FROM public.inventory_ledger l
UNION ALL SELECT 'quotation_items',count(*),md5(COALESCE(string_agg(md5(to_jsonb(q)::text),'' ORDER BY item_id),'')) FROM public.quotation_items q
UNION ALL SELECT 'orders',count(*),md5(COALESCE(string_agg(md5(to_jsonb(o)::text),'' ORDER BY order_id),'')) FROM public.orders o
UNION ALL SELECT 'product_boms',count(*),md5(COALESCE(string_agg(md5(to_jsonb(b)::text),'' ORDER BY bom_id),'')) FROM public.product_boms b
ORDER BY object;
COMMIT;
