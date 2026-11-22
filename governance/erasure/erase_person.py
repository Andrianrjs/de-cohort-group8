"""Erase one person from bronze (docs/runbooks/erasure.md, step 3).

A person is a customer id: `c_id` in customer and customer_shipping, the same
value as `buyer_id` in orders and review (data dictionary #10). The rule,
decided in docs/governance.md, section 4:

  - rows that ARE the person (customer, customer_shipping, the shipping_details
    of their addresses, the payment_details of their orders): DELETED;
  - rows that RECORD what they did (orders, review): KEPT, with buyer_id
    replaced by a tombstone, so revenue and demand do not change.

It scans every Parquet file under gs://$BRONZE_BUCKET/bronze/ (connector,
extractor, legacy export), whatever its folder, by column name, and rewrites in
place only the files that hold the person. `find` (default) changes nothing.

Run it with the ingestion image (PowerShell, from the repository root):

  $REPO = "europe-west1-docker.pkg.dev/data-engineering-i1/dataeng"
  docker run --rm `
    -v "${PWD}/governance/erasure:/erasure:ro" `
    -v "$env:APPDATA/gcloud/application_default_credentials.json:/secrets/adc.json:ro" `
    -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json `
    -e BRONZE_BUCKET=data-engineering-i1-g08 `
    "$REPO/group8-ingestion:2026-11-18-a6db6ab" python /erasure/erase_person.py <c_id> find

then the same with `apply`. Every byte read is egress from Google to this
laptop: the whole bronze layer (~0.1 to 0.3 GiB) costs about $0.01 to $0.04.
"""

import os
import sys
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from pyarrow import fs

TOMBSTONE_TEXT = "ERASED"
TOMBSTONE_INT = -1
PERSON_COLUMNS = {"c_id"}  # rows that are the person: deleted
ACTOR_COLUMNS = {"buyer_id"}  # rows that record what the person did: tombstoned
ADDRESS_PII = {"street_address", "phone", "zip", "city"}  # an address row
PAYMENT_PII = {"billing_address", "expiry_date"}  # a payment row
UNHANDLED = {"customer_id", "user_id"}  # reported, never touched automatically


def files(gcs: fs.GcsFileSystem, bucket: str) -> list[str]:
    selector = fs.FileSelector(f"{bucket}/bronze", recursive=True)
    return sorted(
        i.path for i in gcs.get_file_info(selector) if i.type == fs.FileType.File and i.path.endswith(".parquet")
    )


def read(gcs: fs.GcsFileSystem, path: str, columns=None) -> pa.Table:
    # ParquetFile, not read_table: no hive partition column added from the path.
    with gcs.open_input_file(path) as f:
        return pq.ParquetFile(f).read(columns=columns)


def as_text(column: pa.ChunkedArray) -> pa.ChunkedArray:
    return pc.cast(column, pa.string())


def matches(table: pa.Table, column: str, values: set[str]) -> pa.ChunkedArray:
    return pc.fill_null(pc.is_in(as_text(table[column]), value_set=pa.array(sorted(values), pa.string())), False)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: erase_person.py <c_id> [find|apply]")
    person = sys.argv[1]
    action = sys.argv[2] if len(sys.argv) > 2 else "find"
    bucket = os.environ["BRONZE_BUCKET"]
    gcs = fs.GcsFileSystem()
    started = time.time()

    paths = files(gcs, bucket)
    schemas = {}
    for p in paths:
        with gcs.open_input_file(p) as f:
            schemas[p] = pq.ParquetFile(f).schema_arrow
    print(f"{len(paths)} parquet files under gs://{bucket}/bronze/")

    # Pass 1: the person's addresses and payments, from the rows that name them.
    addresses, payments = set(), set()
    for p, schema in schemas.items():
        names = set(schema.names)
        if "c_id" in names and "address_id" in names:
            t = read(gcs, p, ["c_id", "address_id"])
            addresses |= set(as_text(t.filter(matches(t, "c_id", {person}))["address_id"]).to_pylist())
        if "buyer_id" in names and "payment_id" in names:
            t = read(gcs, p, ["buyer_id", "payment_id"])
            payments |= set(as_text(t.filter(matches(t, "buyer_id", {person}))["payment_id"]).to_pylist())
    addresses.discard(None)
    payments.discard(None)
    print(f"addresses of {person}: {sorted(addresses)}")
    print(f"payments of {person}: {len(payments)}")

    # Pass 2: every file holding the person, and what happens to it.
    touched = 0
    for p, schema in schemas.items():
        names = set(schema.names)
        relevant = (names & (PERSON_COLUMNS | ACTOR_COLUMNS | UNHANDLED)) or (
            "address_id" in names and names & ADDRESS_PII
        ) or ("payment_id" in names and names & PAYMENT_PII)
        if not relevant:
            continue
        table = read(gcs, p)
        delete = pa.chunked_array([pa.array([False] * table.num_rows)])
        for c in names & PERSON_COLUMNS:
            delete = pc.or_(delete, matches(table, c, {person}))
        if "address_id" in names and names & ADDRESS_PII and addresses:
            delete = pc.or_(delete, matches(table, "address_id", addresses))
        if "payment_id" in names and names & PAYMENT_PII and payments:
            delete = pc.or_(delete, matches(table, "payment_id", payments))
        tomb = {c: matches(table, c, {person}) for c in names & ACTOR_COLUMNS}
        unhandled = {c: pc.sum(matches(table, c, {person})).as_py() or 0 for c in names & UNHANDLED}
        n_delete = pc.sum(delete).as_py() or 0
        n_tomb = {c: pc.sum(m).as_py() or 0 for c, m in tomb.items()}
        if not n_delete and not any(n_tomb.values()) and not any(unhandled.values()):
            continue
        touched += 1
        print(f"gs://{p}: delete {n_delete} row(s); tombstone {n_tomb}; NOT HANDLED {unhandled}")
        if action != "apply" or (not n_delete and not any(n_tomb.values())):
            continue
        for c, m in tomb.items():
            field = table.schema.field(c)
            stone = TOMBSTONE_TEXT if pa.types.is_string(field.type) or pa.types.is_large_string(field.type) else TOMBSTONE_INT
            fill = pa.array([stone] * table.num_rows, field.type)
            table = table.set_column(table.schema.get_field_index(c), field, pc.if_else(m, fill, table[c]))
        table = table.filter(pc.invert(delete))
        pq.write_table(table, p, filesystem=gcs)  # same path: a new object generation
        print("  rewritten")

    print(f"{touched} file(s) hold {person}; action={action}; {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
