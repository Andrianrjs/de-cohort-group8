-- One row per customer: the country of their default delivery address.
--
-- Fan-out rule: a customer has several addresses (200,001 for 100,000
-- customers), so joining orders to addresses would repeat order lines. Exactly
-- one address per customer has is_default = 1, and only that one is kept. The
-- uniqueness test on buyer_id holds the rule.
--
-- Data dictionary #10: customer_shipping calls the customer c_id, orders call
-- them buyer_id. They are the same identifier: all but 77 of the 100,077
-- buyers in orders are a c_id here (the 77 are newer than the address
-- snapshot). The column is renamed here, where the two are joined.

SELECT
    cs.c_id AS buyer_id,
    sd.country
FROM {{ ref('stg_customer_shipping') }} AS cs
JOIN {{ ref('stg_shipping_details') }} AS sd USING (address_id)
WHERE cs.is_default = 1
