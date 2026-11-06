-- One row per delivery country (6 on 2026-11-06), with its customer count.

SELECT
    country,
    COUNT(*) AS n_customers
FROM {{ ref('int_customer_country') }}
GROUP BY country
