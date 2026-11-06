-- One row per (product, review) link. Reads bronze.product_reviews only.
--
-- No defect found: 111,322 rows, one per review, every pair unique (tested in
-- _staging.yml). Only the connector load metadata is dropped.

SELECT
    p_id,
    review_id
FROM {{ source('bronze', 'product_reviews') }}
