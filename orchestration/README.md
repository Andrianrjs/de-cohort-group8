# Orchestration

Arrived in **L07 · Airflow**: one DAG, [`dags/group8_daily.py`](dags/group8_daily.py),
that runs the L06 images every day at 03:00 UTC, in order, with retries and a
failure alert, and a quality gate that keeps bad bronze data out of gold.

```
extract_tables  ->  repoint_snapshots  ->  quality_gate_silver  ->  build_gold
(ingestion image)   (google/cloud-sdk)     (dbt build silver)       (dbt build marts)
```

- What each task writes and why running it twice is safe, the fired gate, the
  back-fill: [`docs/orchestration.md`](../docs/orchestration.md).
- The decision behind reruns: [ADR-0007](../docs/adr/0007-idempotency.md).
- When it fails: [`docs/runbooks/failed-run.md`](../docs/runbooks/failed-run.md).

## Where it runs

On one member's laptop (Clémence's, Windows, Docker Desktop), with the course's
Airflow 3.3.2 quick-start: `docker-compose.yaml` from airflow.apache.org, plus
the course's `Dockerfile` (adds `apache-airflow-providers-docker==4.5.9`) and
`docker-compose.override.yaml` (the Docker socket on the scheduler and the
worker, `HOST_DIR` and `GCLOUD_DIR` passed through). Those three files are the
course's, kept in its labs repository (`l07-airflow/`), not copied here.

The DAG folder Airflow reads is `C:\de\l07\dags`. This repository's
`orchestration/dags/` is the source of truth: copy the file across after every
merge.

```powershell
Copy-Item orchestration\dags\group8_daily.py C:\de\l07\dags\
```

`.env` next to the compose files (never committed; `.gitignore` blocks it):

```
AIRFLOW_UID=50000
HOST_DIR=C:/de/l07
GCLOUD_DIR=C:/Users/<you>/AppData/Roaming/gcloud
```

## Before the first run

1. The company stack is up, so `db` resolves on `albert-marketplace_default`:
   `docker compose up -d db kafka` in the company repository's folder.
2. Both images are on the machine (the DAG never pulls them: no registry login
   inside Airflow): `docker pull` the two tags named in the DAG.
3. `gcloud auth application-default login` is less than a few days old: the
   tasks use that file, read-only.
4. Airflow is up: `docker compose up -d` in `C:\de\l07`, seven services healthy,
   `localhost:8080`.

## Run it

- Scheduled: unpause `group8_daily` in the UI; it runs daily at 03:00 UTC.
- By hand: the ▶ button on the DAG, or
  `docker compose exec airflow-scheduler airflow dags trigger group8_daily`.
- One task, outside the scheduler, to debug:
  `docker compose exec airflow-scheduler airflow tasks test group8_daily extract_tables 2026-11-21`.
