# transform (dbt)

The dbt project: silver and gold models, their tests, source freshness checks
and documentation. Arrives in **L05 · dbt and the medallion pattern**.

Named `transform/` rather than `dbt/` because the L05 project step places every
deliverable under `transform/` (`transform/models/sources.yml`,
`transform/models/staging/`, `transform/models/marts/`).

Since **L06** the project is also an image, built from
[`Dockerfile`](Dockerfile): that image is what runs the pipeline (root
`README.md`, "Run the jobs from their images"). The steps below, with the
course image and this folder mounted, remain the way to develop a model. In
**L10** the PII-redaction model joins it.

## Where it reads and writes

| Layer | BigQuery dataset | Built by | dbt folder |
| --- | --- | --- | --- |
| Bronze | `g08_bronze` (external tables over the bucket) | L03 pipelines, L04 DDL | `models/sources.yml`, declared only |
| Silver | `g08_silver` (views) | dbt | `models/staging/`, `models/intermediate/` |
| Gold | `g08_gold` (tables) | dbt | `models/marts/` |

All in project `data-engineering-i1`, region `europe-west1`. Every query dbt
sends is capped at 100 MiB billed (`maximum_bytes_billed` in `profiles.yml`).

## Run it from a clean checkout

You need Docker Desktop running, and `gcloud` signed in with your school
account. Nothing else: dbt and Python are inside the course image, and
`profiles.yml` is in this folder (it holds no secret, see its header).

1. Sign in for applications (opens a browser; once per machine, again when it
   expires):

   ```bash
   gcloud auth application-default login
   ```

2. Get the course image (once):

   ```bash
   docker pull charlestng/dbt-bigquery:1.12.1
   ```

3. From this `transform/` folder, open a shell inside the container. Your
   project folder is shared in, your gcloud login is shared read-only, and port
   8080 is published for `dbt docs serve`.

   macOS / Linux:

   ```bash
   docker run -it --rm -v "$PWD:/usr/app" -v "$HOME/.config/gcloud:/root/.config/gcloud:ro" -p 8080:8080 --entrypoint /bin/bash charlestng/dbt-bigquery:1.12.1
   ```

   Windows PowerShell:

   ```powershell
   docker run -it --rm -v "${PWD}:/usr/app" -v "$env:APPDATA\gcloud:/root/.config/gcloud:ro" -p 8080:8080 --entrypoint /bin/bash charlestng/dbt-bigquery:1.12.1
   ```

   On Git Bash, prefix the macOS command with `MSYS_NO_PATHCONV=1`.

4. Inside the container:

   ```bash
   dbt debug    # must end with "All checks passed!"
   dbt deps     # installs dbt_utils at the version in package-lock.yml
   dbt build    # builds every model and runs every test, in dependency order
   ```

`target/`, `dbt_packages/` and `logs/` are generated and git-ignored.
