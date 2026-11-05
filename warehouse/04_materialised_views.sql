-- L04 · Deliverable 3 · Materialised views for demand (dataset g08_warehouse).
-- Both read order_items_month (partitioned by month, clustered on p_id).
-- BigQuery stores the result and refreshes it incrementally when new order
-- lines arrive. Justified by the collapse ratio in docs/warehouse-tuning.md, section 3.
-- Built on bronze copies: duplicates and cancelled orders are still counted
-- (fixed in silver, L05). No delivery country: it needs joins on the shipping
-- tables, which belong to the L05 gold model.
--
-- A view's partitions must have the same granularity as its base table's (MONTH).
--
-- Run: bq query --use_legacy_sql=false --maximum_bytes_billed=104857600 < warehouse/04_materialised_views.sql

-- One row per product per day: the grain the ML team asked for.
CREATE MATERIALIZED VIEW `data-engineering-i1.g08_warehouse.daily_demand`
PARTITION BY DATE_TRUNC(order_date, MONTH)
CLUSTER BY p_id AS
SELECT
  order_date,
  p_id,
  SUM(qty) AS units_sold,
  SUM(qty * price_at_purchase) AS revenue,
  COUNT(*) AS order_lines
FROM `data-engineering-i1.g08_warehouse.order_items_month`
GROUP BY order_date, p_id;

-- One row per product per month: monthly reporting (query 2, revenue per month).
CREATE MATERIALIZED VIEW `data-engineering-i1.g08_warehouse.monthly_demand`
PARTITION BY DATE_TRUNC(month, MONTH)
CLUSTER BY p_id AS
SELECT
  DATE_TRUNC(order_date, MONTH) AS month,
  p_id,
  SUM(qty) AS units_sold,
  SUM(qty * price_at_purchase) AS revenue,
  COUNT(*) AS order_lines
FROM `data-engineering-i1.g08_warehouse.order_items_month`
GROUP BY month, p_id;

-- BigQuery rewrites queries on order_items_month to read these views when it can
-- (smart tuning), so a "before" query on order_items_month is silently answered by
-- the view. For an honest before/after, the baseline is a clone of the same table,
-- which has no view built on it.
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.order_items_month_baseline`
CLONE `data-engineering-i1.g08_warehouse.order_items_month`;
