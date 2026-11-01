# ADR-0003: Ingestion mode for each source

- Status: accepted
- Date: 2026-11-01

## Context

Bronze was filled by hand in L02. Three sources must now land without a person
in the loop: the shop's PostgreSQL (27 tables, 7 needed for L04 and L05), one
table we extract ourselves, and the storefront's Kafka topic `clickstream`.

## Decision

| Source | Mode | Tool | Delivery guarantee |
| --- | --- | --- | --- |
| PostgreSQL, 7 tables | Batch, incremental | Airbyte connector (pending) | at-least-once |
| PostgreSQL `orders` | Batch, incremental, keyset cursor `(order_date, order_id)` | `ingestion/extract_orders.py`, psycopg 3 and pyarrow, plain SQL | at-least-once |
| Kafka `clickstream` | Streaming, partitioned by `event_time` | `ingestion/consume_clickstream.py`, confluent-kafka | at-least-once |

## Options considered

- **CDC for `orders`, rejected for now.** It is the only mode that sees
  updates and deletes, so cancelled orders would leave bronze. Rejected
  because it needs Airbyte (our laptops cannot run it) and a replication slot
  someone must monitor and drop. Revisit as soon as finance reconciles
  revenue against bronze.
- **`order_date` alone as the cursor, rejected.** Many orders share a date
  (the new ones all had 2026-09-16), so `> order_date` would skip rows of the
  last day. The pair `(order_date, order_id)` is unique and ordered.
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

## Consequences

- Both hand-written paths can duplicate after a crash: silver deduplicates on
  `order_id` and `event_id` (L05).
- Updates and deletes in `orders` are invisible, and an order inserted with an
  older date is missed. Bronze revenue can be higher than the shop's own.
- Bronze has two shapes: Airbyte adds `_airbyte_*` columns, our scripts do not.
  The data dictionary says which table came from which path.
- What would force a change: a reconciliation gap (→ CDC), a schema change in
  `orders` (→ an explicit column list), or late events changing closed days
  (→ partition by `emitted_at` plus a correction rule).