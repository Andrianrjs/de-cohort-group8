"""Connector, by hand: the company's PostgreSQL tables into bronze, one stream each.

Route 3 of lesson 3: our laptops cannot run Airbyte, so this script does what
the connection would have done. Its configuration, the equivalent of an
exported Airbyte connection, is ingestion/connector_streams.json: one entry per
stream, with its mode, its cursor and the columns it carries.

Columns are an allow-list. A column that is not listed is never selected, so a
column added to the source lands nowhere until someone adds it on purpose.
customer.pwd, payment_details.card_no and payment_details.cvv are also on a
deny-list: the script refuses to start if the allow-list names one of them,
and checks again on every batch before it is written.

Connection settings come from the standard libpq variables (PGHOST, PGPORT,
PGDATABASE, PGUSER, PGPASSWORD) and the bucket from BRONZE_BUCKET: nothing
secret is in this file or in its configuration.

Delivery guarantee: at-least-once for incremental streams, whose cursor in
gs://$BRONZE_BUCKET/_state/connector/<table>.json is saved only after the batch
it covers is written; for full-refresh streams, a snapshot counts only once its
_SUCCESS marker is written, so a crash leaves a partial snapshot that readers
must ignore, never a mix of two. Full-refresh streams see updates and deletes
at the next snapshot; incremental streams do not see them at all.

Like Airbyte, every row gets two columns the source does not have:
_connector_raw_id (a random UUID) and _connector_extracted_at (the run's start).

Usage: python ingestion/extract_tables.py [--dry-run] [table ...]
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
from psycopg import sql
from pyarrow import fs

from extract_orders import connect, read_cursor, write_cursor

BATCH = 50_000
CONFIG = Path(__file__).with_name("connector_streams.json")


def load_config() -> dict:
    config = json.loads(CONFIG.read_text())
    for stream in config["streams"]:
        denied = set(config["deny"].get(stream["table"], [])) & set(stream["columns"])
        if denied:
            sys.exit(f"{stream['table']}: {', '.join(sorted(denied))} is on the deny-list; refusing to start")
    return config


def source_columns(conn: psycopg.Connection, table: str) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s ORDER BY ordinal_position",
            (table,),
        )
        return [row[0] for row in cur.fetchall()]


def check(conn: psycopg.Connection, stream: dict, deny: set) -> None:
    """Compare the stream with the source, the way Airbyte's schema tab would."""
    table = stream["table"]
    present = source_columns(conn, table)
    if not present:
        raise RuntimeError(f"{table}: table not found in the source")
    missing = [c for c in stream["columns"] if c not in present]
    if missing:
        raise RuntimeError(f"{table}: listed column(s) not in the source: {', '.join(missing)}")
    print(f"{table} [{stream['mode']}]: carries {', '.join(stream['columns'])}")
    excluded = [c for c in present if c in deny]
    if excluded:
        print(f"  excluded (deny-list): {', '.join(excluded)}")
    unlisted = [c for c in present if c not in stream["columns"] and c not in deny]
    if unlisted:
        print(f"  not carried (not in the allow-list): {', '.join(unlisted)}")

    if stream["mode"] == "incremental":
        # A keyset cursor that is not unique can split rows sharing a value
        # across two batches, and the second batch's ">" then skips them.
        key = sql.SQL(", ").join(sql.SQL(e) for e in stream["cursor"])
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SELECT count(*) - count(DISTINCT ({})) FROM {}").format(key, sql.SQL(stream["from"])))
            shared = cur.fetchone()[0]
        if shared:
            raise RuntimeError(f"{table}: cursor {stream['cursor']} is not unique ({shared} rows share a value)")


def write(gcs: fs.GcsFileSystem, path: str, records: list[dict], stream: dict, deny: set, run: datetime) -> None:
    rows = [
        {
            **{c: record[c] for c in stream["columns"]},
            "_connector_raw_id": str(uuid.uuid4()),
            "_connector_extracted_at": run,
        }
        for record in records
    ]
    table = pa.Table.from_pylist(rows)
    # load_config already refused such a configuration; this is the last gate
    # before bronze, in case the code above ever changes.
    leaked = set(table.column_names) & deny
    if leaked:
        raise RuntimeError(f"{stream['table']}: {', '.join(sorted(leaked))} reached the writer; nothing written")
    pq.write_table(table, path, filesystem=gcs)


