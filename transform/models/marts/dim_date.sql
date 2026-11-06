-- One row per calendar day, from the first to the last order day. The range is
-- recomputed on every build, so it grows with the orders and every sale day
-- has its row.

WITH bounds AS (
    SELECT MIN(order_date) AS first_day, MAX(order_date) AS last_day
    FROM {{ ref('int_order_items') }}
)

SELECT
    date_day,
    EXTRACT(YEAR FROM date_day)            AS year,
    EXTRACT(QUARTER FROM date_day)         AS quarter,
    EXTRACT(MONTH FROM date_day)           AS month,
    EXTRACT(ISOWEEK FROM date_day)         AS iso_week,
    -- 1 = Monday ... 7 = Sunday (ISO). BigQuery's DAYOFWEEK starts on Sunday.
    MOD(EXTRACT(DAYOFWEEK FROM date_day) + 5, 7) + 1 AS day_of_week,
    FORMAT_DATE('%A', date_day)            AS day_name,
    EXTRACT(DAYOFWEEK FROM date_day) IN (1, 7) AS is_weekend
FROM bounds,
    UNNEST(GENERATE_DATE_ARRAY(first_day, last_day)) AS date_day
