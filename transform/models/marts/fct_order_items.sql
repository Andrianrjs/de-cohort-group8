-- GRAIN: one product in one real order.
--
-- line_revenue is computed once, here, so every model and report downstream
-- agrees on what revenue means.

SELECT
    i.order_id,
    i.p_id,
    i.qty,
    i.price_at_purchase,
    i.qty * i.price_at_purchase AS line_revenue,
    i.order_date,
    c.country
FROM {{ ref('int_order_items') }} AS i
-- LEFT, not inner: a line whose buyer has no address in the snapshot (78
-- orders on 2026-11-06) is still a sale. An inner join would drop that revenue
-- without anything failing; here country is NULL and a warning test reports it.
LEFT JOIN {{ ref('int_customer_country') }} AS c USING (buyer_id)
