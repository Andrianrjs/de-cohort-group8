# Access to gs://data-engineering-i1-g08

## Before L10

Read from `gcloud storage buckets get-iam-policy` on 2026-10-31.

| Principal | Role | Scope | Why |
| --- | --- | --- | --- |
| projectOwner:data-engineering-i1 | roles/storage.legacyBucketOwner | bucket | Google default on bucket creation; not chosen by us |
| projectEditor:data-engineering-i1 | roles/storage.legacyBucketOwner | bucket | Google default on bucket creation; not chosen by us |
| projectViewer:data-engineering-i1 | roles/storage.legacyBucketReader | bucket | Google default on bucket creation; not chosen by us |
| projectOwner:data-engineering-i1 | roles/storage.legacyObjectOwner | bucket | Google default; lets Owners read, write and delete every object |
| projectEditor:data-engineering-i1 | roles/storage.legacyObjectOwner | bucket | Google default; lets Editors read, write and delete every object |
| projectViewer:data-engineering-i1 | roles/storage.legacyObjectReader | bucket | Google default; lets Viewers read every object |

### What this meant

- Every principal with Owner or Editor on the project can delete our bronze
  layer; every Viewer can read it, including customer names, addresses and
  phone numbers.
- We cannot list who holds those project roles: `gcloud projects
  get-iam-policy data-engineering-i1` is denied to our accounts.
- No least-privilege binding existed.

## After L10 (2026-11-22)

The two `projectViewer` bindings removed (docs/governance.md, section 3):
Viewers can no longer read bronze through the bucket (and, through BigQuery's
external tables, should be refused as well: not tested, we have no Viewer-only
account). Same change on `gs://data-engineering-i1-g08-tfstate`.

```
$ gcloud storage buckets get-iam-policy gs://data-engineering-i1-g08
bindings:
- members:
  - projectEditor:data-engineering-i1
  - projectOwner:data-engineering-i1
  role: roles/storage.legacyBucketOwner
- members:
  - projectEditor:data-engineering-i1
  - projectOwner:data-engineering-i1
  role: roles/storage.legacyObjectOwner
etag: CAc=
```

`gs://data-engineering-i1-g08-tfstate` after the change: the same two bindings
(etag `CAU=`). Our own access checked right after: `gcloud storage ls
gs://data-engineering-i1-g08/bronze/` still answers.

| Principal | Role | Scope | Why it stays |
| --- | --- | --- | --- |
| projectOwner:data-engineering-i1 | legacyBucketOwner, legacyObjectOwner | bucket | the teaching team administers the project; removing them is not ours to decide |
| projectEditor:data-engineering-i1 | legacyBucketOwner, legacyObjectOwner | bucket | our own access: the three of us write bronze through it. Too wide (other groups' Editors, if any, too); narrowing it needs explicit bindings for the three of us first, then removing this one, in one change. Not done this term |

Column-level access in BigQuery (policy tags): `docs/governance.md`, section 3.

## Policy tags (BigQuery columns)

| Principal | Role | Scope | Why |
| --- | --- | --- | --- |
| user:cmarco@albertschool.com, user:ureboullet@albertschool.com, user:rraveloarimanga@albertschool.com | roles/datacatalog.categoryFineGrainedReader | the two policy tags of `g08-data-classes` | the Engineer row of the access matrix; declared in `infra/terraform/variables.tf` (`engineers`) |
| (not visible to us) | a role carrying `datacatalog.categories.fineGrainedGet` | above our tags: project, folder or organisation | not ours; it lets our accounts, and presumably every student, read the tagged columns anyway (`docs/governance.md`, section 3). Reported to the teaching team |
