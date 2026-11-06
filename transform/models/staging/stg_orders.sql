-- One row per order, as the shop recorded it. Reads bronze.orders only.
--
-- Fixes (data dictionary #14): rows written twice by the at-least-once
-- connector (ADR-0003). One row per order_id is kept, the latest extraction.
-- 0 duplicate order_id on 2026-11-06; the guard is for the next crashed run.
--
-- Leaves alone, on purpose:
--   #1  the 111,322 twin orders. A twin has its own order_id, so only its
--       lines (order_items) give it away, and staging reads one table.
--       intermediate/int_orders_deduplicated removes them.
--   #9  discount_id, NULL on all 226,725 rows (the discount table is empty).
--       Kept so the column is there the day discounts exist.
-- Not selected: _connector_raw_id (random per row), _connector_extracted_at,
-- ingested_date (load metadata, used above and in sources.yml freshness).

SELECT
    order_id,
    buyer_id,
    payment_id,
    discount_id,
    order_date
FROM {{ source('bronze', 'orders') }}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY order_id
    ORDER BY _connector_extracted_at DESC
) = 1
