-- Q2 · Finance: revenue per month, July to September 2026. Untuned: plain copies.
SELECT DATE_TRUNC(o.order_date, MONTH) AS month, SUM(oi.qty * oi.price_at_purchase) AS revenue
FROM `data-engineering-i1.g08_warehouse.order_items` AS oi
JOIN `data-engineering-i1.g08_warehouse.orders` AS o USING (order_id)
WHERE o.order_date >= '2026-07-01' AND o.order_date < '2026-10-01'
GROUP BY month
ORDER BY month
