#!/usr/bin/env bash
# L04 · Deliverable 2 · Before/after bytes processed for each tuning change.
# Every query runs for real with the cache OFF (--nouse_cache); the figure is the
# job's totalBytesProcessed (not bytes billed: everything here is under the
# 10 MiB billing floor). A dry run would not show clustering savings, because
# block pruning only happens while the query runs.
#
# order_items_month is queried through order_items_month_baseline, an identical
# clone: since the demand views exist (section 3), BigQuery would otherwise answer
# some queries on order_items_month from a view.
#
# Usage: bash warehouse/measure_tuning.sh   (needs bq, logged in)
set -euo pipefail
W='`data-engineering-i1.g08_warehouse'
RARE='B0CHXWTSM6'   # 4 order lines, in 2 of 38 months
BEST='B0BM4GX6TT'   # 1,406 order lines, in 37 of 38 months
MONTH="order_date >= '2026-08-01' AND order_date < '2026-09-01'"

bytes() {  # run a query without cache, print its bytes processed
  local id="tuning_$(date +%s)_$RANDOM$RANDOM"
  bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --nouse_cache \
    --job_id="$id" --max_rows=0 "$1" > /dev/null
  bq --location=europe-west1 show --format=json -j "$id" | python3 -c \
    "import sys,json; print(json.load(sys.stdin)['statistics']['query']['totalBytesProcessed'])"
}

row() {  # label | query on the "before" table | query on the "after" table
  local b a
  b=$(bytes "$2"); a=$(bytes "$3")
  python3 -c "b,a=$b,$a; print(f'| $1 | {b:,} | {a:,} | {b/a:.1f}x |')"
}

echo '| Row | Bytes before | Bytes after | Ratio |'
echo '|---|---|---|---|'
row "1 orders, one month" \
  "SELECT COUNT(DISTINCT buyer_id) FROM $W.orders\` WHERE $MONTH" \
  "SELECT COUNT(DISTINCT buyer_id) FROM $W.orders_month\` WHERE $MONTH"
row "3 order_items month+cluster, one month" \
  "SELECT p_id, SUM(qty) FROM $W.order_items_dated\` WHERE $MONTH GROUP BY p_id" \
  "SELECT p_id, SUM(qty) FROM $W.order_items_month_baseline\` WHERE $MONTH GROUP BY p_id"
row "4 order_items month+cluster, rare product" \
  "SELECT SUM(qty) FROM $W.order_items_dated\` WHERE p_id = '$RARE'" \
  "SELECT SUM(qty) FROM $W.order_items_month_baseline\` WHERE p_id = '$RARE'"
row "5 order_items month+cluster, best-seller" \
  "SELECT SUM(qty) FROM $W.order_items_dated\` WHERE p_id = '$BEST'" \
  "SELECT SUM(qty) FROM $W.order_items_month_baseline\` WHERE p_id = '$BEST'"
row "6 order_items day+cluster vs month+cluster, one month" \
  "SELECT p_id, SUM(qty) FROM $W.order_items_month_baseline\` WHERE $MONTH GROUP BY p_id" \
  "SELECT p_id, SUM(qty) FROM $W.order_items_day\` WHERE $MONTH GROUP BY p_id"
row "6b order_items day+cluster vs month+cluster, rare product" \
  "SELECT SUM(qty) FROM $W.order_items_month_baseline\` WHERE p_id = '$RARE'" \
  "SELECT SUM(qty) FROM $W.order_items_day\` WHERE p_id = '$RARE'"
row "7 review cluster rating, rating = 5" \
  "SELECT review_id, rating FROM $W.review\` WHERE rating = 5" \
  "SELECT review_id, rating FROM $W.review_by_rating\` WHERE rating = 5"
row "8 review, two columns instead of SELECT *" \
  "SELECT * FROM $W.review\` WHERE rating = 5" \
  "SELECT review_id, rating FROM $W.review\` WHERE rating = 5"
row "9 product_reviews cluster p_id, rare product" \
  "SELECT review_id FROM $W.product_reviews\` WHERE p_id = '$RARE'" \
  "SELECT review_id FROM $W.product_reviews_by_product\` WHERE p_id = '$RARE'"
