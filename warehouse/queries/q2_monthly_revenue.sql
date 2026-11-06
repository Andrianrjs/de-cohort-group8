-- Q2 · Finance: revenue per month, July to September 2026.
-- Tuned: the monthly_demand materialised view, filtered on its partition column.
SELECT month, SUM(revenue) AS revenue
FROM `data-engineering-i1.g08_warehouse.monthly_demand`
WHERE month >= '2026-07-01' AND month < '2026-10-01'
GROUP BY month
ORDER BY month
