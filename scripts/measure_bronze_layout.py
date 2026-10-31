"""Measures what the bronze layout buys: CSV vs Parquet size, and on orders
the files opened and the time to read one month, with and without the
year=/month= partition filter.

Usage: python scripts/measure_bronze_layout.py legacy_csv bronze_out
"""
import sys
import time
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.dataset as ds


def best_of(n, read):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        result = read()
        times.append(time.perf_counter() - start)
    return min(times), result


def main() -> None:
    csv_dir, bronze = Path(sys.argv[1]), Path(sys.argv[2])

    for table in ["orders", "order_items", "review"]:
        csv = (csv_dir / f"{table}.csv").stat().st_size
        parquet = sum(p.stat().st_size for p in (bronze / table).rglob("*.parquet"))
        print(f"{table:12} csv {csv:>12,} B  parquet {parquet:>12,} B  {csv / parquet:.1f}x smaller")

    orders = ds.dataset(bronze / "orders", format="parquet", partitioning="hive")
    month = next(orders.get_fragments()).partition_expression
    keys = ds.get_partition_keys(month)
    prefix = f"{keys['year']}-{int(keys['month']):02d}"

    opened = len(list(orders.get_fragments(filter=month)))
    t_part, rows_part = best_of(5, lambda: orders.to_table(filter=month).num_rows)
    t_date, rows_date = best_of(
        5, lambda: orders.to_table(filter=pc.starts_with(pc.field("order_date"), prefix)).num_rows
    )

    print(f"orders: {len(orders.files)} files, month {prefix}")
    print(f"  filter on partition : {opened} file(s) opened, {rows_part} rows, {t_part * 1000:.1f} ms")
    print(f"  filter on order_date: {len(orders.files)} files opened, {rows_date} rows, {t_date * 1000:.1f} ms")


if __name__ == "__main__":
    main()
