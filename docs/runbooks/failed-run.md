# Runbook: the daily run failed

For whoever is on call and did not build this. DAG `group8_daily`, Airflow at
`http://localhost:8080` on the scheduler laptop (`C:\de\l07`), login
`airflow` / `airflow` (local only). Owner: Clémence Marco.

## 1 · How do I know something is wrong?

- A line in **`C:\de\l07\logs\ALERTS.log`** (and in the group channel if the
  webhook Variable is set), written once per task, after its **last** attempt:

  ```
  2026-11-22T03:12:40+00:00 [group8] FAILED group8_daily.quality_gate_silver | run scheduled__2026-11-21T03:00:00+00:00 | attempt 3 | interval 2026-11-21 ... | runbook: docs/runbooks/failed-run.md
  ```
- No line does **not** prove the run happened: if the laptop or Airflow was off
  at 03:00 UTC, nothing ran and nothing alerted. Check the Runs view for a run
  dated today.
- Downstream sign: `dbt source freshness` (sources.yml) warns after 26 h and
  errors after 48 h without a connector run.

## 2 · What do I look at first?

1. UI → DAGs → `group8_daily` → **Grid**. The red square is the failed task;
   orange `upstream_failed` squares after it are consequences, not causes.
2. Click the red square → **Logs** → the last attempt. The container's own
   output is in it (connector lines, dbt's summary).
3. From the terminal, the same log: `C:\de\l07\logs\dag_id=group8_daily\run_id=<run>\task_id=<task>\attempt=3.log`.
4. A failed container is kept (`auto_remove="success"`):
   `docker ps -a --filter "status=exited"` then `docker logs <id>`.

| Failed task | Usually means |
|---|---|
| `extract_tables` | the source or the bucket |
| `repoint_snapshots` | gcloud login, or no complete snapshot |
| `quality_gate_silver` | **bad data in bronze**: a test caught it, gold was protected |
| `build_gold` | a gold test, or BigQuery (cap, permission) |

## 3 · The three things that usually broke

From our own week (L07):

| Symptom in the log | Cause | Fix |
|---|---|---|
| `could not translate host name "db"` / `connection failed (5/5)` | the company stack is down (often after a reboot, or its port 5432 taken by another project, as on 2026-11-21 with Langfuse) | `docker compose up -d db kafka` in the company repository folder; check `docker ps --filter "publish=5432"`; then clear the task (section 4) |
| `Reauthentication failed` / `invalid_grant` / `403` from GCS or BigQuery | the gcloud login the tasks mount has expired (it does, every few days) | on the laptop: `gcloud auth login` and `gcloud auth application-default login`, then clear the task |
| `No such image` / `manifest unknown` / `pull access denied` | the image tag in the DAG is not on the laptop (the DAG never pulls: no registry login inside Airflow), or it no longer exists in the registry | `docker pull <the exact tag in the DAG>`; if the registry has lost it, roll back to the previous tag (ADR-0006) by pull request |

Also seen: a `quality_gate_silver` failure on purpose, the fire drill
(docs/orchestration.md section 4). If `ALERTS.log` names order_id 999999999,
someone left the poison row in: `poison_row.py remove`.

## 4 · Is it safe to just re-run it?

**Yes, for every task, once the cause is fixed** — the mechanism per task is in
[docs/orchestration.md](../orchestration.md), section 2:

- `extract_tables`: the cursor only moves after a batch is written. A rerun
  extracts what is new since the cursor; a batch re-sent after a crash is
  deduplicated in `stg_orders` / `stg_order_items`. Never count bronze rows
  directly to report anything.
- `repoint_snapshots`, `quality_gate_silver`, `build_gold`: `CREATE OR REPLACE`
  of definitions and whole tables. Twice is the same as once.

How: UI → the failed task → **Clear** → "Downstream" ticked. Do not trigger a
new run for the same day on top of a running one: `max_active_runs=1` queues
it anyway.

**When it is NOT the right move:**

- **The gate failed (`quality_gate_silver`) and you have not read which test.**
  Re-running feeds the same bad bronze to the same test: red again. Read the
  failing test, find the bad rows in bronze, decide (fix the source, or accept
  and document as a known defect with a `warn` severity in a pull request).
  Never delete or weaken a test to get green.
- **Two runs overlapped** (someone triggered by hand while a scheduled run was
  going): both may have written snapshots; harmless, but check that only one
  run is `running` before clearing anything.
- **You do not know what the last run changed.** gold is rebuilt whole, so the
  previous gold is gone after a successful rerun; BigQuery time travel keeps it
  7 days (`FOR SYSTEM_TIME AS OF`).

## 5 · Who do I tell, and when do I stop?

- Tell **Clémence Marco** (orchestration owner) in the group channel, with the
  failed task, the first error line, and what you did.
- Tell **the ML team** if gold will be more than 48 h old when they read it:
  their forecast is built from it.
- **Stop** after one fix-and-rerun that fails again with the same error, or if
  the fix needs anything outside this list (changing a test, a model, the DAG,
  IAM). That is a pull request, reviewed, not a 3 am change.
- Data loss is not on the table: bronze is never overwritten by these tasks
  (incremental files are appended, snapshots are new folders). The worst a
  failed run does is leave gold one day old.
