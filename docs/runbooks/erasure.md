# Runbook: erase one person (GDPR right to erasure)

For whoever receives the request, including someone who was not in the room.
Owner: the governance owner (Clémence Marco). Rule (docs/governance.md, s.4):
rows that **are** the person are deleted; rows that **record** a sale or a
review keep their figures and get `buyer_id = 'ERASED'`.

Input: the person's customer id (`c_id`, the same value as `buyer_id`).
Everything below uses `$P` for it:

```powershell
$P = "<the customer id>"
$REPO = "europe-west1-docker.pkg.dev/data-engineering-i1/dataeng"
```

## 0 · The source first, or it all comes back at 03:00

The connector re-reads `customer`, `customer_shipping`, `shipping_details` and
`payment_details` as full snapshots every night: if the shop still holds the
person, tomorrow's snapshot brings them back into bronze. The shop's database
is the shop's, not ours; the request goes to its owner first. On our copy of it
(the local company stack), what we ran:

```powershell
docker exec albert-marketplace-db-1 psql -U postgres -d marketplace -c "SELECT c_id, fname FROM customer WHERE c_id = '$P';"
```

On 2026-11-22, for the tested person: `(0 rows)`. They are not in our local
copy of the shop's database, so step 0 had nothing to do here. In production
this is the shop's step, done first. In our stack, the daily DAG re-reads
`review`, `product_reviews`, `product`, `customer_shipping` and
`shipping_details` as snapshots (not `customer`), and `orders` by cursor
(an old order is not re-read): a person still in the source comes back through
those five tables only.

## 1 · Find the person: every table and column holding the identifier

