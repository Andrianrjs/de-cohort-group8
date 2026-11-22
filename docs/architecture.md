# Architecture

> Update this page at the end of every lesson. It is the diagram you present at
> the oral defence.

## Context

Albert's Marketplace is a European beauty marketplace whose shop, analysts and
nightly CSV export all run on one PostgreSQL database. The analysts need one
agreed revenue figure, with history, without slowing down checkout. The ML team
needs units sold per product, per country, per day, refreshed daily and tested,
to forecast demand. Daily freshness is enough for every consumer. The platform
holds EU customers' personal data, so it must comply with the GDPR: passwords
and card numbers never enter it, and access is granted per layer.

## Target architecture

```mermaid
flowchart LR
  subgraph src[Sources]
    pg[(PostgreSQL<br/>shop database)]
    cs[[Clickstream<br/>events]]
  end

  subgraph gcs[Cloud Storage: lake]
    bronze[(Bronze<br/>raw Parquet,<br/>partitioned by date)]
  end

  subgraph bq[BigQuery: warehouse]
    silver[(Silver<br/>cleaned, deduplicated,<br/>no secrets)]
    gold[(Gold<br/>star schemas,<br/>e.g. daily demand)]
  end

  pg -- "extract, secrets excluded" --> bronze
  cs -- "consume" --> bronze
  bronze -- "external tables + dbt (ELT)" --> silver
  silver -- "dbt" --> gold
  gold --> bi[Analysts / BI]
  gold --> ml[ML team<br/>demand forecast]
```

Two-tier platform on Google Cloud, chosen in [ADR-0001](adr/0001-target-architecture.md).
Ingestion tools (L03), orchestration (L07) and infrastructure as code (L08) are
added to this diagram as they are built.

## What exists today (end of L02)

```mermaid
flowchart LR
  export["Legacy CSV export<br/>27 tables, 201,520 KB<br/>on a laptop"]
  script["scripts/csv_to_parquet.py<br/>run by hand<br/>pwd, card_no, cvv never written"]

  subgraph bucket["gs://data-engineering-i1-g08, europe-west1"]
    bronze[("bronze/legacy_csv/TABLE/<br/>27 tables, 111 objects, 97.7 MB<br/>Snappy Parquet<br/>orders, payment, subscription: year=/month=")]
  end

  lc["Lifecycle: Nearline at 30 days,<br/>Coldline at 90, Archive at 365,<br/>never deleted"]
  rw["Project Owners and Editors:<br/>read, write, delete"]
  ro["Project Viewers:<br/>read"]

  export --> script
  script -- "gcloud storage rsync" --> bronze
  lc -.-> bronze
  rw -. "default bindings" .-> bronze
  ro -. "default bindings" .-> bronze
```

- **Layout:** [ADR-0002](adr/0002-bronze-layout.md). **Columns and personal
  data:** [data-dictionary.md](data-dictionary.md). **Cost:** [costs.md](costs.md),
  under one cent a month.
- **Lifecycle:** [`infra/lifecycle.json`](../infra/lifecycle.json), applied and
  checked with `gcloud storage buckets describe` on 2026-10-31.
- **Access:** [`infra/iam.md`](../infra/iam.md). Only Google's default bindings
  exist: anyone with a role on the shared project can read bronze, and Owners
  and Editors can delete it. No least-privilege binding yet.
- **Still by hand:** a person ran the conversion and the upload. Lesson 3
  replaces that arrow with three pipelines.

## What exists today (end of L03)

Three paths write into bronze without a person in the loop.

```mermaid
flowchart LR
  pg[(PostgreSQL<br/>shop database)]
  kafka[[Kafka topic<br/>clickstream]]
  subgraph gcs[gs://data-engineering-i1-g08]
    b1[bronze/postgres/orders/<br/>ingested_date=]
    b2[bronze/clickstream/<br/>dt = event_time day]
    b3[bronze/connector/TABLE/<br/>9 tables]
    st2[_state/connector/]
    st[_state/extract_orders.json]
  end
  pg -- "extract_orders.py: batch, keyset cursor, at-least-once" --> b1
  b1 -.- st
  kafka -- "consume_clickstream.py: at-least-once" --> b2
  kafka -- "invalid events, with reason" --> dlq
  pg -- "extract_tables.py: 2 incremental + 7 snapshots, at-least-once; pwd, card_no, cvv never read" --> b3
  b3 -.- st2
  ```
