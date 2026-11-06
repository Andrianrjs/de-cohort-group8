# ADR-0005: Silver as views, gold as tables rebuilt on every run

- **Status:** accepted
- **Date:** 2026-11-06
- **Author:** Ugo Reboullet
- **Lesson:** L05

## Context

dbt turns each model into something in BigQuery, and which thing is one line of
`transform/dbt_project.yml`. We have 16 models: 7 staging and 4 intermediate in
`g08_silver`, 5 marts in `g08_gold` (see [`lineage.md`](../lineage.md)). Only
dbt reads silver; analysts, finance, marketing and the ML team read gold
(`architecture.md`, Layers). The brief asks for daily freshness, and nothing
fresher.

Measured on 2026-11-06, on-demand pricing ([ADR-0004](0004-warehouse-pricing.md):
$7.50 per TiB, at least 10 MB billed per query and per table read), from
`target/run_results.json` and the job statistics:

| What | Figure |
| --- | --- |
| Build the 11 silver views | 0 bytes, under 1 s each: a view is a saved query |
| Build the 5 gold tables | 159 MiB billed, 10 s for the whole `dbt run`; the heaviest is `fct_order_items`, 58 MiB |
| Store gold | 34 MiB in all (`fct_order_items` 15, `fct_daily_demand` 12, `dim_product` 7) |
| Demand per country per day, read from the `fct_daily_demand` table | 10 MiB billed (the minimum; 4.9 MiB processed), 0.2 s |
| The same question if gold were views down to bronze | 52 MiB billed, 1.2 s, on every read |

The dbt cap is 100 MiB per query (`profiles.yml`). A first version of
`int_orders_deduplicated` read bronze twice and made `fct_order_items` need
108 MiB: through views, every model on a path pays for the reads of the whole
path.

## Options considered

| Option | For | Against |
|---|---|---|
| Everything as views | Always as fresh as bronze; nothing stored; nothing to rebuild | Every read pays the whole path from bronze: 52 MiB and 1.2 s for one question instead of 10 MiB and 0.2 s, for every consumer, every time. A heavier gold query would hit the 100 MiB cap |
| Everything as tables | Every read is a cheap scan, silver included | Silver stored a second time beside bronze, for one reader (dbt). Stale between runs at every layer, so a fix in staging shows nowhere until the next build |
| **Views, then tables** (silver views, gold tables) | Silver costs nothing to build and is always current; gold is a cheap, fast scan for the people who read it | A rebuild step: gold is only as fresh as the last `dbt build`. The build pays the full path once (159 MiB) |
| Incremental marts | Each run processes only the new rows: cheap rebuilds at scale | We must define "new", and our data arrives late on purpose: a twin order lands up to 4 days after its original, and the at-least-once connector can resend rows. A wrong filter or `unique_key` runs for months without an error. At 10 s per build there is nothing to save |

BigQuery's own materialised views (L04) are not an option for gold: L04
measured that one over daily demand saved nothing, and our marts join and
deduplicate, which they cannot.

## Criteria

| Criterion | All views | All tables | Views, then tables | Incremental |
| --- | --- | --- | --- | --- |
| Cost to read, per consumer query | -- (52 MiB) | ++ (10 MiB) | ++ (10 MiB) | ++ |
| Cost to build, per run | ++ (0) | - (silver stored too) | + (159 MiB) | ++ (new rows) |
| Freshness the brief asks (daily) | ++ | + | + (one build a day) | + |
| Risk of a silent error | ++ | ++ | ++ | -- (late rows) |
| Storage | ++ (none) | - | + (34 MiB) | + |

## Decision

Staging and intermediate models are views in `g08_silver`; marts are tables in
`g08_gold`, rebuilt in full by every `dbt build`. It is configured once per
folder in `transform/dbt_project.yml`, not in each model.

## Consequences

- **Easier:** consumers read small tables at the 10 MB minimum. A fix in
  staging reaches gold at the next build, and nothing in silver ever needs
  rebuilding or backfilling.
- **Harder:** gold is stale between builds. Until the L07 DAG runs `dbt build`
  daily, gold is as old as the last person who typed it.
- **To watch:** the build's billed bytes (159 MiB today, with a 100 MiB cap per
  query), and `fct_order_items`, which reads the most.
- **What would change our mind:**
  - *If the gold build took an hour* (bronze about 360 times larger than today,
    if it grows in proportion), we would make `fct_order_items` incremental on
    `(order_id, p_id)`, partitioned by `order_date`, and have each run reprocess
    at least the last 5 days so late twins and resent rows are still caught. It
    would cost us that definition of "new", and a unit test for it.
  - *If a consumer needed minute-fresh data*, no dbt materialisation would do:
    tables are as fresh as the last run, and views are only as fresh as bronze,
    which the connector fills once a day. We would need a streaming path (the
    clickstream topic of L03 into BigQuery), at the cost of a second pipeline to
    run and test. The brief asks for daily, so we do not build it.
  - *If silver acquired readers of its own* (analysts exploring, as the layer
    table allows), we would make the heaviest intermediate models tables, at
    the cost of storing them and rebuilding them on every run.
