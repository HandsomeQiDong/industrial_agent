-- Post-023 structural checks. Exceptions prevent a successful deployment check.
BEGIN TRANSACTION READ ONLY;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM public.orders o LEFT JOIN public.sales_order_headers h ON h.order_id=o.sales_order_id WHERE h.order_id IS NULL)
 OR EXISTS(SELECT 1 FROM public.sales_order_headers h WHERE NOT EXISTS(SELECT 1 FROM public.orders o WHERE o.sales_order_id=h.order_id))
 THEN RAISE EXCEPTION '销售订单表头/明细关联不完整';END IF;
 IF EXISTS(SELECT 1 FROM public.orders GROUP BY sales_order_id HAVING count(*)>100 OR min(line_number)<=0)
 OR EXISTS(SELECT 1 FROM public.orders a JOIN public.orders b ON a.sales_order_id=b.sales_order_id
 WHERE (a.customer_id,a.customer_snapshot,a.customer,a.owner_name,a.order_date,a.pricing_mode)
 IS DISTINCT FROM (b.customer_id,b.customer_snapshot,b.customer,b.owner_name,b.order_date,b.pricing_mode))
 OR EXISTS(SELECT 1 FROM public.orders o JOIN public.sales_order_headers h ON h.order_id=o.sales_order_id WHERE o.pricing_mode<>h.pricing_mode)
 THEN RAISE EXCEPTION '销售订单明细公共资料或计价口径不一致';END IF;
 IF EXISTS(SELECT 1 FROM public.orders o JOIN public.sales_order_headers h ON h.order_id=o.sales_order_id
 LEFT JOIN public.quotation_items i ON i.item_id=o.source_quotation_item_id
 WHERE h.pricing_mode='standard' AND h.source_quotation_id IS DISTINCT FROM i.quotation_id)
 OR EXISTS(SELECT 1 FROM public.sales_order_register d JOIN public.quotations q ON q.quotation_id=d.source_quotation_id
 CROSS JOIN LATERAL(SELECT sum(net_amount) AS net_total,sum(tax_amount) AS tax_total FROM public.quotation_items WHERE quotation_id=q.quotation_id) totals
 WHERE d.pricing_mode='standard' AND (d.amount,d.tax_total,d.shipping_fee,d.grand_total)
 IS DISTINCT FROM (totals.net_total,totals.tax_total,q.shipping_fee,totals.net_total+totals.tax_total+q.shipping_fee))
 THEN RAISE EXCEPTION '整单报价来源或成交金额不一致';END IF;
END $$;
SELECT pricing_mode,count(*) AS documents,sum(items_count) AS execution_lines FROM public.sales_order_register GROUP BY pricing_mode ORDER BY pricing_mode;
-- Informational only: historical anomalies are retained, not silently repaired.
SELECT order_id,status,order_date,due_date,actual_delivery_date FROM public.orders
 WHERE status NOT IN ('待生产','生产中','待发运','已交付','已取消') OR due_date<order_date
 OR ((status='已交付')<>(actual_delivery_date IS NOT NULL)) ORDER BY order_id;
COMMIT;
