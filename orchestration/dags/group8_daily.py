"""group8_daily: the whole platform, once a day, with nobody at the keyboard.

    extract_tables  ->  repoint_snapshots  ->  quality_gate_silver  ->  build_gold

1. extract_tables       the L03 connector (ingestion image, L06): 2 incremental
                        streams + 7 full-refresh snapshots into bronze.
2. repoint_snapshots    points the 5 full-refresh external tables of g08_bronze
                        at the newest COMPLETE snapshot (the one with _SUCCESS).
                        Until L07 a person edited warehouse/01_external_tables.sql
                        by hand after every connector run (warehouse-tuning.md, s.1).
3. quality_gate_silver  dbt build on silver only (staging + intermediate): every
                        silver model is rebuilt AND tested. One failing test makes
                        this task fail, so build_gold never starts: bad bronze data
                        cannot reach the marts (docs/orchestration.md, section 4).
4. build_gold           dbt build on the marts, with their own tests.

Every writing task, and why running it twice is safe: docs/orchestration.md.
The decision behind it: docs/adr/0007-idempotency.md.
When it fails: docs/runbooks/failed-run.md.

This file holds structure only. No pandas, no query, no network call at import
time: the dag-processor re-parses it every 30 seconds.

Environment (from docker-compose.override.yaml, see orchestration/README.md):
  GCLOUD_DIR  the HOST folder that holds the gcloud login
              (Windows: C:/Users/<you>/AppData/Roaming/gcloud). The Docker daemon
              that starts the task containers runs on the host, so every mount
              source is a host path, not a path inside Airflow.
Airflow Variable (optional, Admin > Variables, never in git):
  alert_webhook_url  a Slack or Discord incoming-webhook URL. Without it, alerts
                     still land in logs/ALERTS.log and in the task log.
"""

import json
import os
import urllib.request
from datetime import datetime, timezone

import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG
from docker.types import Mount

# --------------------------------------------------------------------------
# Releases. A tag is written here and nowhere else (ADR-0006): changing it is a
# pull request, and rolling back is putting the previous tag back.
# --------------------------------------------------------------------------
REGISTRY = "europe-west1-docker.pkg.dev/data-engineering-i1/dataeng"
INGESTION_TAG = "2026-11-18-a6db6ab"
TRANSFORM_TAG = "2026-11-22-ec8723f"
INGESTION_IMAGE = f"{REGISTRY}/group8-ingestion:{INGESTION_TAG}"
TRANSFORM_IMAGE = f"{REGISTRY}/group8-transform:{TRANSFORM_TAG}"
# Google's image, pinned by digest: ":slim" alone moves like "latest" does.
CLOUD_SDK_IMAGE = (
    "google/cloud-sdk:slim@sha256:7b17fd1cd4260d555dff872b386a06d6f75ef04c4e7fa7510eb3d6046d4b9c67"
)

PROJECT = "data-engineering-i1"
BUCKET = "data-engineering-i1-g08"
# The company stack's Docker network, so that the hostname `db` resolves.
SOURCE_NETWORK = "albert-marketplace_default"

GCLOUD_DIR = os.environ["GCLOUD_DIR"]

# The gcloud folder, read-only: a task has no business editing it. Our two
# images only read the credential file in it; gcloud and bq need the whole
# folder and get a writable copy in /tmp (REPOINT below).
gcloud_mount = Mount(source=GCLOUD_DIR, target="/gcloud-ro", type="bind", read_only=True)

GOOGLE_ENV = {
    "GOOGLE_APPLICATION_CREDENTIALS": "/gcloud-ro/application_default_credentials.json",
    "GOOGLE_CLOUD_PROJECT": PROJECT,
}
# The run's interval, from the run and never from the clock. Passed to every
# task so the container log says which period it was started for. Our jobs do
# not slice on it (cursor and snapshot based): docs/orchestration.md, section 2.
RUN_ENV = {
    "RUN_INTERVAL_START": "{{ data_interval_start | ds }}",
    "RUN_INTERVAL_END": "{{ data_interval_end | ds }}",
    "AIRFLOW_RUN_ID": "{{ run_id }}",
}

COMMON = dict(
    docker_url="unix://var/run/docker.sock",
    auto_remove="success",  # keep a failed container for inspection
    mount_tmp_dir=False,  # no host temp dir: it does not exist on Windows hosts
    force_pull=False,  # images are pulled once by hand (README); no registry login here
)


def alert(context):
    """on_failure_callback: runs once, after the LAST retry has failed.

    Not on_retry_callback, which fires on every attempt: an alert that rings on
    every network blip is an alert people stop reading.
    """
    ti = context["ti"]
    message = (
        f"[group8] FAILED {ti.dag_id}.{ti.task_id} | run {ti.run_id} | "
        f"attempt {ti.try_number} | interval {context.get('data_interval_start')} | "
        f"log {getattr(ti, 'log_url', 'see Airflow UI')} | "
        "runbook: docs/runbooks/failed-run.md"
    )
    line = f"{datetime.now(timezone.utc).isoformat()} {message}\n"
    print(line)  # also in the task log
    try:
        # logs/ is mounted from the host: C:\de\l07\logs\ALERTS.log
        with open("/opt/airflow/logs/ALERTS.log", "a", encoding="utf-8") as f:
            f.write(line)
    except OSError as error:
        print(f"could not write ALERTS.log: {error}")
    try:
        from airflow.sdk import Variable

        url = Variable.get("alert_webhook_url", default=None)
    except Exception:  # no Variable set, or metadata DB unreachable
        url = None
    if url:
        body = json.dumps({"content": message, "text": message}).encode()
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(request, timeout=10)
        except Exception as error:  # the alert must never hide the failure
            print(f"webhook failed: {error}")


