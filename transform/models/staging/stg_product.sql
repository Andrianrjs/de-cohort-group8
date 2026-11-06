-- One row per product. Reads bronze.product only.
--
-- Fixes:
--   #2  price carries up to 20 decimals (35,205 of 42,858 prices have more
--       than 2). Rounded to cents, once, here. Bronze reads it as BIGNUMERIC
--       (warehouse/01_external_tables.sql); cents fit back in NUMERIC.
--       5 products round to 0.00 (#6, left alone in stg_order_items).
--   #3  6 products have an empty name. TRIM then NULLIF turns them into NULL,
--       so a not_null test can see them.
-- Not selected: p_desc and qty (stock), which no model reads; connector
-- load metadata.

SELECT
    p_id,
    NULLIF(TRIM(p_name), '')         AS product_name,
    category_id,
    CAST(ROUND(price, 2) AS NUMERIC) AS price
FROM {{ source('bronze', 'product') }}
