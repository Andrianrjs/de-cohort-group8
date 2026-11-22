# ADR-0009: Spend is attributed by four labels on every resource, set through Terraform

- **Status:** accepted
- **Date:** 2026-11-22
- **Author:** Clémence Marco
- **Lesson:** L09

## Context

"What does the pipeline cost, and whose cost is it?" had no answer before L09:
every line of the bill was `data-engineering-i1`, a project shared by the whole
course, where our group is one tenant among several. Facts:

- **One project, many groups.** We cannot create projects, and the billing
  account is not ours: we can read which account pays, but not create a
  budget on it, nor enable the budgets API (`PERMISSION_DENIED`,
  `docs/costs.md`, section 3).
- **Everything we own is now declared** ([`infra/terraform/`](../../infra/terraform/), L08):
  a bucket and four datasets. Anything set in code is applied to all of them
  in one `apply` and checked by `plan` from then on.
- **Our largest line is queries** (`docs/costs.md`, section 4), and a query is
  billed to the job that ran it, not to the dataset it read.
- **Labels apply forward only**: a label set today does not relabel last
  month's lines.

## Options considered

| Option | Buys you | Costs you |
|---|---|---|
| **Labels on every resource (ours)** | one project, one bill; attribution is a `GROUP BY labels` in the billing export; set in code, so checked on every `plan` | labels apply forward only; nothing *enforces* them on a resource made by hand; they do not reach query jobs unless each tool sets job labels |
| A project per team | attribution for free (the project is the line), and a hard IAM boundary | a project to provision per team (we cannot create projects); cross-team data needs cross-project grants; the course gave us one |
| Tags instead of labels | inherited down the resource hierarchy; can be **required** by organisation policy | organisation-level setup (tag keys live at the org or project level, with IAM to bind them) that we do not have |
| Split the bill by hand | nothing to set up | somebody's afternoon, every month, and it is always wrong |

## Criteria

1. Possible **with our roles** in a shared project.
2. **Answers by query**, not by spreadsheet.
3. **Hard to forget**: a new resource gets attributed without anyone thinking.
4. Says **who answers** for a line, not only which layer.

Project-per-team fails 1, tags fail 1, by-hand fails 2. Labels meet 1 and 2,
meet 3 for whatever Terraform creates (provider `default_labels`), and 4 with
an `owner` key.

## Decision

Four keys on every resource in Terraform: `team` and `managed-by` from the
provider's `default_labels` (impossible to forget on a declared resource),
`component` and `owner` per resource. Convention and the reason for each key:
[`docs/costs.md`](../costs.md), section 1. The state bucket, outside Terraform,
is labelled by hand with the same keys and `managed-by=hand`.

What labels do **not** attribute today, recorded rather than hidden: query
spend (job labels are not set by dbt, `bq` or the DAG), our images in the
course's registry, and the taxonomy (no labels on that resource type).

## Consequences

- **Easier:** storage and anything resource-billed is attributable to a layer
  and a person by one query on the billing export; a resource without
  `managed-by` is, by definition, one made by hand that nobody declared.
- **Harder:** queries, our largest line, are only attributable by user, and
  since L07 every scheduled job runs as one member's login. Closing that needs
  job labels on every tool: dbt's `query-comment` with `job-label: true`,
  `--label` on every `bq query`, labels on the DAG's jobs. Not done this term.
- **To watch:** a cost line with no `team` label after 2026-11-22 is a
  resource made by hand: find it, declare it, label it.

### With ten teams

The answer is not "more labels". At ten teams on one project, labels stay
honest only if something enforces them, and the cheap thing to get wrong is
query spend, which labels on resources never catch. We would move to **a
project per team** (attribution and access boundary for free, shared data
published from one project to the others through authorised datasets or
Analytics Hub), keep labels **inside** each project for layer and owner, and
put **required tags** at the folder level so a resource without an owner cannot
be created at all. And each team would own its billing view, so that nobody
splits a bill by hand.
