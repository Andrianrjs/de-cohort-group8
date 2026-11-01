# ADR-0002: Land bronze as Snappy Parquet, partitioned by month on the business date for the three dated tables

- **Status:** accepted
- **Date:** 2026-10-31
- **Author:** Rajesy Ny Andrian Raveloarimanga
- **Lesson:** L02

## Context

The legacy export is 27 CSV tables, 201,520 KB on disk. It has to land in
`gs://data-engineering-i1-g08` (europe-west1) as bronze: what arrived,
readable cheaply by BigQuery from lesson 4, by three ingestion pipelines from
lesson 3, and by dbt from lesson 5.

- Only three tables carry a business date: `orders` (`order_date`),
  `payment` (`created_at`), `subscription` (`start_date`). `order_items` and
  `shipment` reach a date only through `orders`.
- The data is small: `orders` is 222,644 rows over 37 months, about 6,000
  orders a month.
- Several identifiers carry leading zeros (`p_id`, phone numbers, zip codes).
- The export contains secrets: `customer.pwd`, `payment_details.card_no`,
  `payment_details.cvv`.

## Options considered

| Option | For | Against |
| --- | --- | --- |
| Keep the CSV | No conversion step | No types, no statistics, no column pruning; 1.3x to 2.9x larger (measured below); a spreadsheet strips the leading zeros |
| Parquet, one file per table | Smallest: `orders` is 7,780,307 B | A query on one month reads the whole table |
| **Parquet, `year=/month=` on the business date** | A month is one file out of 37 (measured below) | `orders` is 32% larger than as one file |
| Parquet, `dt=` per day | Finest pruning | About 1,100 prefixes of about 200 orders each; we already measured a 32% overhead at 37 files, and the course measured 89x the size and 5.7x the query time when partitions get that small |
| Parquet, partitioned by ingestion date | Matches how data arrives | Everything arrived in one export: a single partition, which prunes nothing for business questions. To revisit in L03, when pipelines land data daily |

## Evidence

Measured on 2026-10-31 with `scripts/measure_bronze_layout.py` on the local
copy of bronze (pyarrow, best of 5 runs, warm cache).

| Table | CSV | Parquet (Snappy) | Ratio |
| --- | --- | --- | --- |
| `orders` (37 monthly files) | 13,335,140 B | 10,258,062 B | 1.3x |
| `orders` (same rows, one file) | 13,335,140 B | 7,780,307 B | 1.7x |
| `order_items` (one file) | 10,373,925 B | 3,548,254 B | 2.9x |
| `review` (one file, mostly free text) | 27,371,182 B | 17,465,033 B | 1.6x |

| Reading one month of `orders` (2023-09, 3,607 rows) | Files opened | Time |
| --- | --- | --- |
| Filter on the partition (`year`, `month`) | 1 of 37 | 1.3 ms |
| Filter on `order_date` (no pruning) | 37 of 37 | 39.8 ms |

- `orders` compresses poorly even as one file (1.7x): its random string IDs
  do not compress. Splitting it into 37 files costs a further 2,477,755 B
  (+32%), about 67 KB per file. The Parquet footer accounts for about 12 KB
  of it (12,184 B on average over the 37 files, measured with
  `metadata.serialized_size`); we have not measured where the rest comes from.
- Our `review` ratio (1.6x) matches the course's (1.5x). Our `order_items`
  ratio is lower than the course's (2.9x against 3.7x), most likely because we
  store every column as text.
- Bucket after upload: 97,749,829 B in 111 objects.

## Decision

- **Format:** Parquet, Snappy compression (pyarrow's default, read back from
  the file footer).
- **Layout:** `bronze/legacy_csv/<table>/`. `orders`, `payment` and
  `subscription` are partitioned Hive-style by `year=` and `month=`, taken
  from their business date. The other 24 tables are one file each.
- **Types:** every column is stored as text. Types are assigned in silver.
- **Written by** `scripts/csv_to_parquet.py`, which refuses to run if the
  output already exists, so a second run cannot duplicate rows.

### A deliberate exception to "bronze is unmodified"

Bronze should keep every column that arrived. We do not: `customer.pwd`,
`payment_details.card_no` and `payment_details.cvv` are never written, and
neither is the unnamed pandas index column. Bronze is backed up, so a secret
written here and filtered later has already leaked (the rule lesson 3 states
for the connector). The index column is an artefact of the export, not data.

`payment_details.expiry_date` and `billing_address` are kept: they are
personal data, marked in `docs/data-dictionary.md`, and must be reviewed in L10.

## Consequences

- **Cheap:**
  - any question about one month of orders, payments or subscriptions reads
    one file;
  - storage: under one cent a month (`docs/costs.md`); the 32% partitioning
    overhead on `orders` costs less than $0.0001 a month (prices and arithmetic in `docs/costs.md`).
- **Awkward:**
  - a query by buyer or product reads all 37 files of `orders`;
  - `order_items` and `shipment` are not partitioned, so a join to one month
    of `orders` still reads them in full;
  - every column is text, so every silver model must cast;
  - `year` and `month` are cut from the first seven characters of the date:
    a change in the source's date format breaks the partitioning silently.
- **Would force a rewrite:**
  - L03 pipelines appending small files into each month, multiplying the
    object count: they would need compaction, or a partition by ingestion date;
  - queries that mostly ask about single days rather than months;
  - files growing past a few hundred megabytes per month, in which case finer
    partitions start paying for themselves.
