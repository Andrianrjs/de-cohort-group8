-- L04 · Deliverable 1 · External tables over bronze (dataset g08_bronze).
-- Nothing is copied: each table points at the connector's files in the bucket.
--
-- Incremental streams (orders, order_items): every ingested_date=... folder is
-- read, because each run appends only the new rows. ingested_date is exposed as
-- a column (hive partitioning) so we can see when each row landed.
--
-- Full-refresh streams: each run writes a complete snapshot. A table points at
-- ONE snapshot only (the latest closed by _SUCCESS), otherwise every row would be
-- read once per snapshot. When the connector runs again, update the snapshot id.
-- Latest snapshot on 2026-11-05: snapshot=20261103T170624Z.
--
-- customer and payment_details are not exposed: personal data, no L04 query needs them.
-- shipping_details IS exposed although it holds personal data (street_address, phone,
-- zip, city, state): L05 needs its country column. L10 must restrict access to it.
--
-- Run: bq query --use_legacy_sql=false --maximum_bytes_billed=104857600 < warehouse/01_external_tables.sql

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.orders_external`
WITH PARTITION COLUMNS
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/orders/*'],
  hive_partition_uri_prefix = 'gs://data-engineering-i1-g08/bronze/connector/orders'
);

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.order_items_external`
WITH PARTITION COLUMNS
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/order_items/*'],
  hive_partition_uri_prefix = 'gs://data-engineering-i1-g08/bronze/connector/order_items'
);

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.review_external`
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/review/snapshot=20261103T170624Z/*.parquet']
);

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.product_reviews_external`
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/product_reviews/snapshot=20261103T170624Z/*.parquet']
);

-- product.price is a Parquet decimal with scale 20 (up to 20 digits after the
-- point). NUMERIC holds 9 at most, so without decimal_target_types any query
-- reading price fails ("Value will lose precision after scaling down to NUMERIC
-- type"). BigQuery now picks NUMERIC where it fits and BIGNUMERIC otherwise; the
-- files are unchanged. Rounding to cents is silver's job (stg_product, L05).
CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.product_external`
OPTIONS (
  format = 'PARQUET',
  decimal_target_types = ['NUMERIC', 'BIGNUMERIC'],
  uris = ['gs://data-engineering-i1-g08/bronze/connector/product/snapshot=20261103T170624Z/*.parquet']
);

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.customer_shipping_external`
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/customer_shipping/snapshot=20261103T170624Z/*.parquet']
);

CREATE OR REPLACE EXTERNAL TABLE `data-engineering-i1.g08_bronze.shipping_details_external`
OPTIONS (
  format = 'PARQUET',
  uris = ['gs://data-engineering-i1-g08/bronze/connector/shipping_details/snapshot=20261103T170624Z/*.parquet']
);
