-- GRAIN: one product, in one delivery country, on one day.
-- The table the ML team forecasts from (docs/model/star-daily-demand.md).
--
-- Only days with a sale have a row: a product x country x day with no sale is
-- absent, not zero (42,858 products x 6 countries x 1,113 days would be 286
-- million rows, nearly all zero).
--
-- L09 optimisation (docs/costs.md, section 5): partitioned by month of
-- order_date and clustered on p_id, the layout L04 measured on order_items
-- (warehouse-tuning.md, rows 3 and 4). The ML team's daily read filters on one
-- day, so it now opens one monthly partition out of 38 instead of the table.
-- Monthly, not daily: daily partitions here would be ~1,100 tiny ones
-- (warehouse-tuning.md, row 6).

{{ config(
    partition_by={'field': 'order_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['p_id']
) }}

SELECT
p_id,
country,
order_date,
SUM(qty) AS units_sold,
SUM(line_revenue) AS revenue,
-- Not additive: one order holding two products counts in both rows.
COUNT(DISTINCT order_id) AS order_count
FROM {{ ref('fct_order_items') }}
GROUP BY p_id, country, order_date
