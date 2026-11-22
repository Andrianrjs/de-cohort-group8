# Orchestration (L07)

DAG: [`orchestration/dags/group8_daily.py`](../orchestration/dags/group8_daily.py),
Airflow 3.3.2, `DockerOperator`, the images of ADR-0006 at the tags written in
the DAG. Decision on reruns: [ADR-0007](adr/0007-idempotency.md). On-call
procedure: [runbooks/failed-run.md](runbooks/failed-run.md).

> Every figure below was measured on the runs themselves (2026-11-21/22),
> after the run; the back-fill prediction (section 5) was written before.

## 1 · The DAG

| # | Task | Image | What it does | Upstream |
|---|---|---|---|---|
| 1 | `extract_tables` | `group8-ingestion` | the L03 connector: `orders`, `order_items` incremental (cursor in `_state/connector/`); 7 tables as full snapshots | — |
| 2 | `repoint_snapshots` | `google/cloud-sdk:slim` (by digest) | points the 5 full-refresh external tables of `g08_bronze` at the newest snapshot that has `_SUCCESS` | 1 |
| 3 | `quality_gate_silver` | `group8-transform` | `dbt build --select staging intermediate --indirect-selection cautious`: 11 silver views rebuilt and tested | 2 |
| 4 | `build_gold` | `group8-transform` | `dbt build --select marts`: 5 gold tables rebuilt, their tests, the 3 singular tests | 3 |

Schedule `0 3 * * *` (UTC), `start_date` 2026-11-15, `catchup=False`,
`max_active_runs=1`. The clickstream consumer is **not** in this DAG: it is a
long-running stream, not a daily batch (ADR-0003); scheduling it daily would
turn it into a batch job that starts and stops.

Task 2 is new in L07. Until now the five full-refresh external tables pointed
at one snapshot written into `warehouse/01_external_tables.sql` by hand
(`snapshot=20261103T170624Z`, warehouse-tuning.md section 1), so a daily
connector run would have written new snapshots that nobody read. A scheduled
pipeline cannot depend on someone editing a SQL file after every run.

## 2 · Idempotency, task by task

What happens if the same task runs twice for the same interval (a retry, a
re-run from the UI, a back-fill over a day that already ran). BigQuery does not
enforce uniqueness (measured in class, 2026-09-25: a `NOT ENFORCED` primary key
accepts the same `order_id` twice), so no line below leans on a key constraint.

| Task | What it writes | Why running it twice is safe |
|---|---|---|
| `extract_tables`, incremental streams (`orders`, `order_items`) | new Parquet files in `bronze/connector/<table>/ingested_date=<run day>/`; the cursor in `_state/connector/<table>.json` | **Keyset cursor** `(order_date, order_id)` (`order_items`: `+ p_id`), saved only after the batch it covers is written. A second run for the same interval reads rows `> cursor`: none, so it writes nothing. A crash between "file written" and "cursor saved" re-sends that batch: **duplicates possible, gaps not** (at-least-once, ADR-0003). The duplicates are removed downstream by `QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY _connector_extracted_at DESC) = 1` in `stg_orders` (and on `(order_id, p_id)` in `stg_order_items`). So the task is **not** idempotent in bronze; the pipeline is idempotent from silver on. |
| `extract_tables`, full-refresh streams (7 tables) | a new folder `snapshot=<run start>/` with its files, then `_SUCCESS` | **A new snapshot per run, never an overwrite.** A rerun writes a second, identical snapshot under a new name; readers only ever see one (task 2 picks the newest closed by `_SUCCESS`). A crashed run leaves a folder without `_SUCCESS`, which is ignored. Cost of a rerun: one more snapshot in storage (section 6). |
| `repoint_snapshots` | the 5 external table definitions in `g08_bronze` | **`CREATE OR REPLACE EXTERNAL TABLE`**: the definition is replaced, not appended to. Twice gives the same table pointing at the same folder. No data is stored. |
| `quality_gate_silver` | 11 views in `g08_silver` | **`CREATE OR REPLACE VIEW`** (dbt `view` materialisation, ADR-0005). A view stores a query, not rows: twice is the same view. Tests write nothing. |
| `build_gold` | 5 tables in `g08_gold` | **`CREATE OR REPLACE TABLE … AS SELECT`** (dbt `table` materialisation): each run rebuilds the whole table from silver; the old one is replaced atomically. Twice gives the same rows. |

