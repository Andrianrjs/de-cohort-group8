# Bronze storage

## Bucket

- `gs://data-engineering-i1-g08`, project `data-engineering-i1`, EUROPE-WEST1
- Uniform bucket-level access
- Bronze from the legacy CSV export: `bronze/legacy_csv/`, 27 tables,
  97,749,829 bytes, uploaded 2026-10-31 with `gcloud storage rsync`
  from the output of `scripts/csv_to_parquet.py`

## Access (state on 2026-10-31)

- The bucket policy holds only the four default "legacy" bindings:
  project Owners and Editors can read, write and delete every object;
  project Viewers can read them.
- Who holds those project roles is unknown to us: our accounts cannot read
  the project IAM policy (`getIamPolicy` denied on `data-engineering-i1`).
  Any student with Editor on the shared project may therefore delete our
  bronze layer.
- No least-privilege binding yet. To do: see below.

## Lifecycle

- No lifecycle rule yet.