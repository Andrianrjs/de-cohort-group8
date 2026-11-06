-- One row per reviewed product: how many reviews, and how they rate it.
--
-- Fan-out rule: a product has many reviews and none of them is THE review.
-- Joining reviews to products would repeat each product once per review, so
-- reviews are aggregated to one row per product first, here, and that is what
-- dim_product joins.

SELECT
    pr.p_id,
    COUNT(*)                  AS n_reviews,
    ROUND(AVG(r.rating), 3)   AS avg_rating,
    COUNTIF(r.rating > 4) > 0 AS has_rating_above_four
FROM {{ ref('stg_product_reviews') }} AS pr
JOIN {{ ref('stg_review') }} AS r USING (review_id)
GROUP BY pr.p_id
