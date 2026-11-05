-- Q3 · Marketing: units ever sold of products that at least one reviewer rated above four.
-- Each product is counted once: the rated products are found first (IN), never joined
-- line by line to their reviews, which would count a line once per qualifying review.
-- Untuned: plain copies.
SELECT SUM(qty) AS units_sold
FROM `data-engineering-i1.g08_warehouse.order_items`
WHERE p_id IN (
  SELECT pr.p_id
  FROM `data-engineering-i1.g08_warehouse.product_reviews` AS pr
  JOIN `data-engineering-i1.g08_warehouse.review` AS r USING (review_id)
  WHERE r.rating > 4
)