Delivery guarantees, failure modes and where credentials live:
`docs/ingestion-failure-modes.md`. Why each mode: ADR-0003.

## What exists today (end of L04)

Bronze stays in the bucket. BigQuery reads it through external tables, and the
working set is copied into native, partitioned tables with two materialised
views on top. Every query is capped at 100 MiB.

```mermaid
flowchart LR
  subgraph gcs["gs://data-engineering-i1-g08, europe-west1"]
    conn[(bronze/connector/TABLE/<br/>7 tables used)]
  end

  subgraph bqb["BigQuery dataset g08_bronze: external tables, no data stored"]
    ext["7 tables TABLE_external<br/>orders, order_items: every ingested_date<br/>5 others: latest snapshot only"]
  end

  subgraph bqw["BigQuery dataset g08_warehouse: native tables"]
    plain["Plain copies (the 'before')<br/>orders, order_items, review, product_reviews"]
    tuned["orders_month: partition by month<br/>order_items_month: partition by month,<br/>cluster p_id, order_date joined in"]
    mv["Materialised views<br/>daily_demand: product x day, ratio 1.14<br/>monthly_demand: product x month, ratio 2.45"]
  end

  cap["maximum_bytes_billed = 100 MiB<br/>on every query + ~/.bigqueryrc"]

  conn -- "read in place" --> ext
  ext -- "CREATE TABLE AS SELECT<br/>4 working-set tables" --> plain
  plain -- "partition + cluster" --> tuned
  tuned -- "refreshed incrementally" --> mv
  mv --> ml[ML team: daily demand]
  mv --> fin[Finance: revenue per month]
  tuned --> mkt[Marketing: well-rated products]
  cap -.-> bqw
```

- **What is loaded and why, before/after bytes, collapse ratio, query costs,
  the cap:** [warehouse-tuning.md](warehouse-tuning.md). SQL in
  [`warehouse/`](../warehouse/).
- **Pricing:** on demand, [ADR-0004](adr/0004-warehouse-pricing.md); the
  workload is about 14,000 times below the point where capacity is cheaper.
- **When a query gets slow:** [runbooks/slow-query.md](runbooks/slow-query.md).
- **Still not silver.** The native tables are copies of bronze: duplicates and
  cancelled orders are still counted, so the numbers are fast but not yet
  right. Lesson 5 builds silver and gold with dbt.

## What exists today (end of L05)

dbt builds silver and gold from the bronze external tables. Silver is views
(nothing stored), gold is tables rebuilt on every `dbt build`
([ADR-0005](adr/0005-materialisations.md)). The project is in
[`transform/`](../transform/) and runs in the course's Docker image.

```mermaid
flowchart LR
  subgraph bqb["g08_bronze: external tables (L04)"]
    src["7 sources<br/>sources.yml, freshness per table"]
  end

  subgraph bqs["g08_silver: views"]
    stg["staging: 7 stg_ models<br/>one per source, no joins,<br/>one named defect each"]
    int["intermediate: 4 int_ models<br/>twin orders removed,<br/>lines dated, country per buyer,<br/>ratings per product"]
  end

  subgraph bqg["g08_gold: tables"]
    fct["fct_order_items (order_id, p_id)<br/>fct_daily_demand (p_id, country, order_date)"]
    dim["dim_product, dim_country, dim_date"]
  end

  src --> stg --> int --> fct
  int --> dim
  fct --> ml[ML team: daily demand]
  fct --> fin[Analysts, finance: revenue]
  dim --> mkt[Marketing: well-rated products]
```

- **Defects, and the one model that fixes each:**
  [data-dictionary.md](data-dictionary.md), "Defects, and where silver handles
  them". The largest: every order of the history has a twin (111,322), removed
  in `int_orders_deduplicated`.
- **Grains and the star:** [model/star-daily-demand.md](model/star-daily-demand.md).
  Each fact states its grain and a uniqueness test holds it.
- **Acceptance criteria:** [acceptance-criteria.md](acceptance-criteria.md):
  12 checked by a test on every build, 4 named as untestable with why. Last
  `dbt build`, 2026-11-06: PASS=79 WARN=4 ERROR=0. The warnings are known
  facts of the data (no country for 78 orders, 15 lines at 0.00, 6 products
  with no name).
- **Lineage:** [lineage.md](lineage.md).
- **Still by hand:** someone types `dbt build`, so gold is as fresh as the
  last person who did, and `dbt source freshness` reports every daily source
  in error. Lesson 7 schedules it. `g08_warehouse` (L04) is no longer read by
  anything; gold replaces it.

