-- One row per review. Reads bronze.review only.
--
-- Fixes:
--   #4  blank review text: 14 empty strings and 110 single spaces. TRIM then
--       NULLIF turns all 124 into NULL, so "no text" is not a text of "".
--   #5  "no value" written as text: NA, N/A, None and the same in other cases
--       (Na, N/a, n/a, none). Set to NULL, case ignored: 36 titles, 24 texts
--       (20 and 13 with the dataset card's exact spellings).
--   #8  seller_product_flag is 'S' on all 111,322 rows: not selected.
-- Not selected: buyer_id (personal data, and no model needs who wrote a
-- review; L10); connector load metadata.

SELECT
    review_id,
    rating,
    CASE
        WHEN UPPER(TRIM(title)) IN ('NA', 'N/A', 'NONE', 'NULL') THEN NULL
        ELSE NULLIF(TRIM(title), '')
    END AS review_title,
    CASE
        WHEN UPPER(TRIM(r_desc)) IN ('NA', 'N/A', 'NONE', 'NULL') THEN NULL
        ELSE NULLIF(TRIM(r_desc), '')
    END AS review_text
FROM {{ source('bronze', 'review') }}
