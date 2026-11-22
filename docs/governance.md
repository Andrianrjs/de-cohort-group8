# Governance (L10): classification, access, erasure

Decision: [ADR-0010](adr/0010-data-classification.md). Erasure:
[runbooks/erasure.md](runbooks/erasure.md). Who holds what today:
[`infra/iam.md`](../infra/iam.md).

## 1 · Classification policy

### The classes

| Class | Means | Example |
|---|---|---|
| `public` | already shown to anyone on the shop's website | product name, price |
| `internal` | business data with no personal content | order date, quantities, revenue |
| `pii.identifier` | identifies one person on its own or with one join; no contact detail by itself | `buyer_id`, `c_id`, `address_id` |
| `pii.contact` | lets someone reach or locate a person | phone, email, street address, names |
| `restricted.payment` | payment data short of the card number | `expiry_date`, `billing_address` |
| `secret` | must never enter the platform | `pwd`, `card_no`, `cvv`: refused at the source by the connector's deny-list |
| `unclassified` | free text written by customers: **may contain anything** (a name, a phone number, a complaint about a neighbour); we cannot tell without reading every row | review text and title |

### The owners

An owner is a role that can answer a question about the column: what it means,
who may read it, whether it can be deleted.

| Owner (role) | Held by | Answers for |
|---|---|---|
| **Ingestion owner** | Rajesy Andrian Raveloarimanga | bronze in the bucket and the connector's allow/deny lists |
| **Warehouse owner** | Ugo Reboullet | `g08_bronze` external tables, `g08_warehouse`, silver and gold models |
| **Governance owner** | Clémence Marco | the classes, the access matrix, the taxonomy, erasure requests |

### Every column in the warehouse

Connector metadata, on every bronze table and on the `g08_warehouse` copies:
`_connector_raw_id`, `_connector_extracted_at`, `ingested_date` (incremental
tables only): **internal**, warehouse owner, load bookkeeping, no content.

**`g08_bronze`** (external tables over the bucket) — owner: warehouse owner

| Table | Column | Class | Why |
|---|---|---|---|
| `orders_external` | `order_id`, `discount_id`, `payment_id`, `order_date` | internal | the sale itself; `payment_id` points at a payment row, never a person |
| `orders_external` | `buyer_id` | **pii.identifier** | the customer, joinable to their addresses |
| `order_items_external` | `order_id`, `p_id`, `qty`, `price_at_purchase` | internal | what was sold, at what price |
| `review_external` | `review_id`, `rating`, `seller_product_flag` | internal | |
| `review_external` | `buyer_id` | **pii.identifier** | who wrote it |
| `review_external` | `r_desc`, `title` | **unclassified** | customer free text: may contain anything |
| `product_reviews_external` | `p_id`, `review_id` | internal | a link table |
| `product_external` | `p_id`, `p_name`, `p_desc`, `price`, `category_id` | public | the catalogue, on the website |
| `product_external` | `qty` | internal | stock level, not shown to customers |
| `customer_shipping_external` | `address_id`, `c_id` | **pii.identifier** | links a person to a home address |
| `customer_shipping_external` | `is_default` | internal | |
| `shipping_details_external` | `address_id` | **pii.identifier** | |
| `shipping_details_external` | `street_address`, `city`, `state`, `zip`, `phone` | **pii.contact** | locates or reaches a person |
| `shipping_details_external` | `country` | internal | 6 values, nobody identifiable by it |

**`g08_warehouse`** (L04 native tables, read by nothing since L05) — owner: warehouse owner

| Table(s) | Columns | Class |
|---|---|---|
| `orders`, `orders_month` | `buyer_id` | **pii.identifier** — *tagged* (see section 3: overridden by an inherited grant) |
| `orders`, `orders_month` | `order_id`, `discount_id`, `payment_id`, `order_date`, metadata | internal |
| `review`, `review_by_rating` | `buyer_id` | **pii.identifier** — *tagged* (see section 3: overridden by an inherited grant) |
| `review`, `review_by_rating` | `r_desc`, `title` | **unclassified** — *tagged* (see section 3: overridden by an inherited grant) |
| `review`, `review_by_rating` | `review_id`, `rating`, `seller_product_flag`, metadata | internal |
| `order_items`, `order_items_dated`, `order_items_month`, `order_items_day`, `order_items_month_baseline` | `order_id`, `p_id`, `qty`, `price_at_purchase`, `order_date`, metadata | internal |
| `product_reviews`, `product_reviews_by_product` | `p_id`, `review_id`, metadata | internal |
| `daily_demand` (materialised view) | `order_date`, `p_id`, `units_sold`, `revenue`, `order_lines` | internal |
| `monthly_demand` (materialised view) | `month`, `p_id`, `units_sold`, `revenue`, `order_lines` | internal |

