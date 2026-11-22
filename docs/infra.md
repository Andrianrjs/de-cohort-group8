# Infrastructure as code (L08)

Configuration: [`infra/terraform/`](../infra/terraform/). State: a versioned
Cloud Storage bucket ([ADR-0008](adr/0008-remote-state.md)). CI: `fmt -check`
and `validate` on every pull request touching `infra/`, seen running and
passing on PR #12 (job `fmt-validate`, succeeded in 11 s, 2026-11-22)
([`.github/workflows/terraform.yml`](../.github/workflows/terraform.yml)).

## 1 · What was adopted, and the proof

Everything lessons 2 to 6 created by hand, adopted with `import` blocks
([`imports.tf`](../infra/terraform/imports.tf)), not recreated:

```powershell
cd infra/terraform
terraform init
terraform plan     # 5 to import, 0 to add, 0 to change, 0 to destroy
terraform apply    # imports only: nothing changes in the cloud
terraform plan
```

Run on 2026-11-22 (01:33 UTC), Terraform v1.16.6, provider `hashicorp/google` 8.x:

```
$ terraform apply
...
google_bigquery_dataset.bronze: Import complete [id=projects/data-engineering-i1/datasets/g08_bronze]
google_bigquery_dataset.silver: Import complete [id=projects/data-engineering-i1/datasets/g08_silver]
google_bigquery_dataset.gold: Import complete [id=projects/data-engineering-i1/datasets/g08_gold]
google_bigquery_dataset.warehouse: Import complete [id=projects/data-engineering-i1/datasets/g08_warehouse]
google_storage_bucket.bronze: Import complete [id=data-engineering-i1-g08]

Apply complete! Resources: 5 imported, 0 added, 0 changed, 0 destroyed.

$ terraform plan
No changes. Your infrastructure matches the configuration.
```

What had to be aligned to reach "No changes" (each was a value the console had
set, read from the plan's `~` lines and copied into the configuration, never the
other way round):

First plan, 2026-11-22: `5 to import, 0 to add, 3 to change, 0 to destroy`.

| Resource | Attribute | Value found on the real resource | What we did |
|---|---|---|---|
| `google_bigquery_dataset.bronze` | `description` | `"Groupe 08 - L04"` (set by hand in L04) | copied into the configuration |
| `google_bigquery_dataset.warehouse` | `description` | `"Groupe 08 - L04"` | copied into the configuration |
| `google_storage_bucket.bronze` | `encryption` | Google-managed keys allowed, customer-managed allowed, **customer-supplied keys fully restricted** (enforcement set by Google on 2026-10-08, two minutes after the bucket was created) | declared as an `encryption` block with the three `*_enforcement_config` values |

Also read on import, and matching without anything to declare:
`uniform_bucket_level_access = true`, `public_access_prevention = "enforced"`,
`storage_class = "STANDARD"`, soft delete 7 days (`604800` s), the three
lifecycle rules of `infra/lifecycle.json`. Every dataset's `access` list is the
BigQuery default (creator `OWNER`, `projectOwners`, `projectWriters`,
`projectReaders`): not declared, so not managed yet (L10).

## 2 · What is not declared, and why

| Resource | Why not | What we do instead |
|---|---|---|
| The **service account** of lesson 2 | not visible to us: `gcloud iam service-accounts list --project data-engineering-i1` is refused (`PERMISSION_DENIED`, `iam.serviceAccounts.list`, 2026-11-22). No step of ours created one: every job runs as the member's own login (application-default credentials), as the course set up, and no key file exists | if the teaching team confirms one exists for us, adopt it with an `import` block on its email |
| **Project-level IAM** bindings (who is Owner/Editor/Viewer) | our accounts lack `resourcemanager.projects.setIamPolicy`, on purpose (lesson 10); `get-iam-policy` is denied too (`infra/iam.md`) | resource-level access only, L10 |
| The **external tables, views and tables** inside the datasets | they belong to their writers: `warehouse/*.sql` (L04), dbt (L05), the DAG's `repoint_snapshots` (L07). Two owners for one table means one of them silently undoes the other | Terraform owns the containers (datasets), never their content |
| The **Artifact Registry repository** `dataeng` | the teaching team's, shared by every group (ADR-0006) | — |
| The **state bucket** | Terraform cannot keep its state in a bucket it has yet to create | made by hand once (section 3), recorded here |
| The **Airflow stack** | a laptop, not a cloud resource | `orchestration/README.md` |

Resource-level access: none of our pipeline's principals needs a grant today,
because the pipeline runs as the scheduler laptop's member login, which holds
the course's project role. The first access declared in code arrives with L10
(policy tags and their readers).

