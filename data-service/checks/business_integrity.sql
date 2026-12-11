-- Read-only checks before/after migration 008. Never guess dates or customer IDs.
SELECT order_id, customer, status, order_date, due_date, actual_delivery_date, estimated_delivery_date
FROM public.orders
WHERE status NOT IN ('待生产','生产中','待发运','已交付','已取消')
   OR ((status='已交付') <> (actual_delivery_date IS NOT NULL))
   OR due_date<order_date OR actual_delivery_date<order_date OR estimated_delivery_date<order_date
ORDER BY order_id;

-- Safe to run before 008 too: list legacy names that have no unique exact match.
SELECT o.order_id,o.customer,count(c.customer_id) AS matching_customers
FROM public.orders o LEFT JOIN public.customers c ON btrim(c.customer_name)=btrim(o.customer)
WHERE NOT EXISTS (SELECT 1 FROM public.quotation_items i WHERE i.generated_order_id=o.order_id)
GROUP BY o.order_id,o.customer HAVING count(c.customer_id)<>1 ORDER BY o.order_id;

SELECT quotation_id,quotation_number,revision,quote_date,delivery_date
FROM public.quotations WHERE delivery_date<quote_date ORDER BY quotation_number,revision;
