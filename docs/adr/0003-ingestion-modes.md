# ADR-0003: Ingestion mode for each source

- Status: accepted
- Date: 2026-11-01
- **Author:** Rajesy Ny Andrian Raveloarimanga
- **Lesson:** L03
- Updated: 2026-11-03 (connector built and measured)

## Context

Bronze was filled by hand in L02. Three sources must now land without a person
in the loop: the shop's PostgreSQL (27 tables, 7 needed for L04 and L05), one
table we extract ourselves, and the storefront's Kafka topic `clickstream`.

## Decision

| Source | Mode | Tool | Delivery guarantee |
| --- | --- | --- | --- |
| PostgreSQL `orders` | Batch, incremental, keyset cursor `(order_date, order_id)` | connector: `ingestion/extract_tables.py` | at-least-once |
| PostgreSQL `order_items` | Batch, incremental, cursor `(order_date, order_id, p_id)` through a join on `orders` | connector | at-least-once |
| PostgreSQL `review`, `product_reviews`, `product`, `customer_shipping`, `shipping_details`, `customer`, `payment_details` | Batch, full refresh (one complete snapshot per run, closed by `_SUCCESS`) | connector | each snapshot complete or marked incomplete |
| PostgreSQL `orders` | Batch, incremental, keyset cursor `(order_date, order_id)` | `ingestion/extract_orders.py`, psycopg 3 and pyarrow, plain SQL | at-least-once |
| Kafka `clickstream` | Streaming, partitioned by `event_time` | `ingestion/consume_clickstream.py`, confluent-kafka | at-least-once |

The connector is a script, psycopg 3 and pyarrow, configured by
`ingestion/connector_streams.json`: one entry per table, with its mode, its
cursor and an explicit column list. It carries 9 tables: the 7 needed, plus
`customer` and `payment_details`, where the exclusion of `pwd`, `card_no`
and `cvv` can be checked.

## Options considered

- **Airbyte for the 7 tables, replaced by a script.** Our laptops cannot run
  it; route agreed with the teacher. The script does what we needed from
  Airbyte: incremental cursors, full refresh, column selection, retry, and two
  lineage columns (`_connector_raw_id`, `_connector_extracted_at`).
- **CDC for `orders`, rejected for now.** It is the only mode that sees
  updates and deletes, so cancelled orders would leave bronze. Rejected
  because it needs Airbyte or Debezium and a replication slot someone must
  monitor and drop. Revisit as soon as finance reconciles revenue against
  bronze.
- **`order_date` alone as the cursor, rejected.** Many orders share a date
  (the new ones all had 2026-09-16), so `> order_date` would skip rows of the
  last day. The pair `(order_date, order_id)` is unique and ordered.
- **`order_id` alone as the cursor for `order_items`, rejected.** The table
  has no date column, and `order_id` does not grow with time: the connector's
  run 1 passed `order_id` 209,158 on 2024-05-08 and 36,268 on 2026-05-17. A
  cursor on `order_id` would skip every older id inserted later. We join on
  `orders` and reuse the cursor already measured.
- **Incremental for the 7 description tables, rejected.** They are small (at
  most 200,001 rows) and a full snapshot is the only batch mode that sees
  changes and deletes, e.g. a price change on `product`.
- **Partitioning clickstream by `emitted_at`, rejected.** In the real topic the
  two timestamps are 45 days apart (`event_time` 2026-09-16, `emitted_at`
  2026-10-31): the load generator runs on a simulated clock. By `emitted_at`,
  clickstream would not line up with `orders`, which ADR-0002 partitions by
  business date.

## Evidence

Measured on 2026-11-01 against the local company stack:

- extractor: first run 223,132 rows in 5 batches of at most 50,000; second
  run 3 rows only (no re-read); database stopped mid-run: 3 failed attempts
  (1 s, 2 s, 4 s), then 5 rows.
- consumer: 2,928 events accepted, 0 rejected; 2 broken events sent on
  purpose, both in `bronze/_dlq/`, flow not stopped.

Measured on 2026-11-03:

- connector dry run (`ingestion/connector-check.txt`): every listed column
  exists in the source, no column is left unlisted, `pwd`, `card_no` and `cvv`
  exist and are excluded, both cursors are unique.
- connector run 1: `orders` 226,724 rows, `order_items` 416,161 rows;
  snapshots `review` 111,322, `product_reviews` 111,322, `product` 42,858,
  `customer_shipping` 200,001, `shipping_details` 200,001, `customer` 130,995,
  `payment_details` 100,000.
- connector run 2: `orders` 1 row and `order_items` 1 row, both the order
  `226725` inserted by the load generator between the runs (run 1 had stopped
  at `226724`): no re-read. Snapshots read the same counts again.
- bucket: 9 prefixes under `bronze/connector/`, cursor files only for
  `orders` and `order_items`.
- Completeness check: counting rows up to the saved cursor `(2026-10-01, 226725)` in the source returns 226 725 orders and 416 162 order_items, exactly run 1 + run 2 (226 724 + 1, 416 161 + 1). No row missed, no row read twice. The source total was higher (226 739 / 416 183) only because the load generator kept inserting after run 2.

## Consequences

- Every incremental path can duplicate after a crash: silver deduplicates on
  `order_id`, `(order_id, p_id)` and `event_id` (L05).
- Updates and deletes in `orders` and `order_items` are invisible, and an
  order inserted with an older date is missed, with its items. Bronze revenue
  can be higher than the shop's own.
- `orders` lands twice in bronze, in `bronze/postgres/orders/` (extractor) and
  `bronze/connector/orders/` (connector). L04 and L05 must pick one; the data
  dictionary says which.
- Snapshots accumulate: each run adds a full copy of 7 tables. Silver reads
  only the latest one with `_SUCCESS`, and old ones need a retention rule.
- Bronze has two shapes: connector tables carry `_connector_raw_id` and
  `_connector_extracted_at`, the extractor's do not. The data dictionary says
  which table came from which path.
- What would force a change: a reconciliation gap (→ CDC), a schema change in
  `orders` (→ an explicit column list in the extractor too), a snapshot table
  growing past what a full read can afford (→ incremental with an
  `updated_at` column), or late events changing closed days (→ partition by
  `emitted_at` plus a correction rule).
