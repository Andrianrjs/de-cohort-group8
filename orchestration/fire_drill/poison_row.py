"""L07 fire drill: put one bad order into bronze, or take it out again.

The bad row is designed against one of our own tests: an order whose buyer_id is
NULL. stg_orders deduplicates on order_id (so a duplicate key would be silently
absorbed, which is why we do not use one), but its buyer_id carries a not_null
test with severity error (transform/models/staging/_staging.yml).

The row is written in its own folder, ingested_date=2099-12-31, so that removing
it is deleting one folder and touches nothing the connector wrote.

Run it with the ingestion image, which already has pyarrow and GCS access
(PowerShell, from the repository root):

  $REPO = "europe-west1-docker.pkg.dev/data-engineering-i1/dataeng"
  docker run --rm `
    -v "${PWD}/orchestration/fire_drill:/drill:ro" `
    -v "$env:APPDATA/gcloud/application_default_credentials.json:/secrets/adc.json:ro" `
    -e GOOGLE_APPLICATION_CREDENTIALS=/secrets/adc.json `
    -e BRONZE_BUCKET=data-engineering-i1-g08 `
    "$REPO/group8-ingestion:2026-11-18-a6db6ab" python /drill/poison_row.py insert

and the same with `remove` at the end. `show` prints what is there.
"""

import os
import sys
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq
from pyarrow import fs

POISON_ORDER_ID = 999999999
FOLDER = "bronze/connector/orders/ingested_date=2099-12-31"


def template_file(gcs: fs.GcsFileSystem, bucket: str) -> str:
    """Any parquet file the connector wrote for orders: we copy its schema."""
    selector = fs.FileSelector(f"{bucket}/bronze/connector/orders", recursive=True)
    for info in gcs.get_file_info(selector):
        if info.type == fs.FileType.File and info.path.endswith(".parquet") and "2099-12-31" not in info.path:
            return info.path
    sys.exit("no connector file found for orders: has the connector ever run?")


def value_for(field: pa.Field, value):
    """The poison id, in whatever type the column has."""
    if pa.types.is_string(field.type) or pa.types.is_large_string(field.type):
        return str(value)
    return value


def insert(gcs: fs.GcsFileSystem, bucket: str) -> None:
    source = template_file(gcs, bucket)
    # ParquetFile, not read_table: read_table would add the hive partition
    # (ingested_date) from the path, which the files themselves do not hold.
    with gcs.open_input_file(source) as f:
        parquet = pq.ParquetFile(f)
        schema = parquet.schema_arrow
        row = parquet.read_row_group(0).slice(0, 1).to_pylist()[0]
    row["order_id"] = value_for(schema.field("order_id"), POISON_ORDER_ID)
    row["buyer_id"] = None  # the defect: stg_orders.buyer_id is not_null (error)
    if "_connector_raw_id" in schema.names:
        row["_connector_raw_id"] = "l07-fire-drill-poison-row"
    if "_connector_extracted_at" in schema.names:
        row["_connector_extracted_at"] = datetime.now(timezone.utc)
    table = pa.Table.from_pylist([row], schema=schema)
    path = f"{bucket}/{FOLDER}/poison.parquet"
    gcs.create_dir(f"{bucket}/{FOLDER}", recursive=True)
    pq.write_table(table, path, filesystem=gcs)
    print(f"template: gs://{source}")
    print(f"wrote 1 row to gs://{path}: order_id={row['order_id']}, buyer_id=NULL")


def remove(gcs: fs.GcsFileSystem, bucket: str) -> None:
    path = f"{bucket}/{FOLDER}"
    if gcs.get_file_info(path).type == fs.FileType.NotFound:
        print(f"nothing at gs://{path}")
        return
    gcs.delete_dir(path)
    print(f"deleted gs://{path}")


def show(gcs: fs.GcsFileSystem, bucket: str) -> None:
    selector = fs.FileSelector(f"{bucket}/{FOLDER}", allow_not_found=True, recursive=True)
    files = [i.path for i in gcs.get_file_info(selector) if i.type == fs.FileType.File]
    print(f"{len(files)} file(s) in gs://{bucket}/{FOLDER}: {files}")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "show"
    bucket_name = os.environ["BRONZE_BUCKET"]
    filesystem = fs.GcsFileSystem()
    {"insert": insert, "remove": remove, "show": show}[action](filesystem, bucket_name)