**The run's interval is passed, but not used to slice.** Every task gets
`RUN_INTERVAL_START = {{ data_interval_start | ds }}` from the run, never from
the clock, but no job reads it: the connector is cursor-based and the snapshots
are whole tables. Consequence, measured in section 5: re-running an old day does
not re-extract that day, it extracts "whatever is new since the cursor", and
gold is rebuilt from everything. That is safe (nothing is counted twice) but it
means **a back-fill cannot repair a past day**: it can only rebuild today's
picture. ADR-0007 records the task we are least sure about.

## 3 · Retries, and an alert that reaches a person

- **Retries**: `retries=2`, `retry_delay=5 min` on every task (3 attempts in
  about 10 minutes). The delay is longer than what is retried: the connector's
  own reconnect loop is 1+2+4+8 seconds (`extract_orders.connect`), so a
  database that needs a restart gets minutes, not seconds.
  `execution_timeout=45 min` per task: a normal run is **2 min 38 s** end to end (`manual__2026-11-21T23:50:19`, 2026-11-22 00:05:21 → 00:07:59 UTC; extract 44 s, repoint 36 s, silver 41 s, gold 34 s).
- **Alert**: `on_failure_callback`, which fires once, when the last attempt has
  failed. Not `on_retry_callback`, which fires on every attempt.
  It writes one line to `logs/ALERTS.log` (on the host:
  `C:\de\l07\logs\ALERTS.log`), prints it in the task log, and, if the Airflow
  Variable `alert_webhook_url` is set, posts it to that webhook
  (not set yet: the file and the task log are the channel today).
- **Who sees it**: Clémence Marco, owner of orchestration (L07–L10), who runs
  the scheduler. **What she does**: opens
  [runbooks/failed-run.md](runbooks/failed-run.md), section 1, within the
  working day; if gold is stale for more than 48 h (the `error_after` of the
  daily sources), she tells the ML team before they read it.

**The retries, seen working on a real incident** (2026-11-22, first scheduled
run): the company database container had been created while port 5432 was
held by another project, and `db` did not resolve on `albert-marketplace_default`
(`failed to resolve host None: Name or service not known`). `extract_tables`
failed at 23:51 and 23:57 UTC; we recreated the container
(`docker compose up -d --force-recreate --no-deps db`); attempt 3 succeeded at
00:03 UTC with nothing done in Airflow. No alert was sent, which is right: the
task did not fail for the last time.

**The alert, received** (the deliberate failure of section 4):

```
2026-11-22T00:56:17.001684+00:00 [group8] FAILED group8_daily.quality_gate_silver | run manual__2026-11-22T00:42:31.937428+00:00 | attempt 3 | interval 2026-11-22 00:42:31.856000+00:00 | log http://localhost:8080/dags/group8_daily/runs/manual__2026-11-22T00%3A42%3A31.937428%2B00%3A00/tasks/quality_gate_silver?try_number=3 | runbook: docs/runbooks/failed-run.md
```

## 4 · The quality gate, and proof that it stops the pipeline

The gate is task 3: `dbt build` on silver, so every silver test runs as part of
the scheduled run and a failing test fails the task. `build_gold` depends on it,
so a red gate means gold is **not rebuilt**: the marts keep yesterday's numbers
instead of today's wrong ones. That is a lock, not an alarm (the alarm version,
`dbt run` then `dbt test`, writes gold first and complains afterwards).

**The poison row**: one order with `buyer_id = NULL`, designed against
`stg_orders.buyer_id: not_null` (severity error). A duplicate `order_id` would
not do: `stg_orders` deduplicates on `order_id`, so it would be absorbed
silently. Script: [`orchestration/fire_drill/poison_row.py`](../orchestration/fire_drill/poison_row.py),
which writes it in its own folder, `bronze/connector/orders/ingested_date=2099-12-31/`.

