# Ingestion failure modes

Three paths write into bronze. This table says, for each failure, what happens
today. "Not handled" means we know and chose not to fix it yet. Last checked
2026-11-03.

Paths:

- **extractor**: `ingestion/extract_orders.py`, PostgreSQL `orders` →
  `bronze/postgres/orders/`. Batch, incremental, keyset cursor
  `(order_date, order_id)` saved in `gs://data-engineering-i1-g08/_state/extract_orders.json`.
- **consumer**: `ingestion/consume_clickstream.py`, Kafka `clickstream` →
  `bronze/clickstream/dt=<event_time day>/`. Offsets committed after the write.
- **connector**: `ingestion/extract_tables.py` with `ingestion/connector_streams.json`,
  9 PostgreSQL tables → `bronze/connector/<table>/`. Hand-written instead of
  Airbyte (our laptops cannot run Airbyte; route agreed with the teacher).
  `orders` and `order_items` are incremental, cursor saved in
  `_state/connector/<table>.json`; the other 7 are full snapshots, each closed
  by a `_SUCCESS` marker. Only the columns listed in the JSON are read;
  `pwd`, `card_no` and `cvv` are on a deny-list and the script refuses to start
  if the allow-list contains one.

| Failure | Handled? | By what | What happens if it occurs |
| --- | --- | --- | --- |
| New rows (orders) | Yes | extractor cursor | Next run reads only rows after the cursor. Tested: run 1 read 223,132 rows, run 2 read 3. |
| New rows (connector, `orders` and `order_items`) | Yes | connector cursors | Tested 2026-11-03: run 1 read 226,724 orders and 416,161 order items; run 2 read 1 and 1, the order `226725` the load generator inserted between the two runs. Cursor after run 2: `["2026-10-01", 226725]`. |
| New, changed or deleted rows (connector, the 7 snapshot tables) | Yes | full refresh | Every run re-reads the whole table, so changes and deletes appear in the next snapshot. Tested: both runs read the same counts (e.g. `product` 42,858, `customer` 130,995). Older snapshots stay in bronze: silver must read only the latest one with `_SUCCESS`. |
| New events (clickstream) | Yes | consumer offsets | Next run starts at the last committed offset. Tested: 2,928 events, then only new ones. |
| Update of an order | **Not handled** | — | Extractor and connector alike: no column records the change, so the cursor does not move. Bronze keeps the old values. |
| Delete of an order (cancellation, erasure) | **Not handled** | — | Invisible to both incremental paths. The order stays in bronze and in any revenue built on it. Only CDC would see it (ADR-0003). |
| Order inserted later with an `order_date` before the cursor | **Not handled** | — | Missed for good: the keyset cursor has already passed that date. The connector's `order_items` cursor uses the same `order_date` through a join, so that order's items are missed too. This is a gap, not a duplicate. |
| Source database down | Yes | `connect()` retry | 5 attempts, waiting 1, 2, 4, 8 s, then exits with an error; nothing is written and the cursor is unchanged. Tested on the extractor: DB stopped, 3 failures (1 s, 2 s, 4 s), recovered, 5 rows. The connector imports the same `connect()`; not re-tested on it. |
| Kafka down | Partly | confluent-kafka | The client reconnects by itself; the consumer waits. Not tested. |
| Malformed event | Yes | JSON Schema + DLQ | Rejected to `bronze/_dlq/clickstream/` with the raw message, the reason and the time; the flow continues. Tested: 2 broken events sent, both in `_dlq/…/part-20261101T192934-fac7521b.parquet`. |
| Malformed row in PostgreSQL | **Not handled** | — | A value pyarrow cannot convert crashes the run before the cursor is saved; every later run fails on the same batch until someone fixes it. Same for the connector. |
| Schema change, new field in an event | Yes | `payload` column | The field is not a column but the full message is kept in `payload`. |
| Schema change, required field removed from events | Partly | DLQ | Every event goes to the DLQ: nothing is lost, but clickstream in bronze stops growing and nobody is alerted. |
| Schema change, new or dropped column in `orders` (extractor) | **Not handled** | — | `SELECT *` writes files with a different shape into the same prefix; reading them together may fail in L04. If `order_date` or `order_id` is dropped, the extractor crashes. |
| Schema change, new column in a connector table | Yes | allow-list | The new column is not read, so a new secret column cannot leak; it is also silently missing until someone adds it to `connector_streams.json`. `--dry-run` lists it as "not carried". |
| Schema change, listed column dropped in a connector table | Partly | column check | The run stops with "listed column(s) not in the source" before writing anything; nothing lands until the JSON is fixed. |
| Duplicate after a restart (extractor, connector incremental) | By design, not removed | at-least-once | A crash between the file write and the cursor save rewrites that batch. Silver must deduplicate on `order_id`, and on `(order_id, p_id)` for `order_items` (L05). Measured: no re-read between two clean runs. |
| Connector stopped in the middle of a snapshot | Yes | `_SUCCESS` marker | The partial snapshot has no `_SUCCESS` and must be ignored; the next run writes a complete one. Not tested. |
| Snapshots piling up in bronze | **Not handled** | — | Each run stores a new full copy of the 7 snapshot tables (about 900,000 rows). Whether the lifecycle rule of ADR-0002 covers `bronze/connector/` is not checked. |
| Duplicate after a restart (consumer) | By design, not removed | at-least-once | A crash between the write and the offset commit re-reads the batch. Silver must deduplicate on `event_id`. |
| Late event | By design | `event_time` partitions | A late event adds a new file to a day already written; that day's counts change afterwards. |
| Events older than Kafka retention while the consumer is down | **Not handled** | — | They are deleted from the topic before we read them: lost. Retention not checked yet. |
| Credential expires | **Not handled** | — | Happened on 2026-11-01 ("Reauthentication required"). The GCS write fails: the scripts exit without moving their cursor, the consumer does not commit, so nothing is lost, but nothing lands until a person logs in again. On 2026-11-03 the `gcloud` CLI session asked for reauthentication while the connector kept writing: the scripts use Application Default Credentials, a separate login that expires on its own schedule. |

## Where the credentials live

- **PostgreSQL**: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
  exported in the shell of the person running the job, on their laptop. They
  are the local mock company's development credentials. Nobody else can read
  them; they disappear when the terminal closes.
- **GCS**: Application Default Credentials of the person running the job
  (`gcloud auth application-default login`), stored in `~/.config/gcloud/` on
  their laptop, readable only by that user. No service-account key and no
  HMAC key has been created.
- **Kafka**: none; the local broker has no authentication.
- **Not in the repository**: no `.env`, no key file. `.gitignore` excludes
  `.env*`; `git log -p | grep -i password` returns no secret.

To revoke the GCS credentials on a laptop:

```
gcloud auth application-default revoke
```

The hand-written connector uses the same variables and the same Application
Default Credentials as the extractor: it created no new key.