# --------------------------------------------------------------------------
# Task 2 script. Plain string, no Jinja markers: Airflow renders `command`.
# --------------------------------------------------------------------------
REPOINT = """
set -euo pipefail
cp -r /gcloud-ro /tmp/gcloud
export CLOUDSDK_CONFIG=/tmp/gcloud
export CLOUDSDK_CORE_PROJECT=__PROJECT__
for t in review product_reviews product customer_shipping shipping_details; do
  # Only snapshots closed by _SUCCESS count: a crashed run leaves a partial one.
  done_marker=$(gcloud storage ls "gs://__BUCKET__/bronze/connector/$t/snapshot=*/_SUCCESS" | sort | tail -n 1)
  if [ -z "$done_marker" ]; then echo "$t: no complete snapshot"; exit 1; fi
  dir="${done_marker%/_SUCCESS}"
  extra=""
  if [ "$t" = "product" ]; then extra="decimal_target_types = ['NUMERIC', 'BIGNUMERIC'],"; fi
  bq --location=europe-west1 query --use_legacy_sql=false --maximum_bytes_billed=104857600 \
    "CREATE OR REPLACE EXTERNAL TABLE \\`__PROJECT__.g08_bronze.${t}_external\\`
     OPTIONS (format = 'PARQUET', $extra uris = ['$dir/*.parquet'])"
  echo "${t}_external -> $dir"
done
""".replace("__PROJECT__", PROJECT).replace("__BUCKET__", BUCKET)


with DAG(
    dag_id="group8_daily",
    description="Connector -> bronze, external tables repointed, silver gate, gold.",
    # 03:00 UTC: after the shop's quiet hours, before anyone reads gold.
    schedule="0 3 * * *",
    # The left edge of this DAG's history: a real date in the past.
    start_date=pendulum.datetime(2026, 11, 15, tz="UTC"),
    # No automatic catch-up when switched on; a back-fill is its own command.
    catchup=False,
    # Two runs at once would race on the same cursors in _state/: never.
    max_active_runs=1,
    default_args={
        "owner": "clemence",
        # 2 retries, so 3 attempts. 5 minutes apart: longer than the connector's
        # own reconnect loop (1+2+4+8 s), long enough for a restarted database.
        "retries": 2,
        "retry_delay": pendulum.duration(minutes=5),
        "execution_timeout": pendulum.duration(minutes=45),
        "on_failure_callback": alert,
    },
    tags=["group8", "l07"],
) as dag:
    extract_tables = DockerOperator(
        task_id="extract_tables",
        image=INGESTION_IMAGE,
        command=["python", "extract_tables.py"],
        network_mode=SOURCE_NETWORK,
        environment={
            # The source system's local defaults (README); typed at run time,
            # in no image and in no git-tracked secret.
            "PGHOST": "db",
            "PGPORT": "5432",
            "PGDATABASE": "marketplace",
            "PGUSER": "postgres",
            "PGPASSWORD": "postgres",
            "BRONZE_BUCKET": BUCKET,
            **GOOGLE_ENV,
            **RUN_ENV,
        },
        mounts=[gcloud_mount],
        **COMMON,
    )

    repoint_snapshots = DockerOperator(
        task_id="repoint_snapshots",
        image=CLOUD_SDK_IMAGE,
        entrypoint="/bin/bash",
        command=["-c", REPOINT],
        network_mode="bridge",
        environment=RUN_ENV,
        mounts=[gcloud_mount],
        **COMMON,
    )

    # The gate. `dbt build` rebuilds each silver model and runs its tests in
    # dependency order. --indirect-selection cautious: only tests whose every
    # parent is in silver, so no gold test runs here against yesterday's gold.
    quality_gate_silver = DockerOperator(
        task_id="quality_gate_silver",
        image=TRANSFORM_IMAGE,
        command=[
            "dbt", "build",
            "--select", "staging", "intermediate",
            "--indirect-selection", "cautious",
        ],
        network_mode="bridge",
        environment={**GOOGLE_ENV, **RUN_ENV},
        mounts=[gcloud_mount],
        **COMMON,
    )

    build_gold = DockerOperator(
        task_id="build_gold",
        image=TRANSFORM_IMAGE,
        command=["dbt", "build", "--select", "marts"],
        network_mode="bridge",
        environment={**GOOGLE_ENV, **RUN_ENV},
        mounts=[gcloud_mount],
        **COMMON,
    )

    extract_tables >> repoint_snapshots >> quality_gate_silver >> build_gold
