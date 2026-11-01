# Access to gs://data-engineering-i1-g08

Read from `gcloud storage buckets get-iam-policy` on 2026-10-31.

| Principal | Role | Scope | Why |
| --- | --- | --- | --- |
| projectOwner:data-engineering-i1 | roles/storage.legacyBucketOwner | bucket | Google default on bucket creation; not chosen by us |
| projectEditor:data-engineering-i1 | roles/storage.legacyBucketOwner | bucket | Google default on bucket creation; not chosen by us |
| projectViewer:data-engineering-i1 | roles/storage.legacyBucketReader | bucket | Google default on bucket creation; not chosen by us |
| projectOwner:data-engineering-i1 | roles/storage.legacyObjectOwner | bucket | Google default; lets Owners read, write and delete every object |
| projectEditor:data-engineering-i1 | roles/storage.legacyObjectOwner | bucket | Google default; lets Editors read, write and delete every object |
| projectViewer:data-engineering-i1 | roles/storage.legacyObjectReader | bucket | Google default; lets Viewers read every object |

## What this means

- Every principal with Owner or Editor on the project can delete our bronze
  layer; every Viewer can read it, including customer names, addresses and
  phone numbers.
- We cannot list who holds those project roles: `gcloud projects
  get-iam-policy data-engineering-i1` is denied to our accounts.
- No least-privilege binding exists yet.