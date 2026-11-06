# Lineage

What reads what, from bronze to gold. dbt draws it from the `source()` and
`ref()` calls in the SQL, so nobody maintains it by hand.

![dbt lineage graph, 2026-11-06](lineage.png)

Green: the seven bronze sources (`transform/models/sources.yml`). Blue, left to
right: staging, intermediate, marts, then the singular tests and the unit test
that read them. Captured on 2026-11-06 from `dbt docs serve`, full graph.

To see it live, from `transform/` inside the container (see its README):

```bash
dbt docs generate
dbt docs serve --host 0.0.0.0 --port 8080
```

then open <http://localhost:8080> and click the graph icon, bottom right.

## If the most upstream source changed shape tomorrow

Our most upstream source is the shop's PostgreSQL database, and its `orders`
table feeds the most: `dbt ls --select source:bronze.orders+` lists six models
(`stg_orders`, `int_orders_deduplicated`, `int_order_items`, `fct_order_items`,
`fct_daily_demand`, `dim_date`) and 31 tests. If a column were renamed or
retyped there, we would look at four places, in this order. First the connector
(`ingestion/extract_tables.py`): it would write the new shape into the next
`ingested_date=` folder, beside folders in the old shape, and
`orders_external` reads all of them at once, so BigQuery could refuse the
mixed files or read the old ones as NULL. Second the external table
(`warehouse/01_external_tables.sql`): its schema was read from the files when
it was created, so it needs re-running, as `product.price` already showed when
its 20 decimals made the column unreadable. Third the single staging model
that reads the table, `stg_orders`: it is the only model that names bronze's
columns, so a rename is fixed there once and nothing downstream changes.
Last, the tests on the path, which tell us whether the fix held. They catch a
missing column, a NULL or an unknown value, but not a column that keeps its
name and changes its meaning (a price suddenly in cents would pass every test
we have). That kind of change has to be caught by reading the source, and
recorded in `docs/data-dictionary.md`.
