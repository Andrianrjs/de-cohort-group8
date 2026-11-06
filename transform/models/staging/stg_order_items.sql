-- One row per product per order. Reads bronze.order_items only.
--
-- Fixes (data dictionary #14): rows written twice by the at-least-once
-- connector (ADR-0003). One row per (order_id, p_id) is kept, the latest
-- extraction. 0 duplicates on 2026-11-06.
--
-- Leaves alone, on purpose (#6): 30 lines at price_at_purchase 0.00, on 5
-- products priced under half a cent. They are real sales and their units are
-- demand; a warning test on the marts reports them on every build.
-- Not selected: connector load metadata.

SELECT
    order_id,
    p_id,
    qty,
    price_at_purchase
FROM {{ source('bronze', 'order_items') }}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY order_id, p_id
    ORDER BY _connector_extracted_at DESC
) = 1
