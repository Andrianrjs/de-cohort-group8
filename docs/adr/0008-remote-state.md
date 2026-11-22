# ADR-0008: Terraform state in a versioned Cloud Storage bucket of our own

- **Status:** accepted
- **Date:** 2026-11-22
- **Author:** Clémence Marco
- **Lesson:** L08

## Context

From L08 our bucket and datasets are declared in [`infra/terraform/`](../../infra/terraform/).
Terraform maps each declared resource to the real one through its **state**: a
JSON file holding every managed resource's ID and every attribute it has read,
including some values the configuration never names. Whoever runs `apply` needs
the current state, and only one person may change it at a time.

Facts that constrain the choice:

- **Three members, three laptops**, any of whom may run `plan` or `apply`.
- **One shared Google Cloud project** we do not administer
  (`data-engineering-i1`): we can create buckets in it, not change project IAM.
- **The state can hold sensitive values.** Today it holds names, IDs and
  labels; the moment a resource with a generated secret is declared (a service
  account key, a database password) that secret is in the state in clear text.
- **The lecture's demonstration**: with the state file deleted, the next `plan`
  wants to *create* every resource that already exists, and `apply` fails on
  name collisions (`Error 409: already exists`) or, worse, creates duplicates
  where names are not unique.

## Options considered

| Option | Buys you | Costs you |
|---|---|---|
| Local state | nothing to set up | one laptop holds the only copy; nobody else can apply; a lost laptop is a lost state; no lock |
| **A `gcs` bucket (ours)** | shared, versioned (every write keeps the previous generation), locked (`.tflock` object); same project, region and login as everything else | a bucket Terraform cannot manage itself; we must protect it by hand |
| Terraform Cloud (HCP) | locking, history, run logs, policy checks, managed | an account per member outside the project; our state on someone else's platform; a cloud credential stored there to run `apply` |

## Criteria

1. **Any member can run `plan`/`apply`** with the login they already have.
2. **Recoverable**: a corrupted or deleted state can be restored.
3. **No second platform, no new credential** (lesson 2: no key files).
4. **Cost**: kilobytes.

Local state fails 1 and 2. Terraform Cloud fails 3. The bucket meets all four.

## Decision

State in `gs://data-engineering-i1-g08-tfstate`, prefix `platform`, region
`europe-west1`, **object versioning on**, uniform bucket-level access, public
access prevention enforced. Made once by hand (the commands are in
[`docs/infra.md`](../infra.md), section 3).

### Who can read that bucket

Everyone holding a role on the project that grants `storage.objects.get` on it:
today, through Google's default bucket bindings, **project Owners and Editors
(read, write, delete) and project Viewers (read)**, the same principals as on
bronze (`infra/iam.md`), which includes the other groups' members if the course
gave them a project role. We cannot list them
(`gcloud projects get-iam-policy` is denied to us). That is acceptable today
because the state holds **no secret**: bucket and dataset names, IDs, labels,
lifecycle rules, all visible in the console to the same people anyway. It
becomes unacceptable the day a secret enters the state; the rule we keep
until then: **never declare a resource whose state holds a secret**
(`google_service_account_key`, a generated password), and narrow this bucket's
readers to the three of us (L10) before anyone does.

### What happens if somebody deletes the state file

- **With versioning (our case)**: the delete makes the live object a
  non-current version; nothing is lost. Restore it:

  ```powershell
  gcloud storage ls --all-versions gs://data-engineering-i1-g08-tfstate/platform/
  gcloud storage cp "gs://data-engineering-i1-g08-tfstate/platform/default.tfstate#<generation>" gs://data-engineering-i1-g08-tfstate/platform/default.tfstate
  terraform plan   # must print "No changes" again
  ```
- **Without versioning**: Terraform forgets that our bucket and datasets are
  managed. The next `plan` proposes to create all five; `apply` fails on the
  bucket (`409: already exists`, names are global) and on the datasets. Nothing
  real is destroyed, but nothing can be managed until every resource is
  re-imported, by hand, one `import` block each. That is why our `imports.tf`
  is kept in the repository: it is also the recovery procedure.
- **If the bucket itself is deleted**: same as above, plus the history. Hence
  nobody but the three of us should hold delete on it (L10).

## Consequences

- **Easier:** any member can `plan` and `apply` from their laptop; two applies
  cannot run at once (the second waits on the lock); every past state is a
  version we can restore.
- **Harder:** the state bucket is the one resource outside Terraform: its
  settings (versioning, access) are kept by hand and recorded in `docs/infra.md`.
  A crashed apply can leave the lock behind; `terraform force-unlock` only when
  we are sure nobody else is applying.
- **To watch:** that versioning stays on
  (`gcloud storage buckets describe gs://data-engineering-i1-g08-tfstate --format="value(versioning_enabled)"`),
  and that no secret ever enters the state.
- **What would change our mind:** a team of more than a handful of people, or a
  need for policy checks before apply (who may change what), would make
  Terraform Cloud's run history and policies worth a second platform.
