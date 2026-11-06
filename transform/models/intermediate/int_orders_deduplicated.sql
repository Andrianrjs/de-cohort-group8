-- One row per real order: stg_orders without the twin orders.
--
-- Fixes (data dictionary #1): every order of the history was recorded twice,
-- under two order_ids. A twin has the same buyer and the same lines as an
-- earlier order, placed 0 to 4 days after it. The earlier one is kept (on the
-- same day, the smaller order_id).
--
-- The rule reads the lines (stg_order_items), which is why it is here and not
-- in stg_orders. Measured on 2026-11-06: it removes 111,326 of 226,725
-- orders, the 111,322 twins plus 4 genuine repeat purchases (same buyer, same
-- basket, within 4 days), which no rule on this data can tell from a twin.
--
-- Written with a window, not a self-join, so bronze is read once: the
-- self-join read it twice and fct_order_items went over the 100 MiB cap.

WITH baskets AS (
    -- An order's basket as one string, e.g. "P12x2,P7x1".
    SELECT
        order_id,
        STRING_AGG(CONCAT(p_id, 'x', CAST(qty AS STRING)), ',' ORDER BY p_id) AS basket
    FROM {{ ref('stg_order_items') }}
    GROUP BY order_id
),

orders AS (
    SELECT
        o.*,
        -- The previous order by the same buyer with the same basket.
        LAG(o.order_date) OVER (
            PARTITION BY o.buyer_id, b.basket
            ORDER BY o.order_date, o.order_id
        ) AS previous_same_basket_date
    FROM {{ ref('stg_orders') }} AS o
    LEFT JOIN baskets AS b USING (order_id)
)

SELECT
    order_id,
    buyer_id,
    payment_id,
    discount_id,
    order_date
FROM orders
WHERE previous_same_basket_date IS NULL
   OR DATE_DIFF(order_date, previous_same_basket_date, DAY) > 4
