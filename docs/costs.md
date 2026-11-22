# Costs

> L09 sections first (1 to 6); the L02 measurements follow, unchanged.
> Every figure was measured on our project on 2026-11-22, with the command
> next to it.

## 1 · Label convention (L09)

Four keys, on every resource in [`infra/terraform/`](../infra/terraform/):

| Key | Values | Why it exists | Set where |
|---|---|---|---|
| `team` | `g08` | the project is shared by the whole course: this is the only way to tell our line of the bill from group 2's | provider `default_labels` (every resource, nobody can forget it) |
| `component` | `bronze`, `warehouse`, `silver`, `gold`, `tfstate` | the question we will actually ask: which layer costs what. A layer is also what we would switch off or shrink | per resource, `main.tf` |
| `owner` | `rajesy`, `ugo`, `clemence` | who answers for that line when it grows. A person, not a team: a team never answers | per resource, `main.tf` |
| `managed-by` | `terraform`, `hand` | a resource **without** `terraform` was made by hand: the label is how we find the next undeclared resource | provider `default_labels` |

Not a key, on purpose: `env` (we have one environment), `cost-center` (no
budget holder above the three of us). Lowercase only: Google refuses capitals
in label values.

**Labels apply forward only.** A label is copied onto billing lines from the
moment it is set: **2026-11-22, 02:01 UTC** (the `terraform apply` below).
Every cost before that moment is unlabelled, and stays so: the whole of L02 to
L08, and the night of 21 to 22 November (section 4).

**What is already unattributable, said plainly:**

- **BigQuery queries, our largest line** (section 4). Dataset labels attribute
  storage, not queries: a query is billed to the *job*, and a job's labels are
  set by whoever runs it. Our jobs carry none (dbt, `bq`, the DAG). The only
  attribution available is by **user** (`INFORMATION_SCHEMA.JOBS_BY_USER`),
  and since L07 every scheduled job runs as one member's login, so even that
  says "Clémence's laptop", not "silver" or "gold".
- **The state bucket** `data-engineering-i1-g08-tfstate`, made by hand and
  outside Terraform: labelled by hand with the same keys and
  `managed-by=hand` (2026-11-22).
- **Our images** in `dataeng` (Artifact Registry): the repository is the
  teaching team's; we cannot label it, and images carry no billing labels.
- **The policy-tag taxonomy** (L10): Data Catalog taxonomies take no labels.

## 2 · Applied through Terraform

```
$ terraform plan
  + "team"      = "g08"
  + "component" = "bronze"
  + "owner"     = "rajesy"
  ... (the same four keys on each of the five resources)
Plan: 0 to add, 5 to change, 0 to destroy.
$ terraform apply
Apply complete! Resources: 0 added, 5 changed, 0 destroyed.
$ terraform plan
No changes. Your infrastructure matches the configuration.
$ gcloud storage buckets describe gs://data-engineering-i1-g08 --format="value(labels)"
component=bronze;managed-by=terraform;owner=rajesy;team=g08
$ gcloud storage buckets update gs://data-engineering-i1-g08-tfstate --update-labels="team=g08,component=tfstate,owner=clemence,managed-by=hand"
  Completed 1
```

## 3 · A budget alert, and what it does not do

**First choice: a Cloud Billing budget on the project, refused.** Our login
can read which billing account pays for the project
(`gcloud billing projects describe data-engineering-i1` → `billingAccounts/0192F3-…`),
but not create a budget on it:

```
$ gcloud billing budgets create --billing-account=0192F3-… --display-name="g08 data platform" \
    --budget-amount=5USD --filter-projects=projects/data-engineering-i1 \
    --threshold-rule=percent=0.5 --threshold-rule=percent=1.0
API [billingbudgets.googleapis.com] not enabled on project [data-engineering-i1]. Would you like to enable and retry? y
ERROR: (gcloud.billing.budgets.create) PERMISSION_DENIED: Permission denied to enable service [billingbudgets.googleapis.com]
  permission: serviceusage.services.enable
```

