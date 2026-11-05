-- Q3 · Marketing: units ever sold of products that at least one reviewer rated above four.
-- Each product is counted once (see the untuned version).
-- Tuned: sums monthly_demand (169,749 rows) instead of the 416,162 order lines.
-- No partition filter is possible: the question covers all history.
SELECT SUM(units_sold) AS units_sold
FROM `data-engineering-i1.g08_warehouse.monthly_demand`
WHERE p_id IN (
  SELECT pr.p_id
  FROM `data-engineering-i1.g08_warehouse.product_reviews` AS pr
  JOIN `data-engineering-i1.g08_warehouse.review` AS r USING (review_id)
  WHERE r.rating > 4
)
