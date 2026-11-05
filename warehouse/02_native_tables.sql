-- L04 · Deliverable 1 · Native tables: the working set (dataset g08_warehouse).
-- These four tables are copied into BigQuery storage because every L04 query
-- filters or joins them; only native tables can be partitioned and clustered.
-- They are plain copies of bronze: no partitioning, no clustering, no cleaning.
-- They are the "before" side of the tuning table (deliverable 2).
--
-- Run: bq query --use_legacy_sql=false --maximum_bytes_billed=104857600 < warehouse/02_native_tables.sql

CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.orders` AS
SELECT * FROM `data-engineering-i1.g08_bronze.orders_external`;

CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.order_items` AS
SELECT * FROM `data-engineering-i1.g08_bronze.order_items_external`;

CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.review` AS
SELECT * FROM `data-engineering-i1.g08_bronze.review_external`;

CREATE OR REPLACE TABLE `data-engineering-i1.g08_warehouse.product_reviews` AS
SELECT * FROM `data-engineering-i1.g08_bronze.product_reviews_external`;
