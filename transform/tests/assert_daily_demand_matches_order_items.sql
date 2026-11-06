-- Acceptance criterion 3: revenue is computed once, so every report agrees.
-- fct_daily_demand is only fct_order_items added up per product, country and
-- day: its totals must equal the lines' totals, to the cent. A row here means
-- the aggregation lost or repeated lines.

WITH lines AS (
    SELECT SUM(qty) AS units, SUM(line_revenue) AS revenue
    FROM {{ ref('fct_order_items') }}
),

daily AS (
    SELECT SUM(units_sold) AS units, SUM(revenue) AS revenue
    FROM {{ ref('fct_daily_demand') }}
)

SELECT
    lines.units   AS line_units,
    daily.units   AS daily_units,
    lines.revenue AS line_revenue,
    daily.revenue AS daily_revenue
FROM lines CROSS JOIN daily
WHERE lines.units != daily.units
   OR lines.revenue != daily.revenue