## What exists today (end of L06)

Both jobs are images, pinned at both ends (base image by version and digest,
every direct dependency by version), running as a non-root user, with no
secret inside: `.dockerignore` at the root keeps `.env`, keys and `.git` out of
every build, and credentials are mounted read-only at run time. They live in
the course's Artifact Registry repository, tagged with build date and commit
([ADR-0006](adr/0006-image-tags.md)).

```mermaid
flowchart LR
  subgraph repo["this repository"]
    di[".dockerignore<br/>(root: every build)"]
    ingd["ingestion/Dockerfile"]
    dbtd["transform/Dockerfile"]
  end

  subgraph ar["Artifact Registry: dataeng (europe-west1, shared by the course)"]
    ingi["group8-ingestion:2026-11-18-a6db6ab<br/>114 MB, user ingest"]
    dbti["group8-transform:2026-11-18-a6db6ab<br/>289 MB, user dbt"]
  end

  ingd -- "docker build, linux/amd64" --> ingi
  dbtd -- "docker build, linux/amd64" --> dbti
  ingi -- "docker run: extract_tables.py (default),<br/>extract_orders.py, consume_clickstream.py" --> bronze[(bucket: bronze)]
  dbti -- "docker run: dbt build" --> gold[(BigQuery: g08_silver, g08_gold)]
  pg[(company PostgreSQL)] --> ingi
  adc["Google credentials<br/>mounted read-only at run time"] -.-> ingi
  adc -.-> dbti
```

- **Reproduced from nothing:** [reproduce.md](reproduce.md). The ingestion
  image was deleted, pulled back by tag and run again: 42,858 rows both times,
  same digest at push and pull. The dbt image run from the registry gives
  `PASS=79 WARN=4 ERROR=0`, as in L05.
- **How a teammate runs them:** `README.md`, "Run the jobs from their images".
- **Retention:** the release in use and the one before it. The deletion that
  enforces it was run and refused: no student role can delete in `dataeng`
  (ADR-0006, with the audit log). Our test image is still there.
- **Still by hand:** someone types `docker run`. Lesson 7 schedules exactly
  these tags.

## What exists today (end of L10)

The pipeline runs without a person (L07), the platform is declared in
Terraform (L08), its cost is attributable and watched (L09), and personal data
is classified, restricted and erasable (L10).

```mermaid
flowchart LR
  subgraph laptop["Scheduler laptop: Airflow 3.3.2 (Docker)"]
    dag["group8_daily, 03:00 UTC<br/>retries 2 x 5 min, alert on last failure"]
    guard["group8_cost_guard, 06:30 UTC<br/>alerts above 5 GiB billed / 24 h"]
    alerts["logs/ALERTS.log (+ webhook)<br/>to Clémence"]
  end

  pg[(company PostgreSQL)] --> t1
  subgraph run["group8_daily"]
    t1["extract_tables<br/>(ingestion image)"] --> t2["repoint_snapshots<br/>(cloud-sdk)"] --> t3["quality_gate_silver<br/>dbt build silver + tests"] --> t4["build_gold<br/>dbt build marts"]
  end
  dag --> run
  t1 --> bronze[(bucket: bronze<br/>Viewers removed, L10)]
  t2 --> ext["g08_bronze<br/>external tables on newest _SUCCESS"]
  t3 --> silver[(g08_silver)]
  t4 --> gold[(g08_gold<br/>fct_daily_demand partitioned, L09)]
  run -. "failure" .-> alerts
  guard -. "over budget" .-> alerts

  subgraph tf["infra/terraform (state: versioned gs://...-tfstate)"]
    res["bucket + 4 datasets, adopted<br/>labels: team, component, owner, managed-by"]
    tax["taxonomy g08-data-classes<br/>pii-identifier, unclassified-free-text"]
  end
  tax -. "column tags" .-> wh[(g08_warehouse<br/>8 columns tagged<br/>overridden by an inherited grant)]
  ci["GitHub Actions: fmt -check, validate<br/>on every PR to infra/"] -.-> tf
```

- **Orchestration, idempotency per task, the fired gate, the back-fill:**
  [orchestration.md](orchestration.md), [ADR-0007](adr/0007-idempotency.md),
  [runbooks/failed-run.md](runbooks/failed-run.md).
- **Infrastructure as code, adoption, the drift:** [infra.md](infra.md),
  [ADR-0008](adr/0008-remote-state.md).
