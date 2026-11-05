# Warehouse tuning (L04)

BigQuery project `data-engineering-i1`, location `europe-west1` (same as the
bucket `gs://data-engineering-i1-g08`). SQL in [`warehouse/`](../warehouse/).

## 1 · What is loaded, and what stays external

Bronze stays in the bucket. Two datasets sit on top of it:

| Dataset | Holds | Data stored in |
|---|---|---|
| `g08_bronze` | external tables, one per connector stream: read-only views of the bucket's files | Cloud Storage |
| `g08_warehouse` | native tables: the working set, copied into BigQuery | BigQuery |

Source: the connector's copy (`bronze/connector/`), not the extractor's
(`bronze/postgres/orders/`) nor the L02 CSV conversion (`bronze/legacy_csv/`).
The three hold the same orders; only the connector also carries `order_items`
from the same run, so orders and their lines match, and its columns are typed.

| Table | Rows | Native? | Why |
|---|---|---|---|
| `orders` | 226,725 | **native** (24.5 MB) | filtered by `order_date` in every revenue and demand query; must be partitioned |
| `order_items` | 416,162 | **native** (40.8 MB) | the largest table, the base of daily demand; must be partitioned and clustered |
| `review` | 111,322 | **native** (33.0 MB) | queried in L04 (the lesson 3 brief names it with the three above) and filtered by `rating` |
| `product_reviews` | 111,322 | **native** (7.3 MB) | the join between `review` and products; queried with `review` |
| `product` | 42,858 | external | small, read whole as a lookup, never filtered by date |
| `customer_shipping` | 200,001 | external | needed for the delivery-country dimension in L05, not queried in L04 |
| `shipping_details` | 200,001 | external | same as `customer_shipping` |
| `customer`, `payment_details` | — | **not exposed** | personal data; no L04 query needs them |

Row counts match the connector's two runs recorded in ADR-0003
(226,724 + 1 orders, 416,161 + 1 order lines; snapshots unchanged).

How the external tables read bronze:

- `orders` and `order_items` are incremental: every `ingested_date=…/` folder
  is read, and `ingested_date` is exposed as a column (hive partitioning).
- The five full-refresh tables point at **one snapshot only**,
  `snapshot=20261103T170624Z` (the latest with `_SUCCESS`). Pointing at all
  snapshots would read every row once per run. When the connector runs again,
  the snapshot id in `warehouse/01_external_tables.sql` must be updated.

The native tables are plain copies: no partitioning, no clustering and no
cleaning (duplicates and cancelled orders are still there, fixed in L05). They
are the "before" side of section 2.