def run_incremental(conn, gcs, bucket: str, stream: dict, deny: set, run: datetime) -> int:
    table = stream["table"]
    state = f"{bucket}/_state/connector/{table}.json"
    cursor = read_cursor(gcs, state)
    prefix = f"{bucket}/bronze/connector/{table}/ingested_date={run:%Y-%m-%d}"
    exprs = [sql.SQL(e) for e in stream["cursor"]]
    key = sql.SQL(", ").join(exprs)
    select = sql.SQL(", ").join(
        [sql.SQL("t.{}").format(sql.Identifier(c)) for c in stream["columns"]]
        + [sql.SQL("{} AS {}").format(e, sql.Identifier(f"_cursor_{i}")) for i, e in enumerate(exprs)]
    )
    total = 0
    while True:
        if cursor is None:
            where, params = sql.SQL(""), []
        else:
            placeholders = sql.SQL(", ").join([sql.Placeholder()] * len(exprs))
            where, params = sql.SQL("WHERE ({}) > ({})").format(key, placeholders), cursor
        query = sql.SQL("SELECT {} FROM {} {} ORDER BY {} LIMIT {}").format(
            select, sql.SQL(stream["from"]), where, key, sql.Placeholder()
        )
        with conn.cursor() as cur:
            cur.execute(query, [*params, BATCH])
            names = [d.name for d in cur.description]
            rows = cur.fetchall()
        if not rows:
            break
        records = [dict(zip(names, row)) for row in rows]
        write(gcs, f"{prefix}/part-{run:%H%M%S}-{total:07d}.parquet", records, stream, deny, run)
        cursor = [records[-1][f"_cursor_{i}"] for i in range(len(exprs))]
        write_cursor(gcs, state, cursor)
        total += len(rows)
        print(f"  wrote {len(rows)} rows, cursor now {cursor}")
    return total


def run_full_refresh(conn, gcs, bucket: str, stream: dict, deny: set, run: datetime) -> int:
    table = stream["table"]
    prefix = f"{bucket}/bronze/connector/{table}/snapshot={run:%Y%m%dT%H%M%SZ}"
    select = sql.SQL(", ").join(sql.Identifier(c) for c in stream["columns"])
    total = 0
    # A named cursor is read on the server in batches, so a 200,000-row table
    # never sits in memory at once.
    with conn.cursor(name=f"snapshot_{table}") as cur:
        cur.execute(sql.SQL("SELECT {} FROM {}").format(select, sql.Identifier(table)))
        while rows := cur.fetchmany(BATCH):
            names = [d.name for d in cur.description]
            write(gcs, f"{prefix}/part-{total:07d}.parquet", [dict(zip(names, r)) for r in rows], stream, deny, run)
            total += len(rows)
    with gcs.open_output_stream(f"{prefix}/_SUCCESS") as f:
        f.write(json.dumps({"rows": total, "extracted_at": run.isoformat()}).encode())
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Hand-written connector: PostgreSQL tables into bronze.")
    parser.add_argument("--dry-run", action="store_true", help="check the configuration against the source; write nothing")
    parser.add_argument("tables", nargs="*", help="streams to run (default: all)")
    args = parser.parse_args()

    config = load_config()
    unknown = set(args.tables) - {s["table"] for s in config["streams"]}
    if unknown:
        sys.exit(f"not in {CONFIG.name}: {', '.join(sorted(unknown))}")
    streams = [s for s in config["streams"] if not args.tables or s["table"] in args.tables]

    bucket = None if args.dry_run else os.environ["BRONZE_BUCKET"]
    gcs = None if args.dry_run else fs.GcsFileSystem()
    run = datetime.now(timezone.utc)
    failed = []
    with connect() as conn:
        for stream in streams:
            deny = set(config["deny"].get(stream["table"], []))
            try:
                check(conn, stream, deny)
                if args.dry_run:
                    continue
                runner = run_incremental if stream["mode"] == "incremental" else run_full_refresh
                print(f"  {runner(conn, gcs, bucket, stream, deny, run)} new rows")
            except psycopg.OperationalError:
                # The connection itself is gone: every later stream would fail
                # the same way. Cursors already saved stay valid.
                raise
            except (RuntimeError, psycopg.Error, OSError) as error:
                conn.rollback()
                failed.append(stream["table"])
                print(f"{stream['table']}: FAILED: {error}", file=sys.stderr)
    if failed:
        sys.exit(f"failed streams: {', '.join(failed)}")
    print("done" + (" (dry run, nothing written)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
