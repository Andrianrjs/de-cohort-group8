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
| `shipping_details` | 200,001 | external | holds `country`, needed for the delivery-country dimension in L05; not queried in L04. **Personal data** (see below) |
| `customer`, `payment_details` | — | **not exposed** | personal data; no L04 query needs them |

**`shipping_details_external` exposes personal data.** Besides `country`, the
table carries `street_address`, `phone`, `zip`, `city` and `state`, all marked
personal in [`data-dictionary.md`](data-dictionary.md). It is exposed anyway
because L05 needs `country`, and nothing else in bronze holds it. Today anyone
with a role on the shared project can read it, as for the bucket
([`infra/iam.md`](../infra/iam.md)). L10 must restrict it: either limit access
to `g08_bronze`, or keep only `address_id` and `country` downstream.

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

## 2 · Partitioning and clustering, before and after

Tables: [`warehouse/03_tuned_tables.sql`](../warehouse/03_tuned_tables.sql).
Measurements: [`warehouse/measure_tuning.sh`](../warehouse/measure_tuning.sh),
run on 2026-11-05, before the views of section 3 existed. The script now reads
`order_items_month` through its clone `order_items_month_baseline`, so that a
re-run is not answered by those views (see section 3).

**How we measured.** Every query ran for real with **the query cache turned
off** (`--nouse_cache`, the CLI's equivalent of unticking *Use cached results*).
The figure is **bytes processed** (`totalBytesProcessed` of the job), not bytes
billed: every query here is under BigQuery's 10 MiB billing floor, so billed
bytes would all be identical. We did not rely on dry runs, because a dry run
does not see clustering: blocks are skipped only while the query runs.

Before side: the plain copies of section 1. `order_items` has no date of its
own, so its baseline is `order_items_dated`: the same 416,162 rows with
`order_date` joined from `orders` (row count unchanged by the join), no layout.
The test month is August 2026. The rare product `B0CHXWTSM6` has 4 order lines
in 2 of 38 months; the best-seller `B0BM4GX6TT` has 1,406 lines in 37 of 38.

| # | Table | Change | Query | Bytes before | Bytes after | Ratio |
|---|---|---|---|---|---|---|
| 1 | `orders` | partition by month of `order_date` | distinct buyers in August 2026 | 8,616,902 | 204,702 | **42.1x** |
| 3 | `order_items` | partition by month + cluster `p_id` | units per product in August 2026 | 11,652,536 | 277,004 | **42.1x** |
| 4 | `order_items` | partition by month + cluster `p_id` | units of the rare product, all time | 8,323,240 | 380,220 | **21.9x** |
| 5 | `order_items` | partition by month + cluster `p_id` | units of the best-seller, all time | 8,323,240 | 8,319,520 | **1.0x** |
| 6 | `order_items` | partition by **day** instead of month (both clustered) | units per product in August 2026 | 277,004 | 277,004 | **1.0x** |
| 6b | `order_items` | partition by **day** instead of month (both clustered) | units of the rare product, all time | 380,220 | 25,900 | **14.7x** |
| 7 | `review` | cluster `rating` | ids of the reviews rated 5 | 1,781,152 | 1,781,152 | **1.0x** |
| 8 | `review` | read 2 columns instead of `SELECT *` (no table change) | reviews rated 5 | 32,959,950 | 1,781,152 | **18.5x** |
| 9 | `product_reviews` | cluster `p_id` | reviews of the rare product | 2,226,440 | 2,226,440 | **1.0x** |

Partition sizes (`INFORMATION_SCHEMA.PARTITIONS`): `order_items` is 44.1 MB
unpartitioned, 38 monthly partitions of 1.16 MB on average, or 1,113 daily
partitions of 40 KB. `orders`: 38 monthly partitions of 644 KB.

**What each row says**

- **1 and 3, partitioning pays when the query filters on the partition column.**
  One month out of 38 is read, so about 1/38 of the bytes plus fixed overhead.
  The filter must stay comparable with the column (`order_date >= …`); wrapping
  it in a function like `FORMAT_DATE` or using `IN (SELECT …)` reads everything
  again (lecture slide, and the first check of our slow-query runbook).
- **4 and 5, clustering pays only for values that are rare.** The rare product
  sits in 2 months, so the engine skips every block whose `p_id` range cannot
  contain it. The best-seller is in 37 of 38 months, in every block's range, so
  the whole table is read anyway: **1.0x**. Clustering is not a general speed-up;
  it depends on the value asked for. A second rare product (`6041134546`) read
  6,413,580 bytes on the monthly table: its id falls inside most blocks' ranges.
- **6, a finer grain buys nothing for date queries.** A month is a month,
  whether stored as 1 partition or 31: same bytes.
- **6b, but daily partitions did help a rare-product query, 14.7x.** This is the
  opposite of the lecture's measurement (day + cluster saved nothing there). Our
  reading: with 40 KB partitions, each partition holds a narrow set of products,
  so most partitions can be skipped on `p_id`; the second rare product shows the
  same (536,960 bytes daily vs 6,413,580 monthly). We still **keep monthly
  partitions**: 1,113 partitions of 40 KB is the over-partitioning of L02 (the
  10,000-partition limit is reached in 27 years of daily data, and small
  partitions make every date query open many segments), and none of our three
  analytical questions filters on a single product. If the ML team starts
  querying one product at a time, revisit this row.
- **7 and 9, clustering a small table buys nothing.** `review` sorted by
  `rating` still reads everything: 60% of reviews are rated 5, and the two
  columns read are 1.8 MB, too small to be split into many blocks.
  `product_reviews` is 7.3 MB in total: same result.
- **8, the largest saving needs no table change.** BigQuery stores each column
  separately; `SELECT *` reads the review text (`r_desc`, `title`), which is most
  of the table. Asking for two columns cuts the bytes 18.5 times. A question
  about ratings should never pay for the review text.

**Decision.** The working set used from now on: `orders_month` and
`order_items_month` (partitioned by month, `order_items` clustered on `p_id`).
`review` and `product_reviews` stay unclustered; the `_by_rating` and
`_by_product` copies are kept only as evidence for rows 7 and 9, as is
`order_items_day` for rows 6 and 6b.

## 3 · Materialised views for demand, and whether they earn their place

Views: [`warehouse/04_materialised_views.sql`](../warehouse/04_materialised_views.sql).
Measurements: [`warehouse/measure_views.sh`](../warehouse/measure_views.sh),
run on 2026-11-05, cache off, bytes processed.

Both views read `order_items_month`, are partitioned by month (BigQuery requires
the same granularity as the base table) and clustered on `p_id`. Each row holds
`units_sold`, `revenue` (`qty × price_at_purchase`) and `order_lines`. BigQuery
refreshes them incrementally, at most every 30 minutes, when order lines change.
They still count duplicates and cancelled orders (fixed in silver, L05), and
they have no delivery country (it needs the shipping tables, joined in the L05
gold model).

**Collapse ratio** (`order lines / rows in the view`), checked before keeping them:

| Grain | Rows | Lines per row | Stored size |
|---|---|---|---|
| order lines (`order_items_month`) | 416,162 | 1.00 | 44.1 MB (all columns) |
| product × day (`daily_demand`) | 364,213 | **1.14** | 18.9 MB |
| product × week (not built) | 231,376 | 1.80 | — |
| product × month (`monthly_demand`) | 169,749 | **2.45** | 8.8 MB |
| product (not built) | 41,323 | 10.07 | — |

**Bytes per read**, the same question answered from the table and from the view:

| Question | From `order_items_month` | From the view | Ratio |
|---|---|---|---|
| daily demand, all history (the ML feed) | 11,652,536 | 10,197,964 (`daily_demand`) | **1.14x** |
| daily demand, August 2026 | 277,004 | 242,172 (`daily_demand`) | **1.14x** |
| revenue per month, July to September 2026 | 1,038,016 | 358,056 (`monthly_demand`) | **2.90x** |

**What we found on the way: BigQuery rewrites queries to use the views.** Our
first "before" queries on `order_items_month` reported exactly the view's bytes:
the job statistics showed BigQuery had answered them from `daily_demand`
(*smart tuning*, automatic since the views exist). Any reader of the base table
gets the view's saving without knowing it, and a before/after measured on the
base table compares the view with itself. The "before" column above is
therefore measured on `order_items_month_baseline`, a clone of the same table
with no view built on it; the script prints which view, if any, BigQuery chose.

**Decision**

- **`daily_demand`: kept, for its consumer, not for its saving.** Product × day
  is the grain the ML team asked for (L01 star schema). Its ratio is 1.14, the
  same as the lecture's: each read saves about 12%, and the stored result is
  nearly as large as the columns it summarises. It pays only if it is read far
  more often than it refreshes: one daily ML feed plus a dashboard read a few
  times a day against a base table that changes once per load. If loads became
  continuous (every few minutes) and reads stayed daily, we would drop it and
  let the ML feed query `order_items_month` directly.
- **`monthly_demand`: kept, and it shows the ratio moving.** Coarser grain, ratio
  2.45, and the monthly revenue question reads 2.9 times fewer bytes. It serves
  our second analytical query (section 4).
- **Not built**: product × week (no consumer in the brief or in our queries asks
  for weeks) and product alone (ratio 10.07, but it loses time, which a demand
  forecast needs).

## 4 · Three analytical queries, costed

SQL: [`warehouse/queries/`](../warehouse/queries/), one file per version.
Measurements: [`warehouse/measure_queries.sh`](../warehouse/measure_queries.sh),
run on 2026-11-05: a dry run first (it creates no job, so nothing is billed),
then a real run with the cache off. Cost = bytes processed / 2^40 × $7.50
(on demand, `europe-west1`).

The three questions come from the project's consumers:

1. **ML team, daily demand**: units sold per product per day, September 2026.
2. **Finance, revenue per month**: July to September 2026.
3. **Marketing**: units ever sold of products that at least one reviewer rated
   above four (the question that opens lesson 5).

*Untuned* runs the same logic on the plain copies of section 1 (`orders` joined
to `order_items`). *Tuned* reads the partitioned tables and materialised views
of sections 2 and 3, names only the columns it needs and filters on the
partition column.

| Query | Version | Dry run (bytes) | Bytes processed | Cost at $7.50/TiB |
|---|---|---|---|---|
| Q1 daily demand | untuned | 15,280,136 | 15,280,136 | $0.000104 |
| | tuned (`daily_demand`) | 322,168 | 322,168 | $0.000002 |
| | **ratio** | | **47.4x** | |
| Q2 revenue per month | untuned | 16,944,784 | 16,944,784 | $0.000116 |
| | tuned (`monthly_demand`) | 358,056 | 358,056 | $0.000002 |
| | **ratio** | | **47.3x** | |
| Q3 units of well-rated products | untuned | 12,330,832 | 12,330,832 | $0.000084 |
| | tuned (`monthly_demand`) | 8,760,564 | 8,760,564 | $0.000060 |
| | **ratio** | | **1.4x** | |

Every cost rounds to $0.000, and none is actually charged: each query is
billed at least 10 MiB ($0.00007), and the first TiB each month is free. The
euro figure says nothing; **the ratio is what survives a change of scale.** At
100 times our volume, Q1 untuned would cost a hundred times more and still
read 47 times more than tuned.

**What each ratio says**

- **Q1 and Q2, 47x**: the partition filter (one month or one quarter out of 38)
  multiplied by the view's collapse (fewer, pre-aggregated rows) and by reading
  three columns instead of joining two tables.
- **Q3, only 1.4x**: the question covers all history, so no partition can be
  skipped, and most of the bytes are in the subquery that finds the well-rated
  products (`review` and `product_reviews`, read whole either way; clustering
  `review` on `rating` saved nothing, section 2, row 7). The only saving is
  summing 169,749 monthly rows instead of 416,162 order lines.

**Q3 is also a correctness test.** Answers, in units:

| Version | Units | |
|---|---|---|
| tuned and untuned (each product counted once) | **1,196,608** | |
| the obvious join, `order_items ⋈ product_reviews ⋈ review` | 20,679,129 | **17.3x** too many |
| every unit ever sold | 1,412,070 | |

The obvious join counts each order line once per qualifying review, and returns
more units than the company has ever sold. Lesson 5 measured the same inflation
(17.30x, 1,175,110 honest units out of 1,386,640 sold); our figures are slightly
higher because our connector copy has more order lines (416,162 against the
lecture's 408,560). Our Q3 finds the rated products first (`p_id IN (…)`) and
never joins order lines to reviews. The query is cheap and fast in both forms;
only one of them is true.

## 5 · Pricing model

On demand, per byte processed, not capacity: our workload is about 14,000
times below the point where 50 rented slots become cheaper. Workload figures,
crossover arithmetic and the thresholds that would change the decision:
[ADR-0004](adr/0004-warehouse-pricing.md).

## 6 · When a query gets slow

Step-by-step diagnosis (cache, bytes processed, partitions, longest stage,
rows in versus out, skew): [runbooks/slow-query.md](runbooks/slow-query.md).

## 7 · The cap: `maximum_bytes_billed`

On demand has no ceiling by default (ADR-0004), so every query is capped.

**Value: 100 MiB per query (104,857,600 bytes).**

- About **6 times our heaviest legitimate query**: untuned Q2 reads 16.9 MB
  (section 4). Nothing we need to run comes near it.
- About **the size of the whole working set read at once**: the four native
  tables total about 106 MB. A query that reads more than that is reading
  everything, which none of our questions needs: the sign of a mistake
  (`SELECT *` across tables, a join that multiplies rows).
- At $7.50/TiB, the most a single query can cost is about $0.0007.
- BigQuery accepts no cap below 10 MiB (10,485,760 bytes), its billing minimum.

**Where it is set: both places the brief names.**

| Where | How | Covers |
|---|---|---|
| On individual queries | `--maximum_bytes_billed=104857600` on every `bq query` in `warehouse/measure_*.sh` and in the `Run:` line of every file in `warehouse/` | every query this repository runs, versioned and reviewed in pull requests |
| Default configuration | `~/.bigqueryrc`, copied from [`warehouse/bigqueryrc.example`](../warehouse/bigqueryrc.example) | every query a member types with `bq`, even outside our scripts |

Each member installs the default once: `cp warehouse/bigqueryrc.example ~/.bigqueryrc`.
A single query that genuinely needs more passes its own `--maximum_bytes_billed`.

**Not covered, said plainly:**

- **The BigQuery console.** It does not read `~/.bigqueryrc`. A query run in the
  console is capped only if *More → Query settings → Advanced options → Maximum bytes billed* is
  filled in for it.
- **No project-wide quota.** A daily query quota on the project would cap
  everyone, but `data-engineering-i1` is shared by the whole class and only its
  administrators can set one; it is not ours to set.
- **`require_partition_filter` is not enabled** (lecture slide: a table that
  refuses any query without a filter on its partition column). Our Q3 and the
  rare-product measurements cover all history and have no date filter: they
  would be refused.

**Seen to trip.** [`warehouse/queries/cap_trip.sql`](../warehouse/queries/cap_trip.sql)
selects every column of four tables. Run on 2026-11-05 with the default
configuration only (no flag on the command line):

```
$ bq query --dry_run < warehouse/queries/cap_trip.sql
Query successfully validated. Assuming the tables are not modified, running this
query will process 108907402 bytes of data.

$ bq query < warehouse/queries/cap_trip.sql
BigQuery error in query operation: Error processing job
'data-engineering-i1:cap_trip_1793888364': Query exceeded limit for bytes billed:
104857600. 109051904 or higher required.
```

The job record (`INFORMATION_SCHEMA.JOBS_BY_USER`) shows `bytesBilledLimitExceeded`
with **no bytes processed and no bytes billed**: the query was refused from its
estimate, before reading anything. The same session then ran untuned Q2
(16.9 MB) under the same cap without trouble.
