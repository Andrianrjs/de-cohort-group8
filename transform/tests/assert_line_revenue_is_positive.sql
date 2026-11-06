-- Order lines that earn nothing. Data dictionary #6: 5 products are priced
-- under half a cent, so their lines are 0.00 once rounded. They are real sales
-- and stay in the facts; this warning reports them on every build, so a new
-- product priced at zero would show up here too.
{{ config(severity='warn') }}

SELECT order_id, p_id, qty, price_at_purchase, line_revenue
FROM {{ ref('fct_order_items') }}
WHERE line_revenue <= 0
