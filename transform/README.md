# transform (dbt)

The dbt project: silver and gold models, their tests, source freshness checks
and documentation. Arrives in **L05 · dbt and the medallion pattern**.

Named `transform/` rather than `dbt/` because the L05 project step places every
deliverable under `transform/` (`transform/models/sources.yml`,
`transform/models/staging/`, `transform/models/marts/`).

In **L06** the dbt runner gets its Dockerfile here. In **L10** the PII-redaction
model joins it.
