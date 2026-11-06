# Data dictionary (v1, bronze)

Bronze landed on 2026-10-31 at `gs://data-engineering-i1-g08/bronze/legacy_csv/<table>/`,
from the legacy CSV export, by `scripts/csv_to_parquet.py`.

- **Type.** Every column is stored as `string` in bronze: `p_id`, phone numbers and
  zip codes carry leading zeros. Types are assigned in silver.
- **`year`, `month`.** Added by the script on `orders` (from `order_date`), `payment`
  (from `created_at`) and `subscription` (from `start_date`). They are partition
  keys, not source columns.
- **Removed at landing.** The unnamed pandas index column, and `customer.pwd`,
  `payment_details.card_no`, `payment_details.cvv`, which are never written
  (see ADR-0002).
- **Personal data.** `yes`: identifies a person directly. `pseudonymous`: an ID
  that links back to a person, still personal data under the GDPR.
  `free text` / `possibly`: may contain personal data depending on content.
- **Meanings** are read from column names; check them against the company repo
  before relying on them. Rows marked *to confirm* are guesses.

## Tables

| Table | Rows | Partitioned by |
| --- | --- | --- |
| buyer | 100,000 | — |
| carrier | 4 | — |
| cart | **0** | — |
| cart_items | **0** | — |
| category | 2 | — |
| customer | 130,766 | — |
| customer_payment | 100,000 | — |
| customer_shipping | 200,001 | — |
| daily_deals | **0** | — |
| discount | **0** | — |
| order_items | 408,560 | — |
| orders | 222,644 | `year`, `month` of `order_date` |
| payment | 222,644 | `year`, `month` of `created_at` |
| payment_details | 100,000 | — |
| product | 42,858 | — |
| product_images | 186,837 | — |
| product_reviews | 111,322 | — |
| returns | **0** | — |
| review | 111,322 | — |
| review_images | 119,382 | — |
| seller | 30,766 | — |
| seller_products | 46,593 | — |
| seller_reviews | 111,322 | — |
| shipment | 408,560 | — |
| shipping_details | 200,001 | — |
| subscription | 50,091 | `year`, `month` of `start_date` |
| wishlist_item | 24,810 | — |

## Columns

| Table | Column | Meaning | Personal data |
| --- | --- | --- | --- |
| buyer | buyer_id | Buyer account identifier | pseudonymous |
| carrier | carrier_id | Carrier identifier | no |
| carrier | carrier_name | Carrier name | no |
| cart | cart_id | Cart identifier | no |
| cart | buyer_id | Buyer who owns the cart | pseudonymous |
| cart | total_qty | Number of items in the cart | no |
| cart | total_price | Cart total | no |
| cart_items | cart_id | Cart the line belongs to | no |
| cart_items | p_id | Product | no |
| cart_items | qty | Quantity | no |
| category | category_id | Category identifier | no |
| category | name | Category name | no |
| category | c_desc | Category description | no |
| customer | c_id | Customer identifier | pseudonymous |
| customer | fname | First name | **yes** |
| customer | lname | Last name | **yes** |
| customer | phone | Phone number | **yes** |
| customer | email | Email address | **yes** |
| customer_payment | payment_id | Saved payment method | pseudonymous |
| customer_payment | c_id | Customer who owns it | pseudonymous |
| customer_payment | is_default | Default payment method flag | no |
| customer_shipping | address_id | Saved delivery address | pseudonymous |
| customer_shipping | c_id | Customer who owns it | pseudonymous |
| customer_shipping | is_default | Default address flag | no |
| daily_deals | p_id | Product on deal | no |
| daily_deals | deal_date | Day of the deal | no |
| daily_deals | discount | Discount applied | no |
| discount | discount_id | Discount identifier | no |
| discount | discount_name | Discount name | no |
| discount | d_desc | Discount description | no |
| discount | discount_amt | Discount amount | no |
| order_items | order_id | Order the line belongs to | no |
| order_items | p_id | Product | no |
| order_items | qty | Quantity ordered | no |
| order_items | price_at_purchase | Unit price when ordered | no |
| orders | order_id | Order identifier | no |
| orders | buyer_id | Buyer who placed the order | pseudonymous |
| orders | discount_id | Discount applied | no |
| orders | payment_id | Payment method used | pseudonymous |
| orders | order_date | Date of the order | no |
| payment | transaction_id | Payment transaction identifier | no |
| payment | order_id | Order paid | no |
| payment | payment_id | Payment method used | pseudonymous |
| payment | amount | Amount charged | no |
| payment | method | Payment method type | no |
| payment | status | Transaction status | no |
| payment | created_at | Transaction timestamp | no |
| payment_details | payment_id | Saved payment method | pseudonymous |
| payment_details | expiry_date | Card expiry date | **yes** (card data) |
| payment_details | billing_address | Billing address | **yes** |
| product | p_id | Product identifier | no |
| product | p_name | Product name | no |
| product | p_desc | Product description | no |
| product | price | Current price | no |
| product | qty | Stock quantity | no |
| product | category_id | Category | no |
| product_images | p_id | Product | no |
| product_images | p_image | Link to a product image | no |
| product_reviews | p_id | Product reviewed | no |
| product_reviews | review_id | Review | no |
| returns | return_id | Return identifier | no |
| returns | buyer_id | Buyer who returned | pseudonymous |
| returns | p_id | Product returned | no |
| returns | order_id | Order returned from | no |
| review | review_id | Review identifier | no |
| review | buyer_id | Buyer who wrote it | pseudonymous |
| review | r_desc | Review text | free text |
| review | title | Review title | free text |
| review | rating | Rating | no |
| review | seller_product_flag | Constant: `S` on all 111,322 rows (company database, 2026-11-01). Carries no information; meaning unknown | no |
| review_images | review_id | Review | no |
| review_images | review_img | Link to a photo uploaded by the reviewer | possibly |
| seller | seller_id | Seller identifier | no |
| seller | seller_type | Seller type | no |
| seller | seller_name | Seller name | possibly (if the seller is a person) |
| seller_products | seller_id | Seller | no |
| seller_products | p_id | Product sold | no |
| seller_reviews | seller_id | Seller reviewed | no |
| seller_reviews | review_id | Review | no |
| shipment | shipping_id | Shipment identifier, unique per row (409,826 of 409,826, company database, 2026-11-01). Not a link to `shipping_details.address_id`: both are counters starting at 1, so all 200,001 address ids also appear here by coincidence. Do not join on it | no |
| shipment | order_id | Order shipped | no |
| shipment | p_id | Product shipped | no |
| shipment | carrier_id | Carrier | no |
| shipment | shipment_type | Shipment type | no |
| shipment | status | Shipment status | no |
| shipment | est_delivery_date | Estimated delivery date | no |
| shipment | actual_delivery_date | Actual delivery date | no |
| shipping_details | address_id | Address identifier | pseudonymous |
| shipping_details | street_address | Street address | **yes** |
| shipping_details | city | City | **yes** (part of an address) |
| shipping_details | state | State or region | **yes** (part of an address) |
| shipping_details | zip | Postal code | **yes** (part of an address) |
| shipping_details | country | Country | no on its own |
| shipping_details | phone | Phone number | **yes** |
| subscription | subscription_id | Subscription identifier | no |
| subscription | c_id | Subscribed customer | pseudonymous |
| subscription | start_date | Start date | no |
| subscription | end_date | End date | no |
| wishlist_item | product_id | Product; *to confirm*: named `product_id`, not `p_id` | no |
| wishlist_item | buyer_id | Buyer | pseudonymous |