| Where | Table | Column(s) | Rows for $P |
|---|---|---|---|
| bucket (connector, snapshots + incremental) | `customer` | `c_id` (+ `fname`, `lname`, `phone`, `email`) | 2 (one per `customer` snapshot of 2026-11-03) |
| | `customer_shipping` | `c_id` → their `address_id`s | 0 (no address) |
| | `shipping_details` | `address_id` (+ `street_address`, `city`, `state`, `zip`, `phone`) | 0 |
| | `orders` | `buyer_id` (+ `payment_id` → `payment_details`) | 1 |
| | `payment_details` | `payment_id` (+ `expiry_date`, `billing_address`) | 0 |
| | `review` | `buyer_id` (+ free text that may name them) | 0 |
| bucket (extractor) | `bronze/postgres/orders/` | `buyer_id` | 0 |
| bucket (legacy export, L02) | wherever it sits under `bronze/` | same columns, same names | 0: no file outside `connector/` and `postgres/` held the person |
| bucket (clickstream) | wherever it sits under `bronze/` | `buyer_id` (tombstoned by the script, like orders), `session_id` (not handled: it identifies a visit, not the person, and is not the person's id) | 0 |

**What the script covers.** It reads every Parquet file under `bronze/`,
whatever the folder, and matches by column name. On 2026-11-22 the only objects
under `bronze/` that are not Parquet were the folder marker and 72 files under
`connector/` (by the connector's layout, the `_SUCCESS` markers of its
snapshots and its state; we did not list their names one by one): no
CSV or JSON data file exists in bronze, so nothing was out of the script's
reach. Check it again before each request, since a new source could land in
another format:

```powershell
gcloud storage ls "gs://data-engineering-i1-g08/bronze/**" | Where-Object { $_ -notmatch '\.parquet$' } | Group-Object { ($_ -split '/')[4] } | Select-Object Count, Name
```
| BigQuery `g08_warehouse` | `orders`, `orders_month`, `review`, `review_by_rating` | `buyer_id` | `orders` 1, `orders_month` 1 (found by step 3's `UPDATE`), `review` 0; `review_by_rating` not counted (no review, so nothing to copy from) |
| BigQuery `g08_silver` | 6 views | recomputed from bronze: nothing stored | — |
| BigQuery `g08_gold` | 5 tables | no personal column; their figures include the person's sales, anonymous | — |

The bucket counts come from the script, which reads nothing it does not report:

```powershell
docker run --rm -v "${PWD}/governance/erasure:/erasure:ro" `
  -v "$env:APPDATA/gcloud/application_default_credentials.json:/secrets/adc.json:ro" `
  -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json -e BRONZE_BUCKET=data-engineering-i1-g08 `
  "$REPO/group8-ingestion:2026-11-18-a6db6ab" python /erasure/erase_person.py $P find
```

On 2026-11-22 (the id replaced by `<P>`; see "Tested once" for why):

```
360 parquet files under gs://data-engineering-i1-g08/bronze/
addresses of <P>: []
payments of <P>: 0
gs://data-engineering-i1-g08/bronze/connector/customer/snapshot=20261103T170513Z/part-0100000.parquet: delete 1 row(s); tombstone {}; NOT HANDLED {}
gs://data-engineering-i1-g08/bronze/connector/customer/snapshot=20261103T170624Z/part-0100000.parquet: delete 1 row(s); tombstone {}; NOT HANDLED {}
gs://data-engineering-i1-g08/bronze/connector/orders/ingested_date=2026-11-03/part-170513-0200000.parquet: delete 0 row(s); tombstone {'buyer_id': 1}; NOT HANDLED {}
3 file(s) hold <P>; action=find; 457 s
```

The warehouse count:

```sql
SELECT 'orders' t, COUNT(*) n FROM `data-engineering-i1.g08_warehouse.orders` WHERE CAST(buyer_id AS STRING) = '<P>'
UNION ALL SELECT 'orders_month', COUNT(*) FROM `data-engineering-i1.g08_warehouse.orders_month` WHERE CAST(buyer_id AS STRING) = '<P>'
UNION ALL SELECT 'review', COUNT(*) FROM `data-engineering-i1.g08_warehouse.review` WHERE CAST(buyer_id AS STRING) = '<P>'
UNION ALL SELECT 'review_by_rating', COUNT(*) FROM `data-engineering-i1.g08_warehouse.review_by_rating` WHERE CAST(buyer_id AS STRING) = '<P>';
```

(Needs Fine-Grained Reader on `pii-identifier`: engineers have it.) On
2026-11-22: `orders 1`, `review 0`. The warehouse holds two identifier formats
side by side (this UUID, and 28-character ids such as the one in
`docs/governance.md`, section 3): look the person up under every id the
request gives.

## 2 · Silver and gold

Silver is views: nothing to erase, it is recomputed from bronze on every read.
Gold is rebuilt whole by every `dbt build`. After step 3, rebuild both:

```powershell
docker run --rm -v "$env:APPDATA/gcloud/application_default_credentials.json:/secrets/adc.json:ro" `
  -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json "$REPO/group8-transform:2026-11-22-ec8723f" dbt build
```

or clear `group8_daily` from `repoint_snapshots` in Airflow. What it rebuilds:
the 11 silver views and the 5 gold tables. Gold had no personal column before
and has none after; the person's orders now have no country (their address is
gone), so `fct_order_items.country` is NULL on those lines (a known `warn`).

## 3 · Bronze: the procedure, honestly

Bronze is Parquet files; there is no `DELETE`. The script rewrites, in place,
each file that holds the person: matching rows removed from `customer`,
`customer_shipping`, `shipping_details`, `payment_details`; `buyer_id` set to
`ERASED` in `orders` and `review`. Any other column carrying the id is reported
as `NOT HANDLED` and left alone: handle it by hand and write down how.

```powershell
docker run ... python /erasure/erase_person.py $P apply   # same command as step 1, with apply
docker run ... python /erasure/erase_person.py $P find    # must report 0 files
```

Then `g08_warehouse` (L04 copies), by DML:

```sql
UPDATE `data-engineering-i1.g08_warehouse.orders` SET buyer_id = 'ERASED' WHERE CAST(buyer_id AS STRING) = '<P>';
UPDATE `data-engineering-i1.g08_warehouse.orders_month` SET buyer_id = 'ERASED' WHERE CAST(buyer_id AS STRING) = '<P>';
UPDATE `data-engineering-i1.g08_warehouse.review` SET buyer_id = 'ERASED' WHERE CAST(buyer_id AS STRING) = '<P>';
UPDATE `data-engineering-i1.g08_warehouse.review_by_rating` SET buyer_id = 'ERASED' WHERE CAST(buyer_id AS STRING) = '<P>';
```

(If `buyer_id` is an integer there, use `-1`, as the script does.)

**How long it took**, on 2026-11-22, from a laptop: step 1 8 min (the script
reads every bronze file: 360 files, 457 s; 7 min 57 s with Docker), step 3
11 min 20 s for `apply` and 9 min 40 s for the re-`find` (572 s), the DML
about 1 s per table, step 2 1 min 20 s. About 31 minutes of machine time,
three quarters of it reading bronze across the network twice. Manual parts:
the source (step 0) and the DML.

**Not erased by this procedure, said plainly:**

- **Review text.** A review's `r_desc` or `title` may name the person or
  someone else; the script does not read text. Their reviews keep their text
  (with `buyer_id = 'ERASED'`). Removing it means reading it: not needed for the
  tested person (0 reviews), and not built in general.
- **Laptops.** Anyone who downloaded bronze (the L02 CSV export on a laptop,
  `docs/costs.md`) holds a copy we cannot reach.

## 4 · The copies that survive

| Copy | Where | Kept for | What we would do |
|---|---|---|---|
| Previous object generations | the bucket: each rewrite leaves the old file as a non-current version if versioning is on, and as a **soft-deleted** object for the soft-delete period | versioning: **off** (`gcloud storage buckets describe gs://data-engineering-i1-g08 --format="value(versioning_enabled,soft_delete_policy)"` returns nothing for it); soft delete: **7 days** (`retentionDurationSeconds=604800`, since 2026-10-08): the 3 files as they were before 2026-11-22 are recoverable until about 2026-11-29 | delete the non-current versions of the rewritten files (`gcloud storage rm --all-versions` on each, then re-upload the rewritten one) — needs a delete role we hold as Editors; soft-deleted objects expire on their own, or the soft-delete period can be shortened (a bucket setting, ours) |
| BigQuery time travel | `g08_warehouse` tables before the `UPDATE` | 7 days by default (`max_time_travel_hours`), then 7 days of fail-safe that only Google can read | shorten the dataset's time-travel window to the 2-day minimum, or wait 14 days; we waited: not shortened, the pre-`UPDATE` rows are readable by time travel until about 2026-11-29 and in fail-safe until about 2026-12-06 |
| Old gold | each `dbt build` replaced gold; its time travel holds yesterday's gold (no personal column) | 7 days | nothing personal: no action |
| Old snapshots | every snapshot folder written before the erasure holds the person: the script rewrites them **all**, old and new | — | covered by step 3, as long as step 0 stops new ones |

So the honest statement is: **after step 3, the person is gone from what any of
us can query, and still present for up to 14 days in copies only the bucket's
and BigQuery's recovery features can read.**

## 5 · How we prove it was done

1. Step 1's script reports **0 files** for `$P`, and the warehouse query **0
   rows** (paste both, with the date).
2. `dbt build` green after the erasure (paste the summary line): the
   tombstones break no test.
3. The request is closed in the group's issue tracker with: the id (hashed if
   the issue is visible to more people than us), the date of each step, the
   outputs above, and the date on which the surviving copies expire.

