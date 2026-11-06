-- One row per saved address of a customer. Reads bronze.customer_shipping only.
--
-- Fixes (data dictionary #7): is_default is text, '0' or '1', on all 200,001
-- rows. Cast to an integer, so models filter with is_default = 1.
--
-- Leaves alone, on purpose (#10): c_id keeps its name. Treating c_id as the
-- orders' buyer_id is a decision about two tables, so it is written in the
-- intermediate model that joins them.
-- Not selected: connector load metadata.

SELECT
    address_id,
    c_id,
    CAST(is_default AS INT64) AS is_default
FROM {{ source('bronze', 'customer_shipping') }}