## Found while landing

- **Five tables are empty:** `cart`, `cart_items`, `daily_deals`, `discount`,
  `returns`. `orders.discount_id` therefore points at a table with no rows.
- **Two person identifiers:** `customer.c_id` (130,766 rows) and `buyer.buyer_id`
  (100,000 rows). Nothing in bronze says how they relate; silver has to decide.
- **Inconsistent naming:** products are `p_id` everywhere except
  `wishlist_item.product_id`.

## Defects, and where silver handles them (L05)

Measured on 2026-11-06 in `g08_bronze` (connector snapshot
`20261103T170624Z`, orders up to id 226,725). Sources: the company's dataset card
(`albert-marketplace/docs/dataset-card.md`, "Deliberate defects"), the list above,
and our own queries. Each defect is fixed in exactly one model of
`transform/models/`, or left alone with the reason given. The model's header
comment repeats the figure.

| # | Defect | Measured | Handled in |
| --- | --- | --- | --- |
| 1 | Every order of the history has a twin: another `order_id`, same buyer, same lines, 0 to 4 days later | 111,322 pairs (order *i* and *i* + 111,322); the 4,081 orders above 222,644 have none | Left alone in `stg_orders`: finding a twin needs `order_items`, and staging reads one table. Removed in `intermediate/int_orders_deduplicated`: same buyer, same products and quantities, placed 0 to 4 days after another order; the earliest is kept. Removes all 111,322, plus 4 genuine repeat purchases |
| 2 | `product.price` has up to 20 decimals; BigQuery could not read the column at all | 35,205 of 42,858 prices have more than 2 decimals | Read as `BIGNUMERIC` (`warehouse/01_external_tables.sql`), rounded to cents in `stg_product` |
| 3 | Empty product name | 6 products | `stg_product`: `NULLIF(TRIM(p_name), '')` |
| 4 | Empty or blank review text | 14 empty, 110 single spaces | `stg_review`: `NULLIF(TRIM(r_desc), '')` |
| 5 | "No value" written as text (`NA`, `N/A`, `None`, and other cases of them) | 36 titles, 24 texts (20 and 13 with the dataset card's exact spellings) | `stg_review`: set to NULL, case ignored |
| 6 | Order lines at 0.00: products priced under half a cent | 30 lines, 5 products, 30 orders | Left alone: they are real sales, and their units count for demand. A warning test on the marts reports them on every build |
| 7 | `customer_shipping.is_default` is text, `'0'` or `'1'` | all 200,001 rows; 100,000 defaults, one per customer | `stg_customer_shipping`: cast to integer |
| 8 | `review.seller_product_flag` is `S` on every row | 111,322 rows | Not selected in `stg_review` |
| 9 | `discount` is empty, so `orders.discount_id` points nowhere | `discount_id` is NULL on all 226,725 orders | Kept as it is in `stg_orders`; no model reads discounts. The empty tables are not declared in `sources.yml` |
| 10 | Two person identifiers: `customer_shipping.c_id`, `orders.buyer_id` | 100,077 buyers in orders; 77 of them (78 orders) have no address in the snapshot | Left alone in staging. "`c_id` is `buyer_id`" is written in the intermediate model that joins them |
| 11 | `wishlist_item.product_id` instead of `p_id` | | Left alone: no model reads the wishlist |
| 12 | A snapshot is complete only with its `_SUCCESS` file | | Left alone: the L04 external tables point at one complete snapshot |
| 13 | `orders` exists three times in bronze | | `sources.yml` reads only the connector copy |
| 14 | The connector is at-least-once: a crashed run can write a row twice (ADR-0003) | 0 duplicate keys today | `stg_orders` and `stg_order_items` keep one row per key, the latest extraction |
| 15 | Pandas index column `Unnamed: 0` | Not in the connector's files: it reads PostgreSQL, not the CSVs | Nothing to do. It was removed at landing for the L02 CSVs |
| 16 | Personal data next to columns we need | | Not selected: `shipping_details` keeps `address_id` and `country` only; `review.buyer_id` is dropped. Passwords and card numbers are in tables no model reads (L10) |


## Clickstream (L03)

Source: Kafka topic `clickstream`, written by `ingestion/consume_clickstream.py`
to `bronze/clickstream/dt=<event_time day>/`. Validated against
`ingestion/clickstream.schema.json` (schema_version 1).

| Field | Type | Meaning | Personal data |
| --- | --- | --- | --- |
| schema_version | integer | Version of the event schema; selects the validator | no |
| event_id | string (UUID) | Unique id of the event; the deduplication key in silver | no |
| event_type | string | `product_viewed`, `added_to_cart` or `order_placed` | no |
| event_time | string (ISO 8601, UTC) | When it happened, on the shop's simulated clock; the partition key | no |
| emitted_at | string (ISO 8601, UTC) | When the storefront sent it (real clock; 45 days after event_time in our sample) | no |
| session_id | string (UUID) | One browsing session | **pseudonymous**: it links all of one person's events in a session |
| buyer_id | string | The buyer, same identifier as in `orders` | **pseudonymous**: it joins to the buyer's name, email and address in the source |
| p_id | string | Product viewed, added or ordered | no |
| price | number | Price shown, when the event carries one | no |
| qty | integer | Quantity, when the event carries one | no |

Added by the consumer:

| Field | Type | Meaning | Personal data |
| --- | --- | --- | --- |
| kafka_partition | integer | Kafka partition the event was read from | no |
| kafka_offset | integer | Its position in that partition | no |
| payload | string (JSON) | The full message as received, so new fields are never lost | **pseudonymous** (contains buyer_id and session_id) |

Dead letter queue, `bronze/_dlq/clickstream/dt=<day rejected>/`:

| Field | Type | Meaning | Personal data |
| --- | --- | --- | --- |
| raw | string | The rejected message, unchanged | **possibly**: a malformed event can contain anything |
| reason | string | Why validation failed | no |
| rejected_at | string (ISO 8601, UTC) | When it was rejected | no |
| kafka_partition, kafka_offset | integer | Where it was in the topic | no |

## Bronze does not have one shape

Which path wrote a table decides which extra columns it has:

| Path | Prefix | Extra columns | Types |
| --- | --- | --- | --- |
| L02 manual CSV landing | `bronze/<table>/` | none | every column is text |
| Hand-written extractor (`orders`) | `bronze/postgres/orders/ingested_date=<run day>/` | none | types from PostgreSQL |
| Kafka consumer | `bronze/clickstream/` | `kafka_partition`, `kafka_offset`, `payload` | as above |
| Hand-built connector (`extract_tables.py`, 9 tables) | `bronze/connector/<table>/ingested_date=<run day>/` for `orders` and `order_items`; `bronze/connector/<table>/snapshot=<UTC time>/` for the 7 others | `_connector_raw_id` (random UUID per row), `_connector_extracted_at` (start of the run) | types from PostgreSQL |

We did not run Airbyte (ADR-0003), so no table has the `_airbyte_*` columns; the connector writes its own two instead.

A connector snapshot is complete only once its `_SUCCESS` file exists: silver must ignore any `snapshot=` folder without one.

`orders` now exists three times in bronze: as text in the L02 landing, and typed in both `bronze/postgres/orders/` and `bronze/connector/orders/`. Silver must pick one or reconcile them.