## Tested once

On 2026-11-22, by Clémence, on one real identifier, chosen as the first of the
customers with a single order:
`SELECT buyer_id, COUNT(*) AS n_orders FROM g08_silver.stg_orders GROUP BY 1 HAVING n_orders = 1 ORDER BY 1 LIMIT 5`.
The id itself is not written here: a runbook that keeps the erased person's id
in git forever defeats it. Its SHA-256 starts with `91397b11e76b`, enough to
match it against the request.

| Step | Result | Time |
|---|---|---|
| 0. source | not in our local copy: `(0 rows)` | seconds |
| 1. find | 3 files (2 deletes, 1 tombstone) of 360; warehouse `orders` 1 | 8 min |
| 3. bronze apply + re-find | 3 → **0** files (`0 file(s) hold <P>`) | 11 min 20 s + 9 min 40 s |
| 3. warehouse DML | `orders` 1 row, `orders_month` 1 row updated; after: 0 and 0 left, `ERASED` 1 | ~2 s |
| 2. dbt build | `Done. PASS=79 WARN=4 ERROR=0 SKIP=0 TOTAL=83`; silver: the person 0, `ERASED` 1; gold `fct_order_items` still 211,878 rows | 1 min 20 s |
| What did not work | the `apply`'s per-file `rewritten` lines are not in our capture (the terminal scrolled), so the proof of step 3 is the re-`find` at 0; each pass reads all of bronze from a laptop (~10 min, egress), which does not scale to many requests; the warehouse mixes two id formats, so a person can hide under the other one; our tests have no rule about `ERASED` (no test failed, none checked it either). | |
