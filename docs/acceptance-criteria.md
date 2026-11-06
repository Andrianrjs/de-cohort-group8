# Acceptance criteria

What must be true for the warehouse to be usable, and the test that checks each
one. The criteria come from the brief as this repository records it: the
context and layer guarantees in [`architecture.md`](architecture.md), flow 8 in
[`data-flows.md`](data-flows.md), and the star in
[`model/star-daily-demand.md`](model/star-daily-demand.md).

Every test below runs on each `dbt build` (from `transform/`, see its README),
except criterion 5: freshness runs with `dbt source freshness`. A **warning**
reports a known exception on every build without failing it. An **error**
stops the build, and nothing downstream of the failing model is built.

Last run, 2026-11-06: `dbt build` PASS=79 WARN=4 ERROR=0, 1 unit test included.

## Checked by a test

| # | Criterion | From | Test | Severity | Last result |
| --- | --- | --- | --- | --- | --- |
| 1 | Revenue is not double-counted: one row per product per order | architecture.md, Context: "one agreed revenue figure" | `dbt_utils.unique_combination_of_columns` on `(order_id, p_id)`, [`_marts.yml`](../transform/models/marts/_marts.yml) `fct_order_items` | error | pass |
| 2 | Twin orders are removed, and real orders are kept | architecture.md, Silver: "duplicate orders removed" | unit test `twin_orders_are_removed_and_real_orders_kept`, [`_intermediate.yml`](../transform/models/intermediate/_intermediate.yml): invented orders, one per case of the rule (twin the same day, twin 2 days later, same basket 7 days later, other basket, other buyer). Also `unique` on `int_orders_deduplicated.order_id` | error | pass. Changing the rule's 4 days to 10 makes it fail, as it should |
| 3 | Revenue is computed once, so every report agrees | architecture.md, Gold: "figures computed once, so every report agrees" | [`tests/assert_daily_demand_matches_order_items.sql`](../transform/tests/assert_daily_demand_matches_order_items.sql): the daily table's units and revenue equal the lines', to the cent | error | pass: 718,746 units, €20,310,238.46 in both |
| 4 | The ML team gets units sold per product, per country, per day | data-flows.md, flow 8 | `dbt_utils.unique_combination_of_columns` on `(p_id, country, order_date)`, [`_marts.yml`](../transform/models/marts/_marts.yml) `fct_daily_demand` | error | pass |
| 5 | Data is refreshed daily | architecture.md, Context: "refreshed daily" | `freshness` on every source, [`sources.yml`](../transform/models/sources.yml): warn after 26 h, error after 48 h for the five daily sources; 7 and 14 days for reviews. The reason for each threshold is next to it | warn / error | **error**, truthfully: the data is from 2026-11-03 and nothing is scheduled until the L07 DAG |
| 6 | Silver holds one row per business key | architecture.md, Silver: "one row per business key" | `unique` and `not_null` on every staging and intermediate key, [`_staging.yml`](../transform/models/staging/_staging.yml), [`_intermediate.yml`](../transform/models/intermediate/_intermediate.yml) | error | pass |
| 7 | Every order line has a product, and a day of the calendar | model/star-daily-demand.md | `relationships` from both facts to `dim_product.p_id` and `dim_date.date_day`, [`_marts.yml`](../transform/models/marts/_marts.yml) | error | pass |
| 8 | Every order line has a delivery country | model/star-daily-demand.md: "country means the delivery country" | `not_null` on `fct_order_items.country`, and `relationships` to `dim_country` | warn | **warn 131 lines, 78 orders**: buyers newer than the address snapshot. Kept as sales, country unknown (data dictionary #10) |
| 9 | Ratings are between 1 and 5 | marketing's "rated above four" (architecture.md, L04 section) | `accepted_values` [1, 2, 3, 4, 5] on `stg_review.rating`, [`_staging.yml`](../transform/models/staging/_staging.yml) | error | pass |
| 10 | Every product has a name | the dataset card's defects (data dictionary #3) | `not_null` on `product_name`, after the trim in `stg_product`, in [`_staging.yml`](../transform/models/staging/_staging.yml) and on `dim_product` | warn | **warn 6**: the source has 6 products with no name |
| 11 | Passwords, card data and addresses never reach silver or gold | architecture.md, Context: GDPR; Silver: "no secrets" | [`tests/assert_no_secret_or_address_columns.sql`](../transform/tests/assert_no_secret_or_address_columns.sql): no column of `g08_silver` or `g08_gold` has the name of one of those bronze columns | error | pass. Run on `g08_bronze`, the same query lists the 5 address columns of `shipping_details`, as it should |
| 12 | No order line sells at zero without anyone knowing | the dataset card's defects (data dictionary #6) | [`tests/assert_line_revenue_is_positive.sql`](../transform/tests/assert_line_revenue_is_positive.sql) | warn | **warn 15**: products priced under half a cent, real sales |

## Not checked by a test, and why

| # | Criterion | From | Why dbt cannot test it | What checks it instead |
| --- | --- | --- | --- | --- |
| 13 | Revenue comes "with history" | architecture.md, Context | dbt sees only what bronze still holds. Whether old files are kept is the bucket's lifecycle rule, outside the warehouse | `infra/lifecycle.json` (L02). Today silver holds every order from 2023-09-15 |
| 14 | Analysts get their figures "without slowing down checkout" | architecture.md, Context | It is a property of the architecture, not of the data: dbt reads the bucket's files, never the shop's database. No query result can show it | ADR-0001 and ADR-0003: the connector is the only reader of PostgreSQL |
| 15 | Access is granted per layer | architecture.md, Context | Who may read a dataset is IAM, not data. A dbt test runs with our own rights and cannot see anyone else's | `infra/iam.md`, and L10 |
| 16 | Cancelled and refunded orders are excluded | model/star-daily-demand.md, open questions | No table we ingest records a cancellation or a refund, so there is nothing to filter on and nothing to test | Nothing yet. If `payment.status` or `returns` is ingested, this becomes a filter in silver and a test |
