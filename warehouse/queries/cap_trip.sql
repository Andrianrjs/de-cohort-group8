-- L04 · Deliverable 7 · A careless query, on purpose: every column of four tables.
-- It would read about 109 MB, over the 100 MiB cap, so BigQuery must refuse it
-- before reading anything. Run with the default configuration (~/.bigqueryrc):
--   bq query < warehouse/queries/cap_trip.sql
SELECT *
FROM `data-engineering-i1.g08_warehouse.order_items_dated` AS oi
JOIN `data-engineering-i1.g08_warehouse.orders` AS o USING (order_id)
JOIN `data-engineering-i1.g08_warehouse.product_reviews` AS pr USING (p_id)
JOIN `data-engineering-i1.g08_warehouse.review` AS r USING (review_id)