**`g08_silver`** (dbt views) — owner: warehouse owner

| Model | Columns | Class |
|---|---|---|
| `stg_orders`, `int_orders_deduplicated` | `buyer_id` | **pii.identifier** |
| `stg_orders`, `int_orders_deduplicated` | `order_id`, `payment_id`, `discount_id`, `order_date` | internal |
| `stg_order_items` | `order_id`, `p_id`, `qty`, `price_at_purchase` | internal |
| `int_order_items` | `buyer_id` | **pii.identifier** |
| `int_order_items` | `order_id`, `p_id`, `qty`, `price_at_purchase`, `order_date` | internal |
| `stg_product` | `p_id`, `product_name`, `category_id`, `price` | public |
| `stg_review` | `review_id`, `rating` | internal |
| `stg_review` | `review_title`, `review_text` | **unclassified** |
| `stg_product_reviews` | `p_id`, `review_id` | internal |
| `stg_customer_shipping` | `address_id`, `c_id` | **pii.identifier** |
| `stg_customer_shipping` | `is_default` | internal |
| `stg_shipping_details` | `address_id` | **pii.identifier** |
| `stg_shipping_details` | `country` | internal |
| `int_customer_country` | `buyer_id` | **pii.identifier** |
| `int_customer_country` | `country` | internal |
| `int_product_ratings` | `p_id`, `n_reviews`, `avg_rating`, `has_rating_above_four` | internal |

**`g08_gold`** (dbt tables) — owner: warehouse owner. **No personal column**:
`assert_no_secret_or_address_columns` fails the build if one appears.

| Model | Columns | Class |
|---|---|---|
| `fct_order_items` | `order_id`, `p_id`, `qty`, `price_at_purchase`, `line_revenue`, `order_date`, `country` | internal |
| `fct_daily_demand` | `p_id`, `country`, `order_date`, `units_sold`, `revenue`, `order_count` | internal |
| `dim_product` | `p_id`, `product_name`, `category_id`, `price` | public |
| `dim_product` | `n_reviews`, `avg_rating`, `has_rating_above_four` | internal |
| `dim_country` | `country`, `n_customers` | internal |
| `dim_date` | `date_day`, `year`, `quarter`, `month`, `iso_week`, `day_of_week`, `day_name`, `is_weekend` | public |

**In the bucket only, never exposed in BigQuery** — owner: ingestion owner

| Table (bronze files) | Column | Class |
|---|---|---|
| `customer` | `c_id` | pii.identifier |
| `customer` | `fname`, `lname`, `phone`, `email` | **pii.contact** |
| `customer` | `pwd` | **secret**: never selected (deny-list) |
| `payment_details` | `payment_id` | internal |
| `payment_details` | `expiry_date`, `billing_address` | **restricted.payment** |
| `payment_details` | `card_no`, `cvv` | **secret**: never selected (deny-list) |
| legacy export (`bronze/legacy_csv/`, 27 tables) | the same columns under the same names; `pwd`, `card_no`, `cvv` never written (L02) | as above |
| clickstream (`ingestion/clickstream.schema.json`) | `buyer_id`, `session_id` | **pii.identifier**: who browsed, and one visit that can be tied to them |
| clickstream | `event_id`, `event_type`, `event_time`, `emitted_at`, `p_id`, `price`, `qty`, `schema_version` | internal |
| clickstream | any other field | **unclassified**: the schema sets `additionalProperties: true`, so an event may carry fields nobody declared; they are classified the day they are named |

## 2 · Access matrix

| Role | public | internal | pii.identifier | pii.contact | restricted.payment | unclassified | secret |
|---|---|---|---|---|---|---|---|
| **Analyst** (finance, marketing) | read (gold) | read (gold) | **no** | **no** | **no** | **no** | — |
| **ML service account** (future: the forecast job) | read | read (`fct_daily_demand` only) | **no** | **no** | **no** | **no** | — |
| **Engineer** (the three of us) | read, write | read, write | read | read (bronze only) | **no**, except during an erasure | read | — |
| **Project Viewer** (anyone else with a role on the shared project) | **no** | **no** | **no** | **no** | **no** | **no** | — |

Nobody reads `secret`: it is not in the platform.

**Every "no" has a way through**, or people route around it:

| Who, needing what | Route |
|---|---|
| Analyst needs a person-level figure (e.g. repeat-purchase rate) | asks the governance owner for an **aggregate** in gold (a new model, reviewed); never the identifier itself |
| Analyst needs review text (e.g. complaint themes) | the warehouse owner builds a gold model of **counts per theme**, computed by an engineer; the text stays in silver |
| ML account needs another table | pull request adding the dataset grant, reviewed by the governance owner |
| Engineer needs `restricted.payment` | only to run an erasure (runbook), logged in the request's issue |
| Anyone else on the project | asks the governance owner; access is granted per dataset, with an end date |

## 3 · Hardening, as far as our lab project allows

### Before enforcing: who reads what

Tagging takes effect immediately, for everyone. Before tagging, the audit log of
what read `g08_warehouse` in the last 30 days:

```powershell
gcloud logging read 'protoPayload.serviceName="bigquery.googleapis.com" AND protoPayload.resourceName:"datasets/g08_warehouse/tables"' --project=data-engineering-i1 --freshness=30d --limit=100 --format="value(timestamp.date('%Y-%m-%d'),protoPayload.authenticationInfo.principalEmail,protoPayload.resourceName.basename())"
```

Run on 2026-11-22. Every entry returned has the same date and the same
principal: `ureboullet@albertschool.com`, 2026-11-05, one entry for each of the
13 tables of section 1 (the L04 measurements). Nothing after that date: dbt
reads `g08_bronze`, not `g08_warehouse`, and no scheduled query or dashboard
reads it, so tagging it breaks no pipeline. We tagged.

### Two classes tagged with policy tags

Terraform ([`governance.tf`](../infra/terraform/governance.tf)) creates the
taxonomy `g08-data-classes` (europe-west1, fine-grained access control on) and
two tags, `pii-identifier` and `unclassified-free-text`.
[`apply_policy_tags.py`](../infra/policy_tags/apply_policy_tags.py) puts them
on 8 columns of `g08_warehouse` (section 1, "tagged").

**Meant to be verified by being refused; it was not refused.** What we did
and what we found, on 2026-11-22.

First `terraform apply` with **no** reader on either tag (3 added: the taxonomy
`4940606137059021724` and the tags `1241801604930529757` pii-identifier and
`8472290152596525723` unclassified-free-text). Then
`apply_policy_tags.py apply`: 4 tables `updated`, 8 columns tagged. Then, as
Clémence (her project role cannot be read: `gcloud projects get-iam-policy`
returns `PERMISSION_DENIED` to our accounts):

```powershell
bq query --use_legacy_sql=false "SELECT buyer_id FROM ``data-engineering-i1.g08_warehouse.orders`` LIMIT 1"
```

```
+------------------------------+
|           buyer_id           |
+------------------------------+
| AE36GDBWETHZLFBCXO3LAW4JDO6A |
+------------------------------+
```

**Expected: `Access Denied ... policy tag`. Got: the value.** Same with
`--nouse_cache`. We then checked every link of the chain:

| Check | Command | Result |
|---|---|---|
| The tag is on the column | `bq show --schema --format=prettyjson data-engineering-i1:g08_warehouse.orders` | `buyer_id` carries `policyTags.names = [.../policyTags/1241801604930529757]` |
| Enforcement is on | `gcloud data-catalog taxonomies list --location=europe-west1` | `g08-data-classes  ['FINE_GRAINED_ACCESS_CONTROL']` (and 5 other groups' taxonomies, same setting) |
| Nobody was granted the tag | `gcloud data-catalog taxonomies policy-tags get-iam-policy 1241801604930529757 ...` | `etag: ACAB`, no `bindings` |
| Does Clémence hold the permission anyway? | `testIamPermissions` on the tag for `datacatalog.categories.fineGrainedGet` (REST, below) | **granted**: `"permissions": ["datacatalog.categories.fineGrainedGet"]` |

```powershell
$tok = gcloud auth print-access-token
Invoke-RestMethod -Method Post -Uri "https://datacatalog.googleapis.com/v1/${PII}:testIamPermissions" -Headers @{Authorization="Bearer $tok"} -ContentType "application/json" -Body '{"permissions":["datacatalog.categories.fineGrainedGet"]}'
```

**Finding.** The second key is inherited: a binding above our tag (on the
project, its folder or the organisation) gives our accounts the fine-grained
read permission, on every policy tag of the project. `testIamPermissions`
counts inherited bindings; the tag's own policy is empty, so the grant is not
ours, and we cannot see which role carries it (the project policy is not
readable to us). Consequences:

- The tags are configured exactly as the course measured them (tag on the
  column, enforcement on, no reader on the tag), and they are **not
  enforced against any account that inherits this permission**, which, on a
  shared teaching project, is presumably every student. The same is likely true
  of the five other groups' taxonomies.
- We could not demonstrate the refusal: we have no account without the
  inherited permission (we cannot create service accounts either,
  `docs/infra.md`). What we can prove is the configuration above and the
  inherited grant that overrides it.
- This is reported to the teaching team (who owns the project policy). The
  general lesson, written for our own platform: **a broad grant above a
  resource silently cancels a narrow protection on it**; a protection is only
  verified by the account it is meant to refuse.

```powershell
bq query --use_legacy_sql=false "SELECT order_id, order_date FROM ``data-engineering-i1.g08_warehouse.orders`` LIMIT 1"
```

```
+----------+------------+
| order_id | order_date |
+----------+------------+
|     8699 | 2023-09-15 |
+----------+------------+
```

Then the second apply, with `engineers` set to the three of us
(`variables.tf`): 6 added (3 people × 2 tags). The tag's policy is now ours,
declared in Terraform:

```
bindings:
- members:
  - user:cmarco@albertschool.com
  - user:rraveloarimanga@albertschool.com
  - user:ureboullet@albertschool.com
  role: roles/datacatalog.categoryFineGrainedReader
etag: BwZg3O3tGLM=
version: 1
```

The day the inherited grant is removed, the three of us keep reading and
everyone else is refused, with no change on our side. Until then, "stays
refused for anyone else" is the intent, not a measured fact.

### One grant narrowed

**Project Viewers can no longer read bronze.** The bucket carried Google's
default bindings (`infra/iam.md`): every project Viewer could read every
object, customer names, emails and phone numbers included. Removed on
2026-11-22, reason in the commit message:

```powershell
gcloud storage buckets remove-iam-policy-binding gs://data-engineering-i1-g08 --member=projectViewer:data-engineering-i1 --role=roles/storage.legacyObjectReader
gcloud storage buckets remove-iam-policy-binding gs://data-engineering-i1-g08 --member=projectViewer:data-engineering-i1 --role=roles/storage.legacyBucketReader
gcloud storage buckets get-iam-policy gs://data-engineering-i1-g08
```

After, on `gs://data-engineering-i1-g08`:

```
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

Same two commands on `gs://data-engineering-i1-g08-tfstate` (ADR-0008): after
the first, the policy (etag `CAQ=`) still held `projectViewer` as
`legacyBucketReader`; after the second (etag `CAU=`), only Owners and Editors.
`gcloud storage ls gs://data-engineering-i1-g08/bronze/` still works for us, so
nothing of ours was cut. Through BigQuery, a Viewer querying
`shipping_details_external` should now be refused as well, because an external
table reads the bucket with the caller's own rights; not tested, for the same
reason as above: we have no Viewer-only account.

Done with `gcloud`, not Terraform: removing a binding in Terraform means taking
authoritative ownership of the bucket's whole IAM policy
(`google_storage_bucket_iam_policy`), including the teaching team's bindings,
which would be removed by any apply that does not list them.

### Labels

Still on every resource (L09): `terraform plan` shows no label change. The
taxonomy carries none: the resource type takes no labels (`docs/costs.md`).

### Gaps between the matrix and what we could enforce

| The matrix says | What is true today | Why |
|---|---|---|
| Analysts cannot read `pii.identifier` | `buyer_id` and `c_id` are readable in **`g08_silver`** views and in **`g08_bronze`** external tables by anyone with read on those datasets | policy tags attach to stored columns; a view over an untagged external table carries none. Not attempted: to our understanding column-level security applies to stored columns and BigLake tables, not to a plain external table or a view over one |
| Project Viewers read nothing | they can still list our datasets and read `g08_silver`/`g08_gold` through BigQuery's default dataset access (`projectReaders`) | dataset access is the next narrowing: declare the `access` blocks of the four datasets in Terraform without `projectReaders`. Not done this term |
| ML service account reads `fct_daily_demand` only | the account does not exist | no forecast job yet; the grant is a dataset IAM member in Terraform the day it does |
| Engineers read `pii.contact` in bronze only | Engineers are project Editors: they can read everything | project-level roles are the course's, not ours |
| `unclassified` text is restricted | it is restricted in `g08_warehouse` only; `stg_review.review_text` in silver is readable | same as row 1 |
| Only engineers read the tagged columns of `g08_warehouse` | any account that inherits `datacatalog.categories.fineGrainedGet` above our tag reads them, ours included (section 3) | a project-level grant, not ours to remove; reported to the teaching team |

## 4 · Erasure

The rule, and why: a person is **deleted** where the row *is* the person
(customer, addresses, payment rows) and **tombstoned** (`buyer_id = 'ERASED'`)
where the row records a sale or a review, so revenue and demand do not change.
Procedure, tested once: [runbooks/erasure.md](runbooks/erasure.md).
