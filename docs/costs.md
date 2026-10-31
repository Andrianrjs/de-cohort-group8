# Costs

## Prices used

Google Cloud Storage, `europe-west1`, as quoted in the course's lesson 2
(read from Google's pricing page on 2026-09-19). **Not re-read by us yet:**
check https://cloud.google.com/storage/pricing and update the date.

| | Price |
| --- | --- |
| Standard | $0.020 per GiB-month |
| Nearline | $0.010 per GiB-month |
| Coldline | $0.004 per GiB-month |
| Archive | $0.0012 per GiB-month |
| Class A operations (write, list) | $0.005 per 1,000 |
| Class B operations (read) | $0.0004 per 1,000 |
| Egress to the internet (first 10 TiB) | $0.12 per GiB |

## L02: bronze from the legacy export (measured 2026-10-31)

- `gs://data-engineering-i1-g08/bronze/legacy_csv/`: **97,749,829 bytes = 0.091 GiB**
  (`gcloud storage du -s`), **111 objects** (27 tables; `orders`, `payment` and
  `subscription` split by `year=/month=`).

| Item | Calculation | Cost |
| --- | --- | --- |
| Storage, first 30 days (Standard) | 0.091 GiB × $0.020 | **$0.0018 / month** |
| Writing it once | 111 PUTs × $0.005 / 1,000 | $0.0006, once |
| Reading all of it once | 111 GETs × $0.0004 / 1,000 | $0.00004 per full read |
| Downloading all of it to a laptop | 0.091 GiB × $0.12 | $0.011 per download |

After the lifecycle rule (`infra/lifecycle.json`) the same data costs
$0.0009 / month in Nearline (day 30), $0.0004 in Coldline (day 90) and
$0.0001 in Archive (day 365). Cold classes add a retrieval fee and a minimum
storage duration: an object rewritten before 30, 90 or 365 days is billed
for the rest of that period anyway.

**Total today: well under one cent a month.** Storage is not where this
platform's cost will come from.

## If the data were a hundred times larger

- **Storage** scales linearly: 9.1 GiB × $0.020 = **$0.18 / month** in Standard.
- **Operations do not**, as long as the layout stays the same: still 111
  objects, each a hundred times bigger, so writing it is still $0.0006. Bigger
  files are what the layout wants: today most of our files are far below the
  "few hundred megabytes" the course recommends.
- **Egress** becomes the meter to watch: one full download is **$1.09**, and a
  service outside `europe-west1` reading it daily would pay that every day.
- What would make it expensive is **the layout, not the size**: partitioning by
  day *and* product would multiply the object count (and the operations bill)
  without adding a byte of data.
