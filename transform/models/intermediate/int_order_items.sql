-- One row per product per real order, dated by its order.
--
-- order_items records no date and no buyer: both come from the order. The
-- inner join also drops the lines of twin orders, since int_orders_deduplicated
-- no longer has them. One line has exactly one order, so the grain
-- (order_id, p_id) is unchanged.

SELECT
    i.order_id,
    i.p_id,
    i.qty,
    i.price_at_purchase,
    o.order_date,
    o.buyer_id
FROM {{ ref('stg_order_items') }} AS i
JOIN {{ ref('int_orders_deduplicated') }} AS o USING (order_id)
