"""group8_cost_guard: the budget alert we can own (L09).

A Cloud Billing budget needs a role on the billing account, which no student
has (docs/costs.md, section 3, with the refusal). This DAG is the alert we can
build ourselves: once a day it adds up the bytes BigQuery BILLED to the
scheduler's login over the last 24 hours and fails if that is above the
threshold. The failure goes through the same on_failure_callback as the
pipeline (ALERTS.log, webhook), to the same person.

What it does NOT do: it does not stop anything. It reads what was already
spent; a runaway query has run and been billed by the time this fires. The
per-query cap (100 MiB, ADR-0004) is what stops a single query.

Threshold: 5 GiB billed per day. A normal day is one pipeline run, about
0.9 GiB billed (docs/costs.md, section 4: ~98 queries per run, each billed at
least 10 MiB), so 5 GiB is five normal days in one, and still only ~15% of the
free TiB a month if it happened every day. First run, 2026-11-22: 7.4 GiB
after a night of fire drill and back-fill, and it fired.
"""

import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG

from group8_daily import CLOUD_SDK_IMAGE, COMMON, PROJECT, alert, gcloud_mount

THRESHOLD_BYTES = 5 * 1024**3  # 5 GiB

CHECK = """
set -euo pipefail
cp -r /gcloud-ro /tmp/gcloud
export CLOUDSDK_CONFIG=/tmp/gcloud
export CLOUDSDK_CORE_PROJECT=__PROJECT__
billed=$(bq --location=europe-west1 query --use_legacy_sql=false --format=csv --maximum_bytes_billed=104857600 \
  "SELECT IFNULL(SUM(total_bytes_billed), 0) FROM \\`region-europe-west1\\`.INFORMATION_SCHEMA.JOBS_BY_USER
   WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)" | tail -n 1)
echo "bytes billed in the last 24 h: $billed (threshold __THRESHOLD__)"
if [ "$billed" -gt __THRESHOLD__ ]; then
  echo "OVER BUDGET: $billed bytes billed in 24 h. This alert does not stop anything: find the job in INFORMATION_SCHEMA.JOBS_BY_USER."
  exit 1
fi
""".replace("__PROJECT__", PROJECT).replace("__THRESHOLD__", str(THRESHOLD_BYTES))

with DAG(
    dag_id="group8_cost_guard",
    description="Daily: fail (and alert) if BigQuery billed more than 5 GiB in 24 h.",
    schedule="30 6 * * *",  # after the 03:00 pipeline run
    start_date=pendulum.datetime(2026, 11, 15, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={
        "owner": "clemence",
        # No retry: re-reading the same 24 hours gives the same number.
        "retries": 0,
        "on_failure_callback": alert,
    },
    tags=["group8", "l09", "finops"],
) as dag:
    DockerOperator(
        task_id="bytes_billed_last_24h",
        image=CLOUD_SDK_IMAGE,
        entrypoint="/bin/bash",
        command=["-c", CHECK],
        network_mode="bridge",
        mounts=[gcloud_mount],
        **COMMON,
    )
