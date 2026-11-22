# ADR-0010: Access is granted by data class, enforced with policy tags on columns

- **Status:** accepted
- **Date:** 2026-11-22
- **Author:** Clémence Marco
- **Lesson:** L10

## Context

The platform holds EU customers' personal data (GDPR): names, emails, phone
numbers and home addresses in bronze, a person's identifier (`buyer_id`) in
the warehouse and silver, and free text written by customers. Until L10,
access was whatever Google's defaults gave: every project Viewer could read
every bronze file (`infra/iam.md`), and every column of every table was
readable by anyone who could read the table.

Facts that constrain the choice:

- **Personal columns are few, and spread.** Of the ~150 columns classified in
  [`docs/governance.md`](../governance.md), 4 names carry a person's identifier
  (`buyer_id`, `c_id`, `address_id` and the bronze contact columns), but they
  appear in 4 datasets and, through L04 copies, in several tables each
  (`orders` and `orders_month` hold the same `buyer_id`).
- **New tables keep appearing**: every dbt model, every L04-style copy. A rule
  that has to be re-applied by hand to each new table will be forgotten.
- **Consumers want the table, not the person**: the ML team and analysts read
  gold, which has no personal column; what they would lose to a coarse rule is
  the non-personal columns next to the personal ones.
- **Our roles are limited**: no project IAM, resource-level only.

## Options considered

| Option | Buys you | Costs you |
|---|---|---|
| **Classify columns, grant on the class (ours)** | one rule (who reads `pii-identifier`) survives new tables: tag the column, the existing grant applies; the refusal is in the audit log; the rest of the table stays readable | two grants to reason about (the table's and the tag's); a tag that is not attached, or a taxonomy with enforcement off, **silently protects nothing**; tags only attach to stored columns (not views over external tables) |
| A view per consumer | exactly the right shape for each consumer; no tagging | one view to maintain per consumer, forever; a new column in the base table is exposed or missed depending on `SELECT *`; the base table still needs its own protection |
| A dataset per sensitivity level | simple, coarse, hard to get wrong: a dataset grant is one line | the same data copied twice (a personal and a cleaned copy) and two things to keep in step; our layers already *are* datasets, so it would double them |
| Trust people not to query it | nothing to build | it is not a control, and the audit log will eventually prove it |

## Criteria

1. **Survives the next table** without anyone remembering to do something.
2. **Deny by default** for personal columns, while non-personal columns of the
   same table stay usable.
3. **Provable**: a refusal we can show, and an audit trail.
4. **Within our roles** in a shared project.
5. **Cost of being wrong**: what happens when someone forgets a step.

## Decision

Classify every column (seven classes, an owner per column:
`docs/governance.md`), grant by class, and **enforce two classes with policy
tags**: `pii-identifier` and `unclassified-free-text`, in a taxonomy declared
in Terraform with fine-grained access control activated; Engineers are the only
Fine-Grained Readers. Applied to the 8 personal or free-text columns of
`g08_warehouse`, to be verified by a refusal.

**What the verification found (2026-11-22).** The refusal did not happen: our
own accounts inherit `datacatalog.categories.fineGrainedGet` from above the
tag (`testIamPermissions` grants it while the tag's own policy is empty), so
the tags protect nothing against anyone holding that inherited grant
(`docs/governance.md`, section 3). We keep the decision: the configuration is
the one the mechanism requires, the readers are declared in Terraform, and it
takes effect without any change on our side once the project-level grant is
removed. The failure mode it exposes is the one criterion 3 exists for:
configuration is intent, a refusal is proof, and we could not produce one.

It wins on criteria 1 to 3: a new copy of `orders` is protected by tagging one
column, with no new grant; non-personal columns stay readable; a refused query
is the proof. On criterion 5 it is the option that fails worst: **a column
nobody tagged is simply open**, with nothing to say so. We accept it because the
other options fail the same way one level up (a view nobody restricted, a copy
in the wrong dataset), and because a list of tagged columns is checkable: the
next step is a test that compares `INFORMATION_SCHEMA.COLUMN_FIELD_PATHS`
(`policy_tags`) with the classification and fails the build on a personal
column without a tag, the way `assert_no_secret_or_address_columns` already
does for gold.

Combined, where tags cannot reach, with the coarse option: **narrowed resource
grants** (project Viewers removed from the bronze bucket), because the
classification's most sensitive columns (`pii.contact`) live in files and in
external tables, where column tags do not apply.

## Consequences

- **Easier:** "who can read customers' identifiers?" has a one-line answer
  (the tag's readers), and the same answer for every table that carries one.
  Gold stays open to its consumers: it has no tagged column.
- **Harder:** two grants per question ("can she read the table" and "can she
  read the tag"); a DML on a tagged column (the erasure runbook's `UPDATE`)
  needs the tag; a taxonomy cannot carry our labels.
- **To watch:** that the taxonomy's enforcement stays on, that every new
  personal column gets its tag (the test above), and that nobody holds
  `fineGrainedGet` above the tag: today the teaching project's own grant does
  (reported to the teaching team).
- **Gaps we accept today, written in `docs/governance.md`**: `buyer_id` is
  still readable in silver views and bronze external tables (no column tags
  there); project Viewers still have BigQuery's default read on our datasets.
- **What would change our mind:** if most consumers needed personal data in a
  differently shaped form (a marketing team needing contacts, a support team
  needing order history per person), views per consumer would fit better than
  tags. If the personal columns sat together in a few tables, a separate
  dataset would be simpler and harder to get wrong than tags.
