# ADR-0004: Pay BigQuery on demand, per byte processed, with a byte cap

- **Status:** accepted
- **Date:** 2026-11-05
- **Author:** Ugo Reboullet
- **Lesson:** L04

## Context

The warehouse now exists: two datasets in `europe-west1` (Belgium),
`g08_bronze` (external tables over the bucket) and `g08_warehouse` (native,
partitioned tables and two materialised views), described in
[`docs/warehouse-tuning.md`](../warehouse-tuning.md). BigQuery bills compute in
one of two ways, and this record chooses one.

Prices for `europe-west1`, read on the
[BigQuery pricing page](https://cloud.google.com/bigquery/pricing) on 2026-11-05:

| Model | You pay for | Price |
|---|---|---|
| On demand | bytes processed by each query | $7.50 per TiB; first 1 TiB per month free; at least 10 MB billed per query and per table referenced |
| Capacity, Standard edition | slots (virtual CPUs) per hour, pay as you go | $0.044 per slot-hour; billed per second, 1-minute minimum |
| Capacity, Enterprise edition | slots per hour | $0.066 pay as you go; $0.0594 with a 1-year commitment, $0.0528 with 3 years |

Slot commitments start at **50 slots**, in steps of 50, and renew automatically.

**The workload in numbers.**

Measured, our own jobs on 2026-11-05 (`INFORMATION_SCHEMA.JOBS_BY_USER`,
query in [`warehouse/monitor_usage.sql`](../../warehouse/monitor_usage.sql)):
building the whole of L04 took 79 queries, 0.80 GB processed, 1.2 GB billed
(the 10 MB minimum per query) and 0.72 slot-hours.

Estimated, normal use once the project is running:

| Reader | Queries per day | Bytes each | Source of the bytes figure |
|---|---|---|---|
| ML team, full daily demand feed | 1 | ~10 MB | Q1 on `daily_demand`, all history: 10.2 MB |
| Dashboard opened by eleven people (the lecture's Monday example) | ~30 | ~1 MB | Q1/Q2 on the views: 0.3 MB, rounded up |
| Analysts, ad hoc | ~20 | ~15 MB | worst case, untuned Q1/Q2: 15–17 MB |
| **Total** | **~50, concentrated in office hours** | | **~0.35 GB per day, ~10 GB per month** |

With the 10 MB minimum billed per query, about **15 GB billed per month, or
0.015 TiB**. The load is spiky: office hours on weekdays, nothing at night or
at weekends.

## Options considered

| Option | For | Against |
|---|---|---|
| **On demand** | Idle costs nothing; our whole volume fits in the free TiB; nothing to size or commit to | The bill has no ceiling: one careless query (a `SELECT *` without a partition filter on a large table) bills every byte it reads |
| Capacity, Standard, pay as you go (autoscaling) | Cost follows slot time, not bytes; a cap on slots caps the bill | Scales in steps of 50 slots with a 1-minute minimum: one short query costs at least 50 × 1/60 h × $0.044 = $0.037, more than our heaviest query on demand ($0.0001) |
| Capacity, Enterprise, 1-year commitment | Predictable flat bill; the cheapest slot price | At least 50 slots × 730 h × $0.0594 = **$2,168 per month**, paid whether anyone queries or not, for a year |

## Criteria

The deciding criterion is **cost for this workload**, following the lecture's
rule: spiky load, pay per byte; steady load, rent capacity.

**Crossover arithmetic.** Capacity is cheaper once the on-demand bill exceeds
the cost of the smallest reservation, 50 slots kept on all month (730 hours):

| Smallest capacity | Monthly cost | On-demand volume costing the same |
|---|---|---|
| Standard, pay as you go | 50 × 730 × $0.044 = **$1,606** | $1,606 / $7.50 + 1 free TiB = **~215 TiB per month** |
| Enterprise, 1-year commitment | 50 × 730 × $0.0594 = **$2,168** | $2,168 / $7.50 + 1 free TiB = **~290 TiB per month** |

Our estimated volume is 0.015 TiB per month: about **14,000 times below** the
lower crossover, and inside the free tier. Our on-demand bill is $0.

| Criterion | On demand | Standard, autoscaling | Enterprise, committed |
|---|---|---|---|
| Cost at 0.015 TiB/month | ++ ($0, free tier) | - (minimum charge per burst) | -- ($2,168/month) |
| Spiky load (office hours, idle nights) | ++ idle is free | + scales to zero, but in 50-slot steps | -- idle slots still billed |
| Team of three, nothing to operate | ++ | + a reservation to size | - a reservation to size and a commitment to manage |
| Bill can be bounded | - only with a byte cap | + by the slot maximum | ++ flat |

## Decision

We use **on-demand pricing**, and we bound it with `maximum_bytes_billed` on
every query (deliverable 7, `docs/warehouse-tuning.md` section 7).

## Consequences

- **Easier:** no reservation, no commitment, no sizing. The project costs
  nothing while it stays within the free TiB, and costs nothing when idle.
- **Harder:** the bill is **unbounded by default**. One query that loses its
  partition filter or reads every column of a large table bills all of it,
  with no warning except the bytes processed. That is why the byte cap is part
  of this decision, not an option, and why the slow-query runbook starts with
  "did the bytes processed jump?".
- **Every saving in `warehouse-tuning.md` is a saving on the bill.** Under on
  demand, partitioning, clustering, the materialised views and naming columns
  are financial decisions: bytes read are what we pay for.
- **What would change our mind**, both read monthly with
  [`warehouse/monitor_usage.sql`](../../warehouse/monitor_usage.sql):
  - **bytes processed above 100 TiB per month**, about half the lower
    crossover, so that the arithmetic is redone before capacity is actually
    cheaper (today: 0.0008 TiB);
  - **an average above 50 slots used continuously during office hours**: the
    load would have become steady (dashboards all day, scheduled pipelines),
    the case where the lecture says to rent capacity, and 50 is the smallest
    reservation (today: 0.004 slots). The query computes office hours in UTC.
