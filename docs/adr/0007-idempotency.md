# ADR-0007: Reruns are made safe by cursors and new snapshots in bronze, and by replace-whole-object in BigQuery

- **Status:** accepted
- **Date:** 2026-11-22
- **Author:** Clémence Marco
- **Lesson:** L07

## Context

From L07 the pipeline runs without a person ([`group8_daily`](../../orchestration/dags/group8_daily.py)),
which means it also re-runs without one: an automatic retry after a timeout, a
"Clear" from the UI at 3 am, a back-fill over days that already ran. The
question the oral will ask is: **what happens when the same interval runs
twice?**

Facts that constrain the answer:

- **BigQuery does not enforce uniqueness.** A primary key exists only as
  `NOT ENFORCED`; inserting the same `order_id` twice gives two rows and no
  error (measured in class, 2026-09-25). A key constraint is not a mechanism we
  can lean on.
- **Bronze is files, not a table.** The connector appends Parquet files to
  Cloud Storage; there is no `MERGE` on a folder.
- **The connector is at-least-once** (ADR-0003): its cursor is saved after the
  batch it covers, so a crash in between re-sends the batch.
- **Volumes are small.** The largest gold table, `fct_order_items`, is 211,878 rows / 15.4 MiB
  (`bq show`, 2026-11-22: `numBytes` 16,159,501); a whole rebuild of gold costs one
  `dbt build`, about a minute.
- **Our jobs do not take a date.** The connector reads "everything after the
  cursor", the snapshots read whole tables. The run's interval is passed to
  every task but sliced on by none.

## Options considered

| Option | Works when | Breaks when |
|---|---|---|
| Delete, then insert, by partition | the interval maps to one partition | an interval spans partitions; or the delete succeeds and the insert fails, and the partition is empty until the next run |
| `MERGE` on a business key | you have a key you trust | the key is not unique, which lesson 5 taught us to test for: our history has 111,322 twin orders under different `order_id`s |
| Write a new table, then swap (`CREATE OR REPLACE`) | the table is small enough to rebuild | storage doubles during the swap; cost grows with the table, not with the change |
| Accept duplicates | never, here | always: lesson 4 showed what they do to revenue |

## Criteria

1. **No double counting in what consumers read** (gold), whatever the number
   of reruns. Non-negotiable: one revenue figure is the reason the platform exists.
2. **No loss**: a rerun or a crash must never leave a hole.
3. **A mechanism we can name**, per task, not "it has not duplicated yet".
4. **Cost**: proportionate to our volume (gold is megabytes).

## Decision

| Layer | Task | Mechanism |
|---|---|---|
| Bronze, incremental | `extract_tables` (`orders`, `order_items`) | **keyset cursor** saved after the batch: a rerun reads nothing new; a crash can re-send one batch (at-least-once), so duplicates are possible **in bronze** and removed in silver by `QUALIFY ROW_NUMBER() OVER (PARTITION BY <key> ORDER BY _connector_extracted_at DESC) = 1` |
| Bronze, full refresh | `extract_tables` (7 tables) | **a new snapshot folder per run**, never an overwrite; only folders closed by `_SUCCESS` are ever read |
| Bronze → BigQuery | `repoint_snapshots` | **`CREATE OR REPLACE EXTERNAL TABLE`** on the newest complete snapshot |
| Silver | `quality_gate_silver` | **`CREATE OR REPLACE VIEW`**: stores no rows |
| Gold | `build_gold` | **write a new table, then swap**: `CREATE OR REPLACE TABLE … AS SELECT`, the whole table each run |

We chose "replace the whole object" over `MERGE` and delete-insert for every
BigQuery layer because gold is small (criterion 4), because the one key that
would drive a `MERGE` (`order_id`) is exactly the one that is not trustworthy
in our history (twins, criterion 1), and because a replace is atomic: there is
no moment where the table is half-deleted (criterion 2).

**The task we are least sure about: `extract_tables` in a back-fill.** It does
not take the interval, so re-running 2026-11-18 does not re-extract
2026-11-18: it extracts what is new since the cursor, whatever day it is. Safe
(nothing is counted twice: silver deduplicates, gold is rebuilt whole) but not
what a back-fill usually means, and it would become wrong the day gold is built
incrementally. Measured in [`docs/orchestration.md`](../orchestration.md),
section 5.

## Consequences

- **Easier:** every task can be cleared and re-run without thinking first (the
  runbook's answer to "is it safe to re-run" is yes, with the exceptions it
  lists). A failed run leaves gold one day old, never wrong.
- **Harder:** bronze is not deduplicated, so **nobody may count bronze** to
  report anything; silver is the first layer with one row per business key.
  Each run writes seven full snapshots, and nothing deletes old ones: storage
  that only grows, to be capped by a retention rule (L09).
- **To watch:** the cost of rebuilding gold whole grows with history, not with
  the day's change. At 15.4 MiB it is nothing; when one `dbt build` of gold
  approaches the 100 MiB cap per query (ADR-0004), switch gold's largest fact
  to an incremental model with `insert_overwrite` on the date partition, which
  needs the jobs to take the interval as input.
- **What would change our mind:** a consumer who needs a past day corrected
  (not just today's picture) — then the connector must take the interval, and
  delete-insert by partition becomes the mechanism.
