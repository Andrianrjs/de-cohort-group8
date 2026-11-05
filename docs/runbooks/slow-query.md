# Runbook: a warehouse query got slow

- **Owner:** Ugo Reboullet (warehouse)
- **Last reviewed:** 2026-11-05
- **Applies to:** BigQuery project `data-engineering-i1`, datasets `g08_warehouse`
  and `g08_bronze`, location `europe-west1`

## 1 · When to use this

A query on our warehouse that used to be fast is now slow (it took two seconds,
it now takes two minutes). Also use it when a query fails with
`Query exceeded limit for bytes billed`: that is our 100 MiB cap refusing it,
and the cause is the same as step 2.

## 2 · Before you start

1. Open the [BigQuery console](https://console.cloud.google.com/bigquery?project=data-engineering-i1)
   on project `data-engineering-i1`.
2. At the bottom of the page, open **Job history → Personal history**
   (or **Project history** if a teammate ran it).
3. Find two jobs of the same query: the **old one** (fast) and the **new one**
   (slow). Click each to open it. You will compare them at every step.

Work through the steps in order. Each one takes a minute and rules something in
or out. Stop at the first step that finds the cause.

## 3 · Steps

### Step 1 · Was the fast run real, or the cache?

- **Where:** old job → **Job information** tab → **Bytes processed**.
- **If it says 0 B, or "results cached":** the old run never read any data; it
  reused a stored result. The query was never that fast. **Nothing is broken.
  Stop here.**
- **If it shows real bytes:** the old figure is genuine. Go to step 2.

### Step 2 · Did the bytes processed jump?

- **Where:** compare **Job information → Bytes processed** of the old and the
  new job.
- **If the new job reads far more** (for example 10 times more), the query has
  **lost its partition filter**: BigQuery now reads every month instead of the
  ones asked for. Open the new query's `WHERE` clause:
  - the date filter is gone, or
  - it is written in a form BigQuery cannot check before running, such as
    `FORMAT_DATE('%Y', order_date) = '2026'` or `order_date IN (SELECT …)`.
  - Also check for a new `SELECT *`: it reads every column, including the review
    text.
- **Fix:** compare the column directly, `order_date >= DATE '2026-01-01'`, and
  name only the columns needed. Then go to section 4 (verify).
- **If the bytes are about the same:** the query reads what it used to. Go to
  step 3.

### Step 3 · Did the table outgrow its partitions?

- **Where:** run this in the console (change `order_items_month` to the table
  the query reads):

  ```sql
  SELECT COUNT(*) AS partitions,
         SUM(total_rows) AS rows_,
         ROUND(AVG(total_logical_bytes) / 1e6, 2) AS avg_partition_mb
  FROM `data-engineering-i1.g08_warehouse.INFORMATION_SCHEMA.PARTITIONS`
  WHERE table_name = 'order_items_month';
  ```

  Reference on 2026-11-05: `order_items_month` had 38 partitions of 1.16 MB,
  `orders_month` 38 of 0.64 MB.
- **If the number of partitions or their average size moved a lot** (many
  times more rows, partitions far larger than before), the table has grown past
  what its monthly grain suits.
- **Fix:** not a late-night fix. Note the figures and escalate (section 5):
  changing the grain means recreating the table (`warehouse/03_tuned_tables.sql`).
- **If they are about the same:** go to step 4.

### Step 4 · Does one stage take most of the time?

- **Where:** new job → **Execution details** tab. Each bar is a stage
  (read, join, aggregate, sort, output).
- **Find the longest bar.** If one stage takes far longer than the others,
  steps 5 and 6 are about that stage only.
- **If no stage stands out:** go straight to section 5 (escalate).

### Step 5 · Rows in versus rows out of that stage

- **Where:** same tab, the long stage → **Records read** and **Records written**.
  Compare with the same stage in the old job.
- **If the rows moved for the same query,** the data changed shape: far more
  rows arrived, or duplicates (a join that now matches several rows per key).
- **If the stage reads many rows to keep few,** the filter is applied too late.
- **Fix:** filter before the join, not after it; for duplicates, check the last
  load (`ingestion/`) and escalate if it came from there.
- **If the rows are about the same:** go to step 6.

### Step 6 · Is one worker much slower than the others?

- **Where:** same stage → compare its **average** and **maximum** times.
- **If the maximum is several times the average,** that is **skew**: one key
  holds most of the rows (for example a best-seller in a `GROUP BY p_id`), and
  the stage is not done until the worker holding it is. A bigger warehouse does
  not help.
- **Fix:** filter earlier, or aggregate before the join so the hot key arrives
  as one row instead of thousands.
- **If the times are even:** go to section 5.

## 4 · Verify

Run the fixed query again with the cache off (console: **More → Query settings →
uncheck Use cached results**; command line: `bq query --nouse_cache`). Compare
its bytes processed and duration with the old job. Done when both are back near
the old figures.

## 5 · Escalate

Stop and escalate when:

- no step found the cause, or
- the fix needs a table recreated or a partition grain changed (step 3), or
- the cause is in the data load, not the query (step 5), or
- someone needs the 100 MiB cap raised.

Who: post in the group channel and tag the warehouse owner (Ugo Reboullet).
If the group cannot solve it, ask the teacher. Include both job ids and the
figures from the steps you ran.

## 6 · Which step finds which cause

| What is actually wrong | What gives it away | Step |
|---|---|---|
| The query lost its partition filter | bytes processed jumped; the filter is gone or written in a form BigQuery cannot check before running | 2 |
| The table grew past what the grain suits | partition count or average partition size moved | 3 |
| One stage dominates | its time is far above the others in Execution details | 4 |
| Skew | in that stage, the slowest worker is far above the average | 6 |
| The data changed shape | rows in versus rows out moved for the same query | 5 |
| Nothing is wrong, the fast run came from the cache | the old job reported zero bytes | 1 |