| Step | What happened |
|---|---|
| 1. Poison row inserted | 2026-11-22 00:40 UTC: `wrote 1 row to gs://data-engineering-i1-g08/bronze/connector/orders/ingested_date=2099-12-31/poison.parquet: order_id=999999999, buyer_id=NULL` (schema copied from `ingested_date=2026-11-03/part-170513-0000000.parquet`) |
| 2. DAG run for that period | `manual__2026-11-22T00:42:31.937428+00:00`, 00:42:32 → 00:56:18 UTC |
| 3. Which test failed | `not_null_stg_orders_buyer_id`: "Got 1 result, configured to fail if != 0". dbt summary: `PASS=43 WARN=1 ERROR=1 SKIP=7 TOTAL=52`; the 7 skipped are everything downstream of `stg_orders` in silver (`int_orders_deduplicated`, `int_order_items`, their tests, the twin-order unit test) |
| 3. Did the run go red? | yes: `extract_tables` and `repoint_snapshots` success; `quality_gate_silver` **failed** at attempt 3 (00:56:17 UTC, after two retries 5 minutes apart); `build_gold` **upstream_failed**, never started; run state `failed` |
| 3. Did the alert arrive? | yes, once, after the last attempt (not on the two retries): `2026-11-22T00:56:17Z [group8] FAILED group8_daily.quality_gate_silver \| run manual__2026-11-22T00:42:31.937428+00:00 \| attempt 3 \| ... \| runbook: docs/runbooks/failed-run.md` (the same line in the task log and in `C:\de\l07\logs\ALERTS.log`, read at 01:19 UTC) |
| 4. What reached the marts | **nothing**: `poison_in_gold = 0`, and `fct_order_items` `lastModifiedTime` is `1795306069547` before and after the drill (2026-11-22 00:07:49 UTC, the previous green run): gold was not rewritten at all |
| 5. Poison row deleted | 01:19 UTC: `deleted gs://data-engineering-i1-g08/bronze/connector/orders/ingested_date=2099-12-31`; then `manual__2026-11-22T01:20:12` ran **green end to end** (3 min 21 s) |

Check on the marts, run after the red run:

```sql
SELECT COUNT(*) AS poison_in_gold
FROM `data-engineering-i1.g08_gold.fct_order_items`
WHERE order_id = 999999999;
```

**0, and gold untouched.** The gate is a lock, not an alarm: `build_gold`
depends on `quality_gate_silver`, so a failing silver test means gold is not
rebuilt, and its consumers keep the last correct figures (the 00:07 UTC build)
instead of today's wrong ones. dbt adds a second lock inside silver: the 7
models and tests downstream of `stg_orders` were skipped, not built on the bad
row. No fix was needed, so there is no "before/after" of the gate itself: the
first state recorded is already the lock.

## 5 · A back-fill we actually ran

**Range**: 2026-11-18 to 2026-11-20 (3 daily runs, logical dates at 03:00 UTC).

**Prediction, written 2026-11-22 01:22 UTC, before running it:**

```
$ gcloud storage cat gs://data-engineering-i1-g08/_state/connector/orders.json
["2026-10-01", 226725]
$ docker exec albert-marketplace-db-1 psql ... "SELECT count(*) FROM orders WHERE (order_date, order_id) > ('2026-10-01', 226725);"
 after_cursor | last_date
            0 |
```

- The shared cursor stands at (2026-10-01, 226,725), and this laptop's copy of
  the shop holds **0** orders beyond it. So **each of the 3 runs extracts 0
  orders and 0 order lines**: the jobs do not read the interval (section 2), so
  "2026-11-18" means nothing to them; they ask for what is newer than the
  cursor, and there is nothing.
- Each run writes **7 new snapshots** (21 folders in all), identical in content
  to the ones written by today's earlier runs.
- So bronze stays at **226,725** orders, and gold is rebuilt three times from
  identical inputs: **`fct_order_items` and `fct_daily_demand` keep exactly the
  row counts they have before the back-fill**. Three days that look the same:
  the back-fill is safe (nothing doubles) and useless for repairing the past,
  which is ADR-0007's "least sure" task, made visible.

