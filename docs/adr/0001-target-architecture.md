# ADR-0001: Build a two-tier platform, raw files in Cloud Storage and modelled layers in BigQuery

- **Status:** accepted
- **Date:** 2026-10-26
- **Author:** Rajesy Ny Andrian Raveloarimanga
- **Lesson:** L01

## Context

Albert's Marketplace runs on one PostgreSQL database of 25 tables, in third
normal form, that serves both the web shop and the analysts (course brief, L01).

- **Analytical load on the shop:** analysts query the tables that checkout
  writes to, during shop hours.
- **Figures that disagree:** reports compute revenue in different ways; the
  source contains duplicate orders and each report treats them differently.
- **No history:** the database keeps only the current state (a product's
  price today, not last March).
- **Secrets next to analytics:** saved cards (`card_no`, `cvv`) and passwords
  (`pwd`) sit in tables analysts can read; a nightly CSV copies selected tables
  into spreadsheets with no access control.
- **A new need:** the ML team wants clean, tested data every day: units sold
  per product, per country, per day, to forecast demand.

The data is mostly structured (orders, customers), plus semi-structured product
details (JSON), unstructured review texts and photo links, and a clickstream.
Daily freshness is enough for every consumer named in the brief. The team is
three students, so managed services are preferred over clusters we would run.
The data includes personal data of EU customers, so the GDPR applies.

## Options considered

| Option | For | Against |
| --- | --- | --- |
| Data warehouse only | Fast SQL for BI; strong access control; one place for the agreed figures | Every source must be modelled before loading; raw history is not kept, so a wrong rule cannot be replayed; poor for review text and ML file access |
| Data lake only | Cheapest storage; takes every format as it arrives; raw history kept | No transactions, indexes or fine access control on its own; BI on raw files is slow; risk of a "data swamp" with nobody agreeing on revenue |
| Two-tier: lake + warehouse | Raw data kept cheaply and replayable (bronze); modelled, governed tables for BI and ML (silver, gold); each tier does what it is good at | Data lives in two places that must be kept in step; two sets of permissions to manage |
| Lakehouse | One storage layer for BI and ML; ACID and versioning on files through an open table format | Needs a table format (Delta, Iceberg, Hudi) and a catalogue we would have to run and learn; more operations work for a three-person team; the defining paper is vendor-written |

## Criteria

Scores: ++ strong fit, + fit, - weak fit, -- poor fit.

| Criterion | Warehouse | Lake | Two-tier | Lakehouse |
| --- | --- | --- | --- | --- |
| **Workload:** BI reports *and* a daily ML feed | + | - | ++ | ++ |
| **Data types:** tables, JSON, review text, photo links, clickstream | - | ++ | ++ | ++ |
| **Freshness:** daily is enough; nothing needs seconds | ++ | + | ++ | ++ |
| **Team and skills:** three people, SQL first, managed services | ++ | - | + | -- |
| **Cost:** storage cheap, compute only when queried | - | ++ | + | + |
| **Governance:** GDPR, secrets excluded, access per layer | ++ | -- | + | + |

The lakehouse matches the two-tier option on workload and data types, but
loses on team and skills: the guarantees it adds over two-tier come from a
table format we would have to operate, and no consumer in the brief needs them.

## Decision

We build a two-tier platform on Google Cloud: raw data lands unchanged as
partitioned Parquet in Cloud Storage (bronze), and the cleaned and modelled
layers (silver, gold) are built in BigQuery with SQL (ELT). Passwords and card
numbers are removed at extraction and never reach the platform.

## Consequences

- **Easier:**
  - one agreed revenue figure, computed once in gold;
  - analysts and the ML team stop querying the shop's database;
  - a wrong cleaning rule can be fixed and replayed from bronze;
  - history is kept from the first ingestion onwards.
- **Harder:**
  - data exists in two places, so bronze and BigQuery must stay in step;
  - two permission models (Cloud Storage and BigQuery) to keep least-privilege;
  - pipelines and their failure modes become our responsibility (L03).
- **To watch:**
  - BigQuery cost per query: scanned bytes grow with history (L04, L09);
  - secrets must be excluded at the connector, never filtered downstream (L03);
  - if consumers ever need sub-hour freshness, or several engines must write
    the same tables, revisit this ADR and consider a lakehouse with an open
    table format.
