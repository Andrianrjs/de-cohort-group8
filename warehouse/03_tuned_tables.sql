-- L04 · Deliverable 2 · Tuned copies of the working set (dataset g08_warehouse).
-- The plain tables from 02_native_tables.sql stay as the "before" side.
-- Measured in docs/warehouse-tuning.md, section 2, with warehouse/measure_tuning.sh.
--
-- Run: bq query --use_legacy_sql=false --maximum_bytes_billed=104857600 < warehouse/03_tuned_tables.sql

-- orders: one partition per month of order_date (37 months).
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.orders_month`
PARTITION BY DATE_TRUNC(order_date, MONTH) AS
SELECT * FROM `data-engineering-i1.g08_warehouse.orders`;

-- order_items has no date of its own: order_date comes from orders.
-- order_items_dated is the untuned baseline (same rows, a date, no layout).
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.order_items_dated` AS
SELECT oi.*, o.order_date
FROM `data-engineering-i1.g08_warehouse.order_items` AS oi
JOIN `data-engineering-i1.g08_warehouse.orders` AS o USING (order_id);

-- Monthly partitions, sorted by product inside each partition.
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.order_items_month`
PARTITION BY DATE_TRUNC(order_date, MONTH)
CLUSTER BY p_id AS
SELECT * FROM `data-engineering-i1.g08_warehouse.order_items_dated`;

-- Daily partitions: kept to show that a finer grain buys nothing here.
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.order_items_day`
PARTITION BY order_date
CLUSTER BY p_id AS
SELECT * FROM `data-engineering-i1.g08_warehouse.order_items_dated`;

-- review: sorted by rating (questions about ratings filter on it).
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.review_by_rating`
CLUSTER BY rating AS
SELECT * FROM `data-engineering-i1.g08_warehouse.review`;

-- product_reviews: sorted by product.
CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.product_reviews_by_product`
CLUSTER BY p_id AS
SELECT * FROM `data-engineering-i1.g08_warehouse.product_reviews`;