- **Costs, labels, the budget alert, the optimisation, the ledger:**
  [costs.md](costs.md), [ADR-0009](adr/0009-cost-attribution.md).
- **Classification, access matrix, policy tags, erasure:**
  [governance.md](governance.md), [ADR-0010](adr/0010-data-classification.md),
  [runbooks/erasure.md](runbooks/erasure.md).
- **Still not solved, said plainly:** the scheduler is one laptop (off at
  03:00 means no run and no alert); `buyer_id` is still readable in silver
  views and bronze external tables; the policy tags are overridden by a
  fine-grained read permission our accounts inherit from the shared project
  (governance.md, section 3); query spend is attributable by user only.

## Layers

| Layer | What lands here | What it guarantees | Who reads it |
| --- | --- | --- | --- |
| Bronze | Every source table and event, as it arrived, as Parquet in Cloud Storage. The legacy export is partitioned by month of its business date where one exists ([ADR-0002](adr/0002-bronze-layout.md)) | Nothing that arrived is lost or changed; any later layer can be rebuilt from it. One exception: secrets (`pwd`, `card_no`, `cvv`) are never written | Target: data engineers only. **Today: every principal with a role on the project** (`infra/iam.md`) |
| Silver | Cleaned tables in BigQuery: types cast, duplicate orders removed, one row per business key | One agreed version of each fact; tested; no secrets; personal data identified | Data engineers, analysts for exploration |
| Gold | Star schemas built for a named question (first: daily demand) | Answers one named question with a stated grain; figures computed once, so every report agrees | Analysts, BI tools, ML team |

## Decisions

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](adr/0001-target-architecture.md) | Two-tier platform: raw files in Cloud Storage, modelled layers in BigQuery | Accepted |
| [0002](adr/0002-bronze-layout.md) | Bronze as Snappy Parquet, partitioned by month on the business date for `orders`, `payment` and `subscription` | Accepted |
| [0003](adr/0003-ingestion-modes.md) | Batch with a keyset cursor for orders, a hand-built connector for 9 tables, at-least-once Kafka consumer for the clickstream | Accepted |
| [0004](adr/0004-warehouse-pricing.md) | BigQuery on demand, per byte processed, with a 100 MiB cap per query | Accepted |
| [0005](adr/0005-materialisations.md) | Silver as views, gold as tables rebuilt on every run | Accepted |
| [0006](adr/0006-image-tags.md) | Images in the course's Artifact Registry, tagged with build date and commit, two releases kept | Accepted |
| [0007](adr/0007-idempotency.md) | Reruns made safe by cursors and new snapshots in bronze, replace-whole-object in BigQuery | Accepted |
| [0008](adr/0008-remote-state.md) | Terraform state in a versioned Cloud Storage bucket of our own | Accepted |
| [0009](adr/0009-cost-attribution.md) | Spend attributed by four labels on every resource, set through Terraform | Accepted |
| [0010](adr/0010-data-classification.md) | Access granted by data class, enforced with policy tags on columns | Accepted |

## Change log

| Lesson | What changed |
| --- | --- |
| L01 | First version: target architecture, medallion layers and their guarantees |
| L02 | "What exists today" diagram: the bucket, its region, layout, lifecycle and who can read it. Bronze row corrected: monthly business-date partitions, not ingestion date |
| L03 | "End of L03" diagram: three automated paths into bronze (extractor, connector, Kafka consumer) and the dead letter queue |
| L04 | "End of L04" diagram: the BigQuery datasets `g08_bronze` (external tables) and `g08_warehouse` (partitioned working set, materialised views), the byte cap, ADR-0004 |
| L05 | "End of L05" diagram: the dbt project in `transform/`, silver as views in `g08_silver`, gold as tables in `g08_gold`, ADR-0005 |
| L06 | "End of L06" diagram: both jobs as pinned, non-root images in Artifact Registry (`dataeng`), `.dockerignore`, ADR-0006 |
| L07 | `group8_daily` DAG: connector, snapshot repointing, silver quality gate, gold; retries, alert, fire drill, back-fill; ADR-0007 |
| L08 | Bucket and datasets adopted in Terraform, remote versioned state, fmt/validate in CI, a drift caught; ADR-0008 |
| L09 | Four-key label convention, cost guard DAG (budget alert we can own), `fct_daily_demand` partitioned, ledger; ADR-0009 |
| L10 | Classification of every column, access matrix, policy tags on 8 columns, Viewers removed from the bucket, erasure runbook tested; ADR-0010 |
