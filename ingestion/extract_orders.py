"""Incremental extractor: orders from the company's PostgreSQL into bronze.

Plain SQL through psycopg, no ORM, no framework. Connection settings come from
the standard libpq variables (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD)
and the bucket from BRONZE_BUCKET: nothing secret is in this file.

Delivery guarantee: at-least-once. The cursor (order_date, order_id) lives in
gs://$BRONZE_BUCKET/_state/extract_orders.json and is saved only after the
batch it covers is written, so a crash between the two re-sends that batch:
duplicates are possible, gaps are not. Updates and deletes in the source are
not seen, because no column records them.

Usage: python ingestion/extract_orders.py
"""
import json
import os
import sys
import time
from datetime import date, datetime, timezone

import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
from pyarrow import fs

BATCH = 50_000
ATTEMPTS = 5


def connect() -> psycopg.Connection:
    delay = 1
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return psycopg.connect(connect_timeout=5)
        except psycopg.OperationalError as error:
            if attempt == ATTEMPTS:
                raise
            reason = str(error).splitlines()[0]
            print(f"connection failed ({attempt}/{ATTEMPTS}): {reason}; retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)
            delay *= 2


def read_cursor(gcs: fs.GcsFileSystem, path: str):
    if gcs.get_file_info(path).type == fs.FileType.NotFound:
        return None
    with gcs.open_input_stream(path) as f:
        return json.loads(f.read())


def write_cursor(gcs: fs.GcsFileSystem, path: str, cursor: dict) -> None:
    with gcs.open_output_stream(path) as f:
        f.write(json.dumps(cursor, default=str).encode())


def main() -> None:
    bucket = os.environ["BRONZE_BUCKET"]
    gcs = fs.GcsFileSystem()
    state = f"{bucket}/_state/extract_orders.json"
    cursor = read_cursor(gcs, state)
    run = datetime.now(timezone.utc)
    prefix = f"{bucket}/bronze/postgres/orders/ingested_date={run:%Y-%m-%d}"
    total = 0

    with connect() as conn:
        while True:
            if cursor is None:
                sql = "SELECT * FROM orders ORDER BY order_date, order_id LIMIT %s"
                params = (BATCH,)
            else:
                sql = (
                    "SELECT * FROM orders WHERE (order_date, order_id) > (%s, %s) "
                    "ORDER BY order_date, order_id LIMIT %s"
                )
                params = (cursor["order_date"], cursor["order_id"], BATCH)
            with conn.cursor() as cur:
                cur.execute(sql, params)
                columns = [d.name for d in cur.description]
                rows = cur.fetchall()
            if not rows:
                break

            table = pa.Table.from_pylist([dict(zip(columns, row)) for row in rows])
            pq.write_table(table, f"{prefix}/part-{run:%H%M%S}-{total:07d}.parquet", filesystem=gcs)

            last = dict(zip(columns, rows[-1]))
            last_date = last["order_date"]
            cursor = {
                "order_date": last_date.isoformat() if isinstance(last_date, (date, datetime)) else last_date,
                "order_id": last["order_id"],
            }
            write_cursor(gcs, state, cursor)
            total += len(rows)
            print(f"wrote {len(rows)} rows, cursor now {cursor}")

    print(f"done: {total} new rows")


if __name__ == "__main__":
    main()