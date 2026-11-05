-- Q1 · ML team: units sold per product per day, September 2026. Untuned: plain copies.
SELECT o.order_date, oi.p_id, SUM(oi.qty) AS units_sold
FROM `data-engineering-i1.g08_warehouse.order_items` AS oi
JOIN `data-engineering-i1.g08_warehouse.orders` AS o USING (order_id)
WHERE o.order_date >= '2026-09-01' AND o.order_date < '2026-10-01'
GROUP BY o.order_date, oi.p_id
