# Architecture

> Update this page at the end of every lesson. It is the diagram you present at
> the oral defence.

## Context

Albert's Marketplace is a European beauty marketplace whose shop, analysts and
nightly CSV export all run on one PostgreSQL database. The analysts need one
agreed revenue figure, with history, without slowing down checkout. The ML team
needs units sold per product, per country, per day, refreshed daily and tested,
to forecast demand. Daily freshness is enough for every consumer. The platform
holds EU customers' personal data, so it must comply with the GDPR: passwords
and card numbers never enter it, and access is granted per layer.

## Target architecture

```mermaid
flowchart LR
  subgraph src[Sources]
    pg[(PostgreSQL<br/>shop database)]
    cs[[Clickstream<br/>events]]
  end

  subgraph gcs[Cloud Storage: lake]
    bronze[(Bronze<br/>raw Parquet,<br/>partitioned by date)]
  end

  subgraph bq[BigQuery: warehouse]
    silver[(Silver<br/>cleaned, deduplicated,<br/>no secrets)]
    gold[(Gold<br/>star schemas,<br/>e.g. daily demand)]
  end

  pg -- "extract, secrets excluded" --> bronze
  cs -- "consume" --> bronze
  bronze -- "external tables + dbt (ELT)" --> silver
  silver -- "dbt" --> gold
  gold --> bi[Analysts / BI]
  gold --> ml[ML team<br/>demand forecast]
```

Two-tier platform on Google Cloud, chosen in [ADR-0001](adr/0001-target-architecture.md).
Ingestion tools (L03), orchestration (L07) and infrastructure as code (L08) are
added to this diagram as they are built.

## Layers

| Layer | What lands here | What it guarantees | Who reads it |
| --- | --- | --- | --- |
| Bronze | Every source table and event, as it arrived, as Parquet in Cloud Storage, partitioned by ingestion date | Nothing that arrived is lost or changed; any later layer can be rebuilt from it. Secrets (`pwd`, `card_no`, `cvv`) are never here | Data engineers only |
| Silver | Cleaned tables in BigQuery: types cast, duplicate orders removed, one row per business key | One agreed version of each fact; tested; no secrets; personal data identified | Data engineers, analysts for exploration |
| Gold | Star schemas built for a named question (first: daily demand) | Answers one named question with a stated grain; figures computed once, so every report agrees | Analysts, BI tools, ML team |

## Decisions

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](adr/0001-target-architecture.md) | Two-tier platform: raw files in Cloud Storage, modelled layers in BigQuery | Accepted |

## Change log

| Lesson | What changed |
| --- | --- |
| L01 | First version: target architecture, medallion layers and their guarantees |
