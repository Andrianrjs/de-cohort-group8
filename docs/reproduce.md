# Reproduce it from nothing (L06)

The ingestion image, pushed to the registry, deleted from the laptop, pulled
back by its tag, and run again. Recorded on 2026-11-18 on Ugo's laptop (macOS,
Apple silicon, Docker Desktop 29.8.2). Everything in the code blocks is the
terminal output as it came, prompts and errors included; only the section
titles were added.

**Why this image and this input.** The lesson's demo reproduces the extractor
on `product`, and so do we: `product` is a full-refresh stream of a table the
load generator never writes to, so two runs must read the same 42,858 rows. The
dbt image was pushed the same way (digest below) but not reproduced here: with
this connection (about 80 KB/s down) pulling its 289 MB again would have taken
over an hour.

**Where the output went.** Into the bronze bucket, but under
`_l06_reproduce/` instead of `bronze/`, by pointing `BRONZE_BUCKET` at that
prefix: no external table and no dbt model reads it, so the two test runs
change nothing downstream.

**The settings** used by every run below (the passwords are the source
system's local defaults, typed at run time and in no image):

```bash
REPO=europe-west1-docker.pkg.dev/data-engineering-i1/dataeng
IMG=$REPO/group8-ingestion:2026-11-18-a6db6ab
JOB='docker run --rm --network l06-test -e PGHOST=db -e PGPORT=5432 -e PGDATABASE=marketplace -e PGUSER=postgres -e PGPASSWORD=postgres -e BRONZE_BUCKET=data-engineering-i1-g08/_l06_reproduce -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json'
```

`l06-test` is a Docker network on which the company's PostgreSQL
(`postgres:17`, its usual data volume) answers as `db`.

## 0. The push

```
$ docker push $REPO/group8-ingestion:2026-11-18-a6db6ab
The push refers to repository [europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion]
44136fa355b3: Already exists
aeadebc7b0d9: Pushed
7c6fab1667eb: Pushed
5b93fe8744cc: Pushed
ca569319f77c: Pushed
c081d32d1243: Pushed
1c5e03f30491: Pushed
a2e58067964f: Pushed
774043ccc8cc: Pushed
1f8a957c878e: Pushed
2026-11-18-a6db6ab: digest: sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7 size: 856
```

## 1. Run the job, and what it produced

```
$ date -u +%FT%TZ
2026-11-18T17:31:24Z

$ docker images --digests --format "{{.Repository}}:{{.Tag}}  {{.Digest}}" | grep group8-ingestion
europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab  sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7

$ docker run --rm --network l06-test -e PGHOST=db -e PGPORT=5432 -e PGDATABASE=marketplace -e PGUSER=postgres -e PGPASSWORD=postgres -e BRONZE_BUCKET=data-engineering-i1-g08/_l06_reproduce -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json $IMG python extract_tables.py product
WARNING: The requested image's platform (linux/amd64) does not match the detected host platform (linux/arm64/v8) and no specific platform was requested
product [full_refresh]: carries p_id, p_name, p_desc, price, qty, category_id
  42858 new rows
done
```

42,858 rows: `SELECT count(*) FROM product` on the source gives the same number.

## 2. The image deleted from the machine

The last command is the proof that it is gone: Docker refuses to run an image
it does not have when told not to pull.

```
$ docker rmi $IMG
Untagged: europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab
Deleted: sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7

$ docker images | grep group8-ingestion || echo "(no group8-ingestion image on this machine)"
(no group8-ingestion image on this machine)

$ docker run --rm --pull=never $IMG true
docker: Error response from daemon: No such image: europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab

Run 'docker run --help' for more information

```

## 3. Pulled back by tag

The first attempt failed, and is kept because it is what happened: the image
was built for `linux/amd64` (ADR-0006) and the laptop is `linux/arm64`, so
Docker must be told which platform to pull. The README's commands now say so.

```
$ date -u +%FT%TZ
2026-11-18T17:31:54Z

$ docker pull $IMG
Error response from daemon: no matching manifest for linux/arm64/v8 in the manifest list entries: no match for platform in manifest: not found

$ date -u +%FT%TZ
2026-11-18T17:32:21Z

$ docker pull --platform linux/amd64 $IMG
2026-11-18-a6db6ab: Pulling from data-engineering-i1/dataeng/group8-ingestion
c081d32d1243: Pulling fs layer
5b93fe8744cc: Pulling fs layer
1f8a957c878e: Pulling fs layer
c081d32d1243: Already exists
5b93fe8744cc: Already exists
1f8a957c878e: Already exists
44136fa355b3: Already exists
5b93fe8744cc: Pull complete
aeadebc7b0d9: Download complete
c081d32d1243: Pull complete
1f8a957c878e: Pull complete
Digest: sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7
Status: Downloaded newer image for europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab
europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab

$ docker images --digests --format "{{.Repository}}:{{.Tag}}  {{.Digest}}" | grep group8-ingestion
europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-ingestion:2026-11-18-a6db6ab  sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7
```

Most layers say `Already exists`: the Python base layers are shared with the
dbt image, which stayed on the laptop, and Docker Desktop kept the downloaded
layers in its content store after `docker rmi`. The registry checked every one
against the digest; a layer that differed would have been downloaded.

## 4. The job run again, and the same output

```
$ docker run --rm --platform linux/amd64 --network l06-test -e PGHOST=db -e PGPORT=5432 -e PGDATABASE=marketplace -e PGUSER=postgres -e PGPASSWORD=postgres -e BRONZE_BUCKET=data-engineering-i1-g08/_l06_reproduce -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json $IMG python extract_tables.py product
product [full_refresh]: carries p_id, p_name, p_desc, price, qty, category_id
  42858 new rows
done

$ date -u +%FT%TZ
2026-11-18T17:32:48Z

```

Same 42,858 rows. The two runs wrote two snapshots side by side:

```
$ gcloud storage ls -r "gs://data-engineering-i1-g08/_l06_reproduce/**"
gs://data-engineering-i1-g08/_l06_reproduce/bronze/connector/product/snapshot=20261118T173126Z/_SUCCESS
gs://data-engineering-i1-g08/_l06_reproduce/bronze/connector/product/snapshot=20261118T173126Z/part-0000000.parquet
gs://data-engineering-i1-g08/_l06_reproduce/bronze/connector/product/snapshot=20261118T173225Z/_SUCCESS
gs://data-engineering-i1-g08/_l06_reproduce/bronze/connector/product/snapshot=20261118T173225Z/part-0000000.parquet
```

The two Parquet files are not byte-identical, and should not be: every row
carries `_connector_raw_id` (a random UUID) and `_connector_extracted_at` (the
run's start), like Airbyte's. The data columns and the row count are the same.

## 5. The digests, side by side

| | Digest |
| --- | --- |
| Push (step 0) | `sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7` |
| Pull (step 3) | `sha256:b893012dd397f91143ad46d34cd89ddbd249275717dfa9871e4e840f9d67bcb7` |

The image that ran in step 4 is byte for byte the one pushed in step 0.

For the record, the dbt image pushed the same day:
`group8-transform:2026-11-18-a6db6ab`,
`sha256:83addaa479a40283c6ea582d3cf41443ca790dfe8383a9b4bca92a15b50af231`.
Run from the registry on 2026-11-19 (lines kept: the summary and the gold
tables), it gives the result L05 recorded by hand, `PASS=79 WARN=4 ERROR=0`:

```
$ docker run --rm --platform linux/amd64 -v "$HOME/.config/gcloud/application_default_credentials.json:/secrets/adc.json:ro" -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json $REPO/group8-transform:2026-11-18-a6db6ab
09:27:24  Running with dbt=1.12.5
09:27:33  Found 16 models, 66 data tests, 7 sources, 678 macros, 1 unit test
09:27:53  48 of 83 OK created sql table model g08_gold.dim_country ....................... [CREATE TABLE (6.0 rows, 5.2 MiB processed) in 2.43s]
09:27:55  51 of 83 OK created sql table model g08_gold.dim_product ....................... [CREATE TABLE (42.9k rows, 10.7 MiB processed) in 2.60s]
09:27:59  60 of 83 OK created sql table model g08_gold.dim_date .......................... [CREATE TABLE (1.1k rows, 37.1 MiB processed) in 2.70s]
09:28:00  61 of 83 OK created sql table model g08_gold.fct_order_items ................... [CREATE TABLE (211.9k rows, 57.5 MiB processed) in 3.65s]
09:28:06  74 of 83 OK created sql table model g08_gold.fct_daily_demand .................. [CREATE TABLE (210.9k rows, 12.2 MiB processed) in 4.53s]
09:28:08  Finished running 5 table models, 66 data tests, 1 unit test, 11 view models in 0 hours 0 minutes and 35.37 seconds (35.37s).
09:28:09  Done. PASS=79 WARN=4 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=83
```

## What this does not prove

- **Another machine.** The pull came back to the same laptop. The README's
  steps have not yet been followed by someone from another group on a machine
  with nothing on it, which the project step asks for.
- **The dependencies below the ones we pinned.** `requirements.txt` pins our
  direct dependencies; theirs were resolved at build time (for dbt,
  `dbt-adapters` 1.24.6 where the course image has 1.24.5). The digest freezes
  them for this build; a rebuild of the same commit on another day could
  resolve differently, which is why a rollback pulls the old tag and never
  rebuilds (ADR-0006).
