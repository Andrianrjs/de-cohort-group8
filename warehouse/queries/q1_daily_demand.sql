-- Q1 · ML team: units sold per product per day, September 2026.
-- Tuned: the daily_demand materialised view, filtered on its partition column.
SELECT order_date, p_id, units_sold
FROM `data-engineering-i1.g08_warehouse.daily_demand`
WHERE order_date >= '2026-09-01' AND order_date < '2026-10-01'