Counts before (2026-11-22 01:22 UTC): `orders_external` 226,725;
`fct_order_items` 211,878; `fct_daily_demand` 210,936.

```powershell
docker compose exec airflow-scheduler airflow backfill create --dag-id group8_daily --from-date 2026-11-18 --to-date 2026-11-20 --dry-run
docker compose exec airflow-scheduler airflow backfill create --dag-id group8_daily --from-date 2026-11-18 --to-date 2026-11-20
```

Run on 2026-11-22 at 01:23 UTC (through the Airflow REST API, the same call
the CLI makes: `POST /api/v2/backfills/dry_run`, then `POST /api/v2/backfills`,
`reprocess_behavior=none`, `max_active_runs=1`). The dry run listed exactly the
three runs we expected, and nothing else:

```
{"backfills":[{"logical_date":"2026-11-18T03:00:00Z"},
              {"logical_date":"2026-11-19T03:00:00Z"},
              {"logical_date":"2026-11-20T03:00:00Z"}],"total_entries":3}
```

All three runs succeeded, one after the other (`max_active_runs=1`):
`backfill__2026-11-18T03:00:00+00:00` 3 min 00 s,
`backfill__2026-11-19T03:00:00+00:00` 2 min 58 s,
`backfill__2026-11-20T03:00:00+00:00` 2 min 50 s.

| `extract_tables` log | Run 2026-11-18 | Run 2026-11-19 | Run 2026-11-20 |
|---|---|---|---|
| `orders` new rows | 0 | 0 | 0 |
| `order_items` new rows | 0 | 0 | 0 |
| snapshots written (rows) | 7: review 111,322 · product_reviews 111,322 · product 42,858 · customer_shipping 200,001 · shipping_details 200,001 · customer 130,775 · payment_details 100,000 | the same 7, same counts | the same 7, same counts |

| | Before the back-fill (01:22 UTC) | After the 3 runs (01:40 UTC) |
|---|---|---|
| `g08_bronze.orders_external` rows | 226,725 | 226,725 |
| `g08_gold.fct_order_items` rows | 211,878 | 211,878 |
| `g08_gold.fct_daily_demand` rows | 210,936 | 210,936 |

```sql
SELECT 'fct_order_items' t, COUNT(*) n FROM `data-engineering-i1.g08_gold.fct_order_items`
UNION ALL SELECT 'fct_daily_demand', COUNT(*) FROM `data-engineering-i1.g08_gold.fct_daily_demand`
UNION ALL SELECT 'orders_external', COUNT(*) FROM `data-engineering-i1.g08_bronze.orders_external`;
```

**Prediction against reality: exactly as predicted.** 0 orders and 0 order
lines extracted by each run, 7 identical snapshots each, bronze and both gold
facts unchanged to the row. Three back-filled days that look the same: the
back-fill is safe (nothing was counted twice, which is ADR-0007's guarantee)
and repairs nothing in the past (which is ADR-0007's limit). The snapshot
effect we feared (this laptop's copy of the shop is not the copy of the
2026-11-03 snapshot) did not move gold either: by the time of the back-fill,
the day's earlier runs had already repointed every external table at this
laptop's snapshots, so the three runs read the same thing three times.

## 6 · What this does not solve yet

- **A back-fill cannot repair a past day** (section 2): to re-extract a day,
  the jobs would have to take the interval as input. Not needed by any consumer
  today (gold is always rebuilt whole); needed the day gold becomes incremental.
- **Snapshots only accumulate.** Every run writes 7 full snapshots and nothing
  deletes old ones: storage that only grows (L09, shape 2). Measured in
  `docs/costs.md`.
- **One scheduler, on one laptop.** If the laptop is off at 03:00 UTC, the run
  does not happen and nothing alerts (an alert needs a scheduler to send it).
  With `catchup=False`, the missed day is not caught up either. L08 would move
  the scheduler to a managed machine; out of scope this term.
- **The source is the laptop's copy of the shop.** The group's earlier runs
  extracted from another member's copy; from L07 on, only this one runs.
