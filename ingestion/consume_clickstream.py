"""Clickstream consumer: Kafka topic `clickstream` into bronze as Parquet.

Delivery guarantee: at-least-once. Offsets are committed only after the batch
they cover is written to the bucket, so a crash between the write and the
commit re-reads that batch: duplicates are possible (event_id identifies them),
losses are not.

Partitioned by event_time (dt=YYYY-MM-DD), the business day, like orders in
ADR-0002. A late event adds a file to a day that was already written.

Every event is validated against ingestion/clickstream.schema.json, chosen by
its schema_version. A message that is not JSON or fails validation goes to
bronze/_dlq/clickstream/ with the raw message, the reason and the time, and
the flow does not stop. Unknown extra fields are kept in `payload`.

Settings come from the environment: BRONZE_BUCKET, and KAFKA_BOOTSTRAP
(default localhost:9092). No credentials here: GCS uses Application Default
Credentials.

Usage: python ingestion/consume_clickstream.py          # runs until Ctrl-C
       python ingestion/consume_clickstream.py --drain  # stops when the topic is idle
"""
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import pyarrow as pa
import pyarrow.parquet as pq
from confluent_kafka import Consumer
from pyarrow import fs

BATCH = 5_000
POLL_SECONDS = 5
SCHEMA_FILE = Path(__file__).parent / "clickstream.schema.json"
VALIDATORS = {1: jsonschema.Draft202012Validator(json.loads(SCHEMA_FILE.read_text()))}

EVENTS = pa.schema([
    ("schema_version", pa.int64()),
    ("event_id", pa.string()),
    ("event_type", pa.string()),
    ("event_time", pa.string()),
    ("emitted_at", pa.string()),
    ("session_id", pa.string()),
    ("buyer_id", pa.string()),
    ("p_id", pa.string()),
    ("price", pa.float64()),
    ("qty", pa.int64()),
    ("kafka_partition", pa.int32()),
    ("kafka_offset", pa.int64()),
    ("payload", pa.string()),
])
FIELDS = [name for name in EVENTS.names if not name.startswith("kafka_") and name != "payload"]
DLQ = pa.schema([
    ("raw", pa.string()),
    ("reason", pa.string()),
    ("rejected_at", pa.string()),
    ("kafka_partition", pa.int32()),
    ("kafka_offset", pa.int64()),
])


def check(raw: bytes):
    """Return (event, None) if the message is valid, (None, reason) if not."""
    try:
        event = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, f"not JSON: {error}"
    if not isinstance(event, dict):
        return None, "not a JSON object"
    version = event.get("schema_version")
    validator = VALIDATORS.get(version) if type(version) is int else None
    if validator is None:
        return None, f"unknown schema_version: {version!r}"
    error = jsonschema.exceptions.best_match(validator.iter_errors(event))
    if error is not None:
        where = "/".join(map(str, error.absolute_path)) or "(root)"
        return None, f"{where}: {error.message}"
    return event, None


def write(gcs: fs.GcsFileSystem, path: str, rows: list, schema: pa.Schema) -> None:
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, filesystem=gcs)


def main() -> None:
    bucket = os.environ["BRONZE_BUCKET"]
    drain = "--drain" in sys.argv
    gcs = fs.GcsFileSystem()
    consumer = Consumer({
        "bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
        "group.id": "bronze-writer",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe(["clickstream"])
    accepted = rejected = 0

    try:
        while True:
            messages = consumer.consume(BATCH, timeout=POLL_SECONDS)
            if not messages:
                if drain:
                    break
                continue

            now = datetime.now(timezone.utc)
            good, bad = {}, []
            for m in messages:
                if m.error():
                    print(f"kafka error, skipped: {m.error()}", file=sys.stderr)
                    continue
                raw = m.value() or b""
                meta = {"kafka_partition": m.partition(), "kafka_offset": m.offset()}
                event, reason = check(raw)
                if event is None:
                    bad.append({"raw": raw.decode("utf-8", "replace"), "reason": reason,
                                "rejected_at": now.isoformat(), **meta})
                    continue
                row = {name: event.get(name) for name in FIELDS}
                row.update(meta, payload=raw.decode("utf-8"))
                good.setdefault(event["event_time"][:10], []).append(row)

            stamp = f"{now:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
            for day, rows in good.items():
                write(gcs, f"{bucket}/bronze/clickstream/dt={day}/part-{stamp}.parquet", rows, EVENTS)
            if bad:
                write(gcs, f"{bucket}/bronze/_dlq/clickstream/dt={now:%Y-%m-%d}/part-{stamp}.parquet", bad, DLQ)
            consumer.commit(asynchronous=False)

            batch_good = sum(len(rows) for rows in good.values())
            accepted += batch_good
            rejected += len(bad)
            print(f"batch: {batch_good} written to {len(good)} day(s), {len(bad)} to the DLQ; offsets committed")
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()
    print(f"done: {accepted} accepted, {rejected} rejected")


if __name__ == "__main__":
    main()