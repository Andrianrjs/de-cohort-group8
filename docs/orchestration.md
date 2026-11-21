# Orchestration (L07)

DAG: [`orchestration/dags/group8_daily.py`](../orchestration/dags/group8_daily.py),
Airflow 3.3.2, `DockerOperator`, the images of ADR-0006 at the tags written in
the DAG. Decision on reruns: [ADR-0007](adr/0007-idempotency.md). On-call
procedure: [runbooks/failed-run.md](runbooks/failed-run.md).

> Lines marked `FILL` are measured on the run itself; they are written after the
> run, never before (except the back-fill prediction, section 5, which must be).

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
  `execution_timeout=45 min` per task: a normal run is FILL minutes end to end.
- **Alert**: `on_failure_callback`, which fires once, when the last attempt has
  failed. Not `on_retry_callback`, which fires on every attempt.
  It writes one line to `logs/ALERTS.log` (on the host:
  `C:\de\l07\logs\ALERTS.log`), prints it in the task log, and, if the Airflow
  Variable `alert_webhook_url` is set, posts it to that webhook
  (`FILL: group channel name, or "not set"`).
- **Who sees it**: Clémence Marco, owner of orchestration (L07–L10), who runs
  the scheduler. **What she does**: opens
  [runbooks/failed-run.md](runbooks/failed-run.md), section 1, within the
  working day; if gold is stale for more than 48 h (the `error_after` of the
  daily sources), she tells the ML team before they read it.

**The alert, received** (a deliberate failure: FILL what you broke, e.g. Docker
Desktop's company stack stopped so `db` does not resolve):

```
FILL: paste the ALERTS.log line here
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
| 1. Poison row inserted | FILL: output of `poison_row.py insert` (order_id 999999999) |
| 2. DAG run for that period | FILL: run id |
| 3. Which test failed | FILL: e.g. `not_null_stg_orders_buyer_id`, "Got 1 result, configured to fail if != 0" |
| 3. Did the run go red? | FILL: `quality_gate_silver` failed after 3 attempts; `build_gold` upstream_failed |
| 3. Did the alert arrive? | FILL: the ALERTS.log line |
| 4. What reached the marts | FILL: `SELECT COUNT(*) FROM g08_gold.fct_order_items WHERE order_id = 999999999` → 0 rows; `fct_order_items` last modified FILL (before the drill) |
| 5. Poison row deleted | FILL: output of `poison_row.py remove`, then a green run |

Check on the marts, run after the red run:

```sql
SELECT COUNT(*) AS poison_in_gold
FROM `data-engineering-i1.g08_gold.fct_order_items`
WHERE order_id = 999999999;
```

FILL: one or two sentences. If it is 0, say so and say why (the gate is a lock
because gold depends on it). If it is not 0, the gate was an alarm: say so.

## 5 · A back-fill we actually ran

**Range**: FILL, e.g. 2026-11-18 to 2026-11-20 (3 runs).

**Prediction, written before running it** (FILL the two numbers first):

```powershell
# where the shared cursor stands
gcloud storage cat gs://data-engineering-i1-g08/_state/connector/orders.json
# how many orders the local source holds beyond it (replace the two values)
docker exec albert-marketplace-db-1 psql -U postgres -d marketplace -c "SELECT count(*) FROM orders WHERE (order_date, order_id) > ('<cursor date>', <cursor id>);"
```

- The cursor stands at FILL, and the source holds FILL orders beyond it.
- So the **first** run extracts those FILL orders (and their lines); the second
  and third extract **0**, because the cursor has moved and the jobs do not
  read the interval (section 2). Each of the 3 runs writes **7 new snapshots**
  (21 folders), identical in content.
- Gold: `fct_order_items` gains the lines of the FILL new orders (after twin
  removal) on run 1, then **identical row counts on runs 2 and 3**: three days
  that look the same.

```powershell
docker compose exec airflow-scheduler airflow backfill create --dag-id group8_daily --from-date 2026-11-18 --to-date 2026-11-20 --dry-run
docker compose exec airflow-scheduler airflow backfill create --dag-id group8_daily --from-date 2026-11-18 --to-date 2026-11-20
```

Dry run listed: FILL (paste).

| | Run 2026-11-18 | Run 2026-11-19 | Run 2026-11-20 |
|---|---|---|---|
| new `orders` rows extracted (`extract_tables` log: "orders ... N new rows") | FILL | FILL | FILL |
| new `order_items` rows extracted | FILL | FILL | FILL |
| snapshots written (7 expected) | FILL | FILL | FILL |

| | Before the back-fill | After the 3 runs |
|---|---|---|
| `g08_bronze.orders_external` rows | FILL | FILL |
| `g08_gold.fct_order_items` rows | FILL | FILL |
| `g08_gold.fct_daily_demand` rows | FILL | FILL |

```sql
SELECT 'fct_order_items' t, COUNT(*) n FROM `data-engineering-i1.g08_gold.fct_order_items`
UNION ALL SELECT 'fct_daily_demand', COUNT(*) FROM `data-engineering-i1.g08_gold.fct_daily_demand`
UNION ALL SELECT 'orders_external', COUNT(*) FROM `data-engineering-i1.g08_bronze.orders_external`;
```

**Prediction against reality**: FILL. If they differ, why. One thing we expect
to move even with 0 new orders: the snapshots come from this laptop's copy of
the shop, which is not the copy the 2026-11-03 snapshot came from (this one
holds 222,841 orders, the group's bronze 226,725), so `dim_country` and the
number of order lines with no country can change on run 1. If they do, that is
the explanation; if they do not, say so.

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
