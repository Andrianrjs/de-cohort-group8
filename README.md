# Albert's Marketplace data platform: group repo

This repository is your group's data platform for **Albert's Marketplace**, the
fictional European beauty marketplace of the Data Engineering & Cloud
Infrastructure course (MSA-DAT09-02, Albert School).

It starts almost empty. Every lesson adds a layer on top of the previous one. By
the end of the course it holds the platform your group defends orally:
- ingestion
- a bronze, silver and gold warehouse
- containerised jobs and orchestration
- infrastructure as code
- cost controls and a security baseline

## Team

| Name | GitHub | Role |
|---|---|---|
| Rajesy Ny Andrian Raveloarimanga | [@Andrianrjs](https://github.com/Andrianrjs) | Ingestion & bronze (L02, L03, L06 ingestion) |
| Ugo Reboullet | | Warehouse & transformation (L04, L05, L06 dbt) |
| Clémence Marco | | Orchestration, IaC & governance (L07–L10) |

## How this repo grows

| Lesson | What your group adds | Where |
|---|---|---|
| L01 · Architecture decision frame | Data-flow matrix, first ADR, architecture diagram v1, star schema sketch | `docs/` |
| L02 · Object storage foundations | Bronze layer on Cloud Storage, data dictionary v1 | `docs/` |
| L03 · Batch, streaming, CDC | Ingestion pipelines | `ingestion/` |
| L04 · SQL warehouses | Warehouse tables, three costed queries | `docs/` |
| L05 · dbt and the medallion pattern | Silver and gold models, tests | `transform/` |
| L06 · Packaging data jobs | Dockerfiles for the ingestion job and dbt | `ingestion/`, `transform/` |
| L07 · Airflow | A scheduled DAG | `orchestration/` |
| L08 · Terraform | The platform as code, `terraform plan` in CI | `infra/`, `.github/workflows/` |
| L09 · FinOps | Labels, a budget alert, one measured optimisation | `infra/`, `docs/` |
| L10 · Security and governance | Least-privilege access, PII redaction, data classification | `infra/`, `transform/`, `docs/` |

Starter files for later lessons arrive as **pull requests** opened by the
teaching team. Review and merge them like any other change.

## How we work

- **Every change goes through a pull request,** reviewed by another member
  before it reaches `main`.
- **One decision, one ADR** in `docs/adr/`. Every member writes at least one. At
  the oral defence, each of you defends a technical choice unprepared.
- **The commit history is graded.** Commit in small steps, with messages that
  say why.
- **Never commit secrets:** no `.env` files, no service-account keys.
  `.gitignore` blocks the usual names; it cannot catch everything.
- **Keep `docs/architecture.md` current.** It is the diagram you present at the
  defence.

## Layout

```
docs/
  architecture.md    target architecture and medallion layers
  data-flows.md      data-flow matrix
  adr/               architecture decision records
  model/             dimensional model sketches
ingestion/           from L03
transform/           from L05 (dbt project)
orchestration/       from L07
infra/               from L08
```

## Run the jobs from their images (L06)

Every job is an image in the course's Artifact Registry. You need **Docker
Desktop, running**, and a Google account with access to `data-engineering-i1`.
No Python, no dbt, no clone of this repository.

The releases in use (tags explained in
[ADR-0006](docs/adr/0006-image-tags.md)):

| Job | Image |
| --- | --- |
| Ingestion | `europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab` |
| dbt (silver, gold, tests) | `europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-transform:2026-11-18-a6db6ab` |

The commands are for macOS, Linux and Git Bash. In Windows PowerShell, replace
`$HOME` with `$env:USERPROFILE` and `\` at line ends with a backtick.

The images are built for `linux/amd64` (Windows and Intel laptops, and the
scheduler). On a Mac with Apple silicon, `--platform linux/amd64` in the
commands below is what makes them pull and run (through emulation); without
it the pull fails with `no matching manifest for linux/arm64/v8`.

### 1. Google sign-in (once per machine)

With the `gcloud` CLI installed (course setup), run these two:

```bash
gcloud auth login                      # you, for the registry
gcloud auth application-default login  # the jobs, for BigQuery and Cloud Storage
```

No `gcloud` on the machine? Run it from its official image, which saves the
same files in the same folder (Windows: `$env:APPDATA\gcloud` instead of
`$HOME/.config/gcloud`):

```bash
docker run --rm -it -v "$HOME/.config/gcloud:/root/.config/gcloud" \
  gcr.io/google.com/cloudsdktool/google-cloud-cli:588.0.0-stable \
  gcloud auth application-default login --no-launch-browser
```

### 2. Let Docker pull from the registry (once per machine)

```bash
gcloud auth configure-docker europe-west1-docker.pkg.dev
```

### 3. Pull and run

```bash
REPO=europe-west1-docker.pkg.dev/data-engineering-i1/dataeng
docker pull --platform linux/amd64 $REPO/group8-transform:2026-11-18-a6db6ab
docker run --rm --platform linux/amd64 \
  -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" \
  -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json \
  $REPO/group8-transform:2026-11-18-a6db6ab
```

It runs `dbt build`: 16 models and 67 tests in `g08_silver` and `g08_gold`,
in about a minute, and ends with `Done. PASS=79 WARN=4 ERROR=0` (the four
warnings are known facts of the data, `docs/architecture.md`, end of L05).
Another dbt command goes after the image
name, e.g. `... group8-transform:2026-11-18-a6db6ab dbt source freshness`.

The ingestion image needs the company's PostgreSQL (its `compose.yaml`, from
the course site, running) and the bronze bucket. The container joins the
source's Docker network, whose name Compose builds from the folder
`compose.yaml` was started in, so look it up first:

```bash
docker network ls                    # the one ending in _default, e.g. albert-marketplace_default
docker compose ps --services         # run next to compose.yaml: the Postgres service name is PGHOST
NETWORK=albert-marketplace_default   # replace with yours
REPO=europe-west1-docker.pkg.dev/data-engineering-i1/dataeng
docker run --rm --platform linux/amd64 --network $NETWORK \
  -e PGHOST=db -e PGPORT=5432 -e PGDATABASE=marketplace -e PGUSER=postgres -e PGPASSWORD=postgres \
  -e BRONZE_BUCKET=data-engineering-i1-g08 \
  -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" \
  -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json \
  $REPO/group8-ingestion:2026-11-18-a6db6ab
```

That runs `extract_tables.py` (the connector, all 9 streams). For the other
jobs, put the command after the image name: `python extract_tables.py
--dry-run`, `python extract_orders.py`, or `python consume_clickstream.py`
(add `-e KAFKA_BOOTSTRAP=kafka:9092`). The passwords above are the source
system's local defaults; they are typed at run time and are in no image.

### Build a new release

From the repository root (so that `.dockerignore` applies), on a clean
checkout of the commit you release:

```bash
TAG=$(date +%F)-$(git rev-parse --short HEAD)   # build date and commit
docker build --platform linux/amd64 -f transform/Dockerfile -t $REPO/group8-transform:$TAG .
gcloud artifacts docker tags list $REPO/group8-transform   # the tag must not exist yet
docker push $REPO/group8-transform:$TAG
```

Then update the table above in the same pull request, and apply the retention
policy of [ADR-0006](docs/adr/0006-image-tags.md). The proof that an image
pulled back is the one pushed is in [`docs/reproduce.md`](docs/reproduce.md).

## Data

The source system is Albert's Marketplace's company repo (link on the course
site). Its data is synthetic or derived from public datasets; its licence and
attribution are stated there.

## Ownership

**No licence is granted for this repository.**
- **The template:** this README, the `docs/` templates and the folder structure
  remain the course author's intellectual property. Do not reuse them outside
  the course.
- **Your work:** what your group writes here belongs to your group.
