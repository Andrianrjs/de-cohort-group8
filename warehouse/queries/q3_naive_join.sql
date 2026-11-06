-- Q3, written the obvious way (lesson 5, slide 4): WRONG on purpose.
-- A product with eight qualifying reviews has each order line counted eight times.
SELECT SUM(i.qty) AS units_sold
FROM `data-engineering-i1.g08_warehouse.order_items` AS i
JOIN `data-engineering-i1.g08_warehouse.product_reviews` AS pr USING (p_id)
JOIN `data-engineering-i1.g08_warehouse.review` AS r USING (review_id)
WHERE r.rating > 4
