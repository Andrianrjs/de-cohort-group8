"""Convertit l'export legacy_csv en Parquet pour la couche bronze.

Bronze garde les valeurs telles quelles : toutes les colonnes sont lues en texte,
car p_id, téléphones et codes postaux ont des zéros en tête. Deux écarts assumés :
la colonne d'index pandas sans nom est supprimée, et pwd, card_no, cvv ne sont
jamais écrits.

Usage : python scripts/csv_to_parquet.py legacy_csv bronze_out
"""
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SECRET_COLUMNS = {
    "customer": ["pwd"],
    "payment_details": ["card_no", "cvv"],
}

# table -> colonne de date qui décide de la partition year=/month=
PARTITION_BY = {
    "orders": "order_date",
    "payment": "created_at",
    "subscription": "start_date",
}


def convert(csv_path: Path, out_root: Path) -> None:
    table = csv_path.stem
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, na_values=[""])
    df = df.drop(columns=[c for c in df.columns if c.startswith("Unnamed:")])
    df = df.drop(columns=SECRET_COLUMNS.get(table, []))
    target = out_root / table

    if table in PARTITION_BY:
        date = df[PARTITION_BY[table]]
        bad = ~date.str.match(r"^\d{4}-\d{2}", na=False)
        if bad.any():
            sys.exit(f"{table}: {bad.sum()} rows with a missing or malformed date, e.g. {date[bad].iloc[0]!r}; nothing written for this table")
        df = df.assign(year=date.str[:4], month=date.str[5:7])
        pq.write_to_dataset(
            pa.Table.from_pandas(df, preserve_index=False),
            target,
            partition_cols=["year", "month"],
        )
    else:
        target.mkdir(parents=True)
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), target / "part-0.parquet")

    print(f"{table:20} {len(df):>8} lignes  {list(df.columns)}")


def main() -> None:
    src, out_root = Path(sys.argv[1]), Path(sys.argv[2])
    if out_root.exists():
        sys.exit(f"{out_root} existe déjà : supprime-le pour repartir d'un état propre.")
    for csv_path in sorted(src.glob("*.csv")):
        convert(csv_path, out_root)


if __name__ == "__main__":
    main()