## 3 · Why each resource exists

| Resource | Why it exists | Made by hand? |
|---|---|---|
| `google_storage_bucket.bronze` (`gs://data-engineering-i1-g08`) | the landing zone of L02: the only raw copy of every source (connector, extractor, clickstream, legacy export), plus the connector cursors in `_state/` | no: adopted (made in L02) |
| `google_bigquery_dataset.bronze` (`g08_bronze`) | external tables over the bucket, so SQL and dbt can read bronze without copying it (L04) | no: adopted (L04) |
| `google_bigquery_dataset.warehouse` (`g08_warehouse`) | L04's native working set and the tuning evidence (partitioned copies, materialised views). Read by nothing since L05: a candidate for deletion, kept as evidence for the L04 measurements | no: adopted (L04) |
| `google_bigquery_dataset.silver` (`g08_silver`) | dbt's views: cleaned, deduplicated, no secrets (L05) | no: adopted (L05) |
| `google_bigquery_dataset.gold` (`g08_gold`) | dbt's tables: what the ML team and analysts read (L05) | no: adopted (L05) |
| `gs://data-engineering-i1-g08-tfstate` (not in the configuration) | holds Terraform's state; cannot manage itself | **yes, once**, 2026-11-22: `gcloud storage buckets create gs://data-engineering-i1-g08-tfstate --location=europe-west1 --uniform-bucket-level-access --public-access-prevention`, then `gcloud storage buckets update gs://data-engineering-i1-g08-tfstate --versioning` |

From L09 every resource above carries the label convention of
[`docs/costs.md`](costs.md); from L10 the configuration also declares the
policy-tag taxonomy ([`governance.md`](governance.md)).

## 4 · State, pins, and what is not in git

- State: `gs://data-engineering-i1-g08-tfstate/platform/default.tfstate`,
  object versioning on, locked during every `plan`/`apply` (the `gcs` backend
  writes a `.tflock` object).
- `required_version = ">= 1.9"`, provider `hashicorp/google ~> 8.4`
  ([`versions.tf`](../infra/terraform/versions.tf)); the exact provider build
  and its checksums are in the committed `.terraform.lock.hcl`, with hashes for
  `windows_amd64` (our laptops) and `linux_amd64` (CI).
- `.gitignore` blocks `.terraform/`, `*.tfstate`, `*.tfstate.*`. Checked:

  ```
  $ git log --all -- infra/terraform/terraform.tfstate
  (no output, 2026-11-22: no state file was ever committed)
  ```

## 5 · A drift we caused and caught

**First attempt: a label, and nothing was caught.** On 2026-11-22 (01:34 UTC):

```
$ gcloud storage buckets update gs://data-engineering-i1-g08 --update-labels=drift-test=by-hand
  Completed 1
$ terraform plan
No changes. Your infrastructure matches the configuration.
```

Not a bug: since version 5 the `google` provider treats `labels` as
non-authoritative. It manages only the label keys written in the
configuration, and our bucket declared none (labels arrive in L09), so a key
added by hand is invisible to the plan. The lesson we take from it: **a drift
on something the configuration does not declare is not a drift Terraform can
see.** Removed by hand (`--remove-labels=drift-test`).

**Second attempt: an attribute the configuration declares** (01:43 UTC):

1. **The change, outside Terraform:**

   ```
   $ bq update --description "changed by hand" data-engineering-i1:g08_warehouse
   Dataset 'data-engineering-i1:g08_warehouse' successfully updated.
   ```

2. **The plan that caught it:**

   ```
   $ terraform plan
     ~ update in-place
     ~ resource "google_bigquery_dataset" "warehouse" {
         ~ description = "changed by hand" -> "Groupe 08 - L04"
   Plan: 0 to add, 1 to change, 0 to destroy.
   ```

3. **Decision: overwrite.** We ran `terraform apply`:

   ```
   google_bigquery_dataset.warehouse: Modifications complete after 1s
   Apply complete! Resources: 0 added, 1 changed, 0 destroyed.
   $ terraform plan
   No changes. Your infrastructure matches the configuration.
   ```

4. **Why.** The configuration is the description of record: a change that
   exists only in the console is a change nobody reviewed and nobody can
   reproduce in another project. A test description has no reason to exist,
   so the code wins.

   **If it had been an emergency fix during an incident** (say, someone removed
   a public binding from the bucket at 3 am), overwriting would re-open the hole
   on the next apply. Then the order is the reverse: **adopt** first, the same
   day, by a pull request that writes the console's value into the
   configuration (plan shows "No changes" again), and only then discuss
   whether the fix is the right long-term value. The rule: nobody runs
   `apply` on a plan that would undo a change they do not understand.
