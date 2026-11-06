-- GRAIN: one product, in one delivery country, on one day.
-- The table the ML team forecasts from (docs/model/star-daily-demand.md).
--
-- Only days with a sale have a row: a product x country x day with no sale is
-- absent, not zero (42,858 products x 6 countries x 1,113 days would be 286
-- million rows, nearly all zero).

SELECT
    p_id,
    country,
    order_date,
    SUM(qty)                 AS units_sold,
    SUM(line_revenue)        AS revenue,
    -- Not additive: one order holding two products counts in both rows.
    COUNT(DISTINCT order_id) AS order_count
FROM {{ ref('fct_order_items') }}
GROUP BY p_id, country, order_date
