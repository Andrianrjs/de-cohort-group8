# Ingestion failure modes

Three paths write into bronze. This table says, for each failure, what happens
today. "Not handled" means we know and chose not to fix it yet. Last checked
2026-11-01.

Paths:
- **extractor**: `ingestion/extract_orders.py`, PostgreSQL `orders` →
  `bronze/postgres/orders/`. Batch, incremental, keyset cursor
  `(order_date, order_id)` saved in `gs://data-engineering-i1-g08/_state/extract_orders.json`.
- **consumer**: `ingestion/consume_clickstream.py`, Kafka `clickstream` →
  `bronze/clickstream/dt=<event_time day>/`. Offsets committed after the write.
- **connector**: Airbyte, the 7 tables. Not set up yet (our laptops cannot run
  Airbyte; route agreed with the teacher). Its rows will be added here.

| Failure | Handled? | By what | What happens if it occurs |
| --- | --- | --- | --- |
| New rows (orders) | Yes | extractor cursor | Next run reads only rows after the cursor. Tested: run 1 read 223,132 rows, run 2 read 3. |
| New events (clickstream) | Yes | consumer offsets | Next run starts at the last committed offset. Tested: 2,928 events, then only new ones. |
| Update of an order | **Not handled** | — | Invisible: no column records the change, so the cursor does not move. Bronze keeps the old values. |
| Delete of an order (cancellation, erasure) | **Not handled** | — | Invisible. The order stays in bronze and in any revenue built on it. Only CDC would see it (ADR-0003). |
| Order inserted later with an `order_date` before the cursor | **Not handled** | — | Missed for good: the keyset cursor has already passed that date. This is a gap, not a duplicate. |
| Source database down | Yes | extractor retry | 5 attempts, waiting 1, 2, 4, 8 s, then exits with an error; nothing is written and the cursor is unchanged. Tested: DB stopped, 3 failures (1 s, 2 s, 4 s), recovered, 5 rows. |
| Kafka down | Partly | confluent-kafka | The client reconnects by itself; the consumer waits. Not tested. |
| Malformed event | Yes | JSON Schema + DLQ | Rejected to `bronze/_dlq/clickstream/` with the raw message, the reason and the time; the flow continues. Tested: 2 broken events sent, both in `_dlq/…/part-20261101T192934-fac7521b.parquet`. |
| Malformed row in PostgreSQL | **Not handled** | — | A value pyarrow cannot convert crashes the run before the cursor is saved; every later run fails on the same batch until someone fixes it. |
| Schema change, new field in an event | Yes | `payload` column | The field is not a column but the full message is kept in `payload`. |
| Schema change, required field removed from events | Partly | DLQ | Every event goes to the DLQ: nothing is lost, but clickstream in bronze stops growing and nobody is alerted. |
| Schema change, new or dropped column in `orders` | **Not handled** | — | `SELECT *` writes files with a different shape into the same prefix; reading them together may fail in L04. If `order_date` or `order_id` is dropped, the extractor crashes. |
| Duplicate after a restart (extractor) | By design, not removed | at-least-once | A crash between the file write and the cursor save rewrites that batch. Silver must deduplicate on `order_id` (L05). |
| Duplicate after a restart (consumer) | By design, not removed | at-least-once | A crash between the write and the offset commit re-reads the batch. Silver must deduplicate on `event_id`. |
| Late event | By design | `event_time` partitions | A late event adds a new file to a day already written; that day's counts change afterwards. |
| Events older than Kafka retention while the consumer is down | **Not handled** | — | They are deleted from the topic before we read them: lost. Retention not checked yet. |
| Credential expires | **Not handled** | — | Happened on 2026-11-01 ("Reauthentication required"). The GCS write fails: the extractor exits without moving its cursor, the consumer does not commit, so nothing is lost, but nothing lands until a person logs in again. |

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

    gcloud auth application-default revoke

If the Airbyte connector needs a key, its name and the command that revokes it
go here.