Enabling an API is a project-level decision, kept by the teaching team, as
lesson 10 explains. We asked the teaching team whether a budget exists on the
project and whether our address can be added to its recipients: no answer yet
(2026-11-22); recorded here when it comes.

**What we built instead: the alert we can own.** The DAG
[`group8_cost_guard`](../orchestration/dags/group8_cost_guard.py), daily at
06:30 UTC, sums `total_bytes_billed` over the last 24 h in
`INFORMATION_SCHEMA.JOBS_BY_USER` and **fails above 5 GiB**. The failure goes
through the pipeline's `on_failure_callback` to **Clémence Marco**
(`C:\de\l07\logs\ALERTS.log`, and the group channel when the webhook is set).

**Seen firing, for real** (its first run, 2026-11-22, not a staged test: the
night's fire drill and back-fill had run the pipeline about ten times):

```
09:27:59 bytes billed in the last 24 h: 7928283136 (threshold 5368709120)
09:27:59 OVER BUDGET: 7928283136 bytes billed in 24 h. This alert does not stop anything: find the job in INFORMATION_SCHEMA.JOBS_BY_USER.
2026-11-22T09:27:59.528645+00:00 [group8] FAILED group8_cost_guard.bytes_billed_last_24h | run scheduled__2026-11-22T06:30:00+00:00 | ... | runbook: docs/runbooks/failed-run.md
```

**What it does not do: it does not stop anything.** It reads what has already
been billed: the 7.4 GiB had been spent before the alert existed. What stops a
single query is the 100 MiB cap (ADR-0004), and nothing stops many small ones.

## 4 · Our largest cost, its SKU, and its shape

**Source.** We found no billing export table we can read, so, as the brief
allows: `INFORMATION_SCHEMA.JOBS_BY_USER` for queries (the scheduler's login,
which runs every pipeline job), and sizes for storage. Both omit days on
which nothing ran. `INFORMATION_SCHEMA.TABLE_STORAGE` is not enabled on the
project (enabling it needs `bigquery.config.update`, which we do not hold), so
table sizes come from `__TABLES__`.

**In money it is all zeros**, inside the free tiers (1 TiB of queries and
10 GiB of BigQuery storage a month, 0.5 GiB of Artifact Registry). So, in
units, measured 2026-11-22:

| Line | SKU (Google's name) | Measured | At list price |
|---|---|---|---|
| **Queries** | BigQuery *Analysis* (on demand, europe-west1) | **684 jobs, 2.909 GiB processed, 6.474 GiB billed** on 2026-11-22 (until 09:27 UTC) | 6.474 GiB × $7.50/TiB = **$0.047** for the day |
| Bucket | Cloud Storage *Standard Storage Belgium* (then Nearline by lifecycle) | 1,006,741,785 bytes = **0.94 GiB** (`gcloud storage du -s`), of which `bronze/connector/product/` alone 84.8 MiB | 0.94 × $0.020 = $0.019 / month |
| BigQuery tables | BigQuery *Active Logical Storage* | `g08_warehouse` 357.2 MiB (13 tables), `g08_gold` 34.5 MiB (5 tables) | free under 10 GiB |
| Images | Artifact Registry *Storage* | 3 releases of ours (2 transform, 1 ingestion) + 1 probe | shared free 0.5 GiB |

```
$ bq query "SELECT DATE(creation_time) day, COUNT(*) jobs, ... FROM `region-europe-west1`.INFORMATION_SCHEMA.JOBS_BY_USER ..."
| 2026-11-22 | 684 | 2.909 | 6.474 |
```

**Largest: BigQuery Analysis, queries.**

**Its shape: a floor, not the data.** 6.474 GiB billed for 2.909 GiB read:
**2.2 times more billed than read**. Each query is billed at least 10 MiB
whatever it reads, and one `dbt build` of the platform is about 98 queries
(16 models, the tests and dbt's own metadata queries: 684 jobs over the 7 full
pipeline runs of the night), so **a run costs about 0.9 GiB billed even when it
reads kilobytes**. Day to day, a scheduled pipeline is shape 4, *the thing
nobody turned off*: flat, every day, the same. 2026-11-22 itself is a **spike**
(shape 1) that we caused: the fire drill, its retries and the back-fill ran the
pipeline about ten times in a night; the cost guard caught it (section 3).
One day of data is not enough to see the flat line yet; the next weeks will.

**The growing line** is storage, shape 2, *storage that only grows*: every
run writes 7 full snapshots and nothing deletes them. The bucket went from
0.091 GiB at L02 to **0.94 GiB** today; `product` snapshots alone are
84.8 MiB after about a dozen runs (~6.8 MB a run). Not the biggest line, the
one that never comes down: the lecture's "the biggest line is often correct;
the growing line rarely is".

## 5 · One optimisation, with a before and an after

**What we measured**: bytes processed by the ML team's daily read, one day of
demand from `g08_gold.fct_daily_demand`, cache off, real runs (not dry runs):

```sql
SELECT p_id, country, units_sold
FROM `data-engineering-i1.g08_gold.fct_daily_demand`
WHERE order_date = '2026-09-15';
```

then `total_bytes_processed` and `total_bytes_billed` of that job in
`INFORMATION_SCHEMA.JOBS_BY_USER`.

**The change**: `fct_daily_demand` partitioned by month of `order_date` and
clustered on `p_id`
([`fct_daily_demand.sql`](../transform/models/marts/fct_daily_demand.sql)),
the layout L04 measured on `order_items`. Released as
**`group8-transform:2026-11-22-ec8723f`** (new tag, never re-pushed, ADR-0006;
digest `sha256:fe2fa9043797…`), written into the DAG and the README in the
same pull request; first run on it `manual__2026-11-22T09:14:40` (green).

| | Bytes processed | Bytes billed |
|---|---|---|
| **Before**, 2026-11-22 02:02 UTC (unpartitioned table) | **7,650,327** | 10,485,760 |
| **After**, 2026-11-22 09:31 UTC (monthly partitions, clustered on `p_id`) | **354,257** | 10,485,760 |
| **Ratio** | **21.6×** fewer bytes read | unchanged |
| At $7.50/TiB, on bytes processed | $0.0000522 → $0.0000024 per read | |

**Bytes billed did not move**, and we say it: both reads are under BigQuery's
10 MiB minimum, so both are billed 10 MiB. The saving is in units, the part
that scales: at a hundred times our volume (765 MB a read) the same read would
cross the floor, and 21.6× is what would remain. In money, today, it is zero.

**What would have told us we were wrong**: the ML feed reading **all of
history** every day instead of one day. A query without a filter on
`order_date` opens every partition, and the "after" is the "before" (the 1.0×
L04 measured for whole-history queries, warehouse-tuning.md Q3). We check it
the day the feed's query changes: a dry run on it must show a fraction of the
table, not the table.

## 6 · The ledger

One row per resource we own. Prices read on **2026-11-21** from Google's
pricing pages (Cloud Storage: europe-west1 table; BigQuery: on-demand and
storage sections; Artifact Registry: storage). Volumes measured 2026-11-22.

| Resource | What drives its cost | Published unit price (read 2026-11-21) | Volume | Estimate / month |
|---|---|---|---|---|
| `gs://data-engineering-i1-g08` (bronze) | GiB stored (Standard, Nearline after 30 days); 7 snapshots + incremental files written per run; reads by BigQuery external tables | Standard $0.020/GB-month, Nearline $0.010; Class A $0.005/1,000 ops, Class B $0.0004/1,000 | 0.94 GiB, growing ~50 MB a run | $0.019 storage + < $0.01 operations |
| `gs://data-engineering-i1-g08-tfstate` | KB of state, a few versions | same | < 1 MB | ~$0 |
| `g08_bronze` | nothing stored; every read is a query over the bucket | (queries line) | 0 | $0 |
| `g08_warehouse` | 13 native tables + 2 materialised views from L04, **read by nothing since L05** | Active logical storage: first 10 GiB/month free; $0.023/GiB-month in the page's us-central1 example (europe-west1 to check) | 357.2 MiB | free tier ($0.008 at list): the first candidate for deletion |
| `g08_silver` | views: nothing stored; each read recomputes from bronze | (queries line) | 0 | $0 |
| `g08_gold` | 5 tables rebuilt each run | as above | 34.5 MiB | free tier |
| BigQuery queries (all datasets) | bytes billed: ~98 queries per pipeline run, each billed ≥ 10 MiB | on demand, first 1 TiB/month free, then $7.50/TiB in europe-west1 (ADR-0004; the page's headline US price is $6.25) | ~0.9 GiB billed a run, ~27 GiB a month at one run a day | free tier; $0.20 at list price |
| Images in `dataeng` (`group8-ingestion`, `group8-transform` ×2, 1 probe) | GiB stored, one per release kept (ADR-0006) | first 0.5 GiB free (per billing account, shared by the course), then $0.10/GiB-month | ~0.4 GiB a release pair | shared free tier |
| Policy-tag taxonomy (L10) | none known | no separate charge known to us (to confirm on the Dataplex pricing page) | 1 taxonomy, 2 tags | $0 |
| Airflow, company PostgreSQL | a laptop | — | — | $0 in the cloud: what the tasks send to Google is ingress (free) |

**Total today: $0**, everything inside the free tiers. **At list price: about
$0.25 a month** at one run a day, of which $0.20 is queries, and $0.20 of that
is the 10 MiB floor rather than our data.

## 7 · L02: prices and bronze from the legacy export (unchanged)

### Prices used

Google Cloud Storage, `europe-west1`, as quoted in the course's lesson 2
(read from Google's pricing page on 2026-09-19). **Re-read on 2026-11-21:
unchanged** for the four storage classes (section 6).

| | Price |
| --- | --- |
| Standard | $0.020 per GiB-month |
| Nearline | $0.010 per GiB-month |
| Coldline | $0.004 per GiB-month |
| Archive | $0.0012 per GiB-month |
| Class A operations (write, list) | $0.005 per 1,000 |
| Class B operations (read) | $0.0004 per 1,000 |
| Egress to the internet (first 10 TiB) | $0.12 per GiB |

### L02: bronze from the legacy export (measured 2026-10-31)

- `gs://data-engineering-i1-g08/bronze/legacy_csv/`: **97,749,829 bytes = 0.091 GiB**
  (`gcloud storage du -s`), **111 objects** (27 tables; `orders`, `payment` and
  `subscription` split by `year=/month=`).

| Item | Calculation | Cost |
| --- | --- | --- |
| Storage, first 30 days (Standard) | 0.091 GiB × $0.020 | **$0.0018 / month** |
| Writing it once | 111 PUTs × $0.005 / 1,000 | $0.0006, once |
| Reading all of it once | 111 GETs × $0.0004 / 1,000 | $0.00004 per full read |
| Downloading all of it to a laptop | 0.091 GiB × $0.12 | $0.011 per download |

After the lifecycle rule (`infra/lifecycle.json`) the same data costs
$0.0009 / month in Nearline (day 30), $0.0004 in Coldline (day 90) and
$0.0001 in Archive (day 365). Cold classes add a retrieval fee and a minimum
storage duration: an object rewritten before 30, 90 or 365 days is billed
for the rest of that period anyway.

**Total today: well under one cent a month.** Storage is not where this
platform's cost will come from.

### If the data were a hundred times larger

- **Storage** scales linearly: 9.1 GiB × $0.020 = **$0.18 / month** in Standard.
- **Operations do not**, as long as the layout stays the same: still 111
  objects, each a hundred times bigger, so writing it is still $0.0006. Bigger
  files are what the layout wants: today most of our files are far below the
  "few hundred megabytes" the course recommends.
- **Egress** becomes the meter to watch: one full download is **$1.09**, and a
  service outside `europe-west1` reading it daily would pay that every day.
- What would make it expensive is **the layout, not the size**: partitioning by
  day *and* product would multiply the object count (and the operations bill)
  without adding a byte of data.
