#!/usr/bin/env bash
# L04 · Deliverable 3 · Collapse ratio, size and bytes per read of the demand views.
# Cache OFF, bytes processed from the job statistics. The "base" queries compute
# the same answer from order_items_month_baseline, a clone of order_items_month
# with no view on it; the script also prints whether BigQuery
# silently rewrote a base query to read a view instead (smart tuning), which would
# make the "before" figure meaningless.
#
# Usage: bash warehouse/measure_views.sh
set -euo pipefail
W='`data-engineering-i1.g08_warehouse'

stats() {  # run without cache; print bytes processed and any view BigQuery chose
  local id="views_$(date +%s)_$RANDOM$RANDOM"
  bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --nouse_cache \
    --job_id="$id" --max_rows=0 "$1" > /dev/null
  bq --location=europe-west1 show --format=json -j "$id" | python3 -c "
import sys, json
q = json.load(sys.stdin)['statistics']['query']
mv = [m['tableReference']['tableId'] for m in q.get('materializedViewStatistics', {}).get('materializedView', []) if m.get('chosen')]
print(q['totalBytesProcessed'], ','.join(mv) or '-')"
}

row() {  # label | base query | view query
  read -r b bmv <<< "$(stats "$2")"; read -r a amv <<< "$(stats "$3")"
  python3 -c "b,a=$b,$a; print(f'| $1 | {b:,} (rewritten to: $bmv) | {a:,} | {b/a:.2f}x |')"
}

echo '## Rows and collapse ratio'
bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --nouse_cache --format=pretty "
SELECT 'order_items (order lines)' AS source, COUNT(*) AS rows_, 1.0 AS lines_per_row FROM $W.order_items_month\`
UNION ALL SELECT 'daily_demand (product x day)', COUNT(*), ROUND((SELECT COUNT(*) FROM $W.order_items_month\`) / COUNT(*), 2) FROM $W.daily_demand\`
UNION ALL SELECT 'monthly_demand (product x month)', COUNT(*), ROUND((SELECT COUNT(*) FROM $W.order_items_month\`) / COUNT(*), 2) FROM $W.monthly_demand\`
ORDER BY rows_ DESC"

echo '## Bytes per read'
echo '| Question | From order_items_month (clone) | From the view | Ratio |'
echo '|---|---|---|---|'
row "daily demand, all history (the ML feed)" \
  "SELECT order_date, p_id, SUM(qty) FROM $W.order_items_month_baseline\` GROUP BY order_date, p_id" \
  "SELECT order_date, p_id, units_sold FROM $W.daily_demand\`"
row "daily demand, August 2026" \
  "SELECT order_date, p_id, SUM(qty) FROM $W.order_items_month_baseline\` WHERE order_date >= '2026-08-01' AND order_date < '2026-09-01' GROUP BY order_date, p_id" \
  "SELECT order_date, p_id, units_sold FROM $W.daily_demand\` WHERE order_date >= '2026-08-01' AND order_date < '2026-09-01'"
row "revenue per month, Jul-Sep 2026" \
  "SELECT DATE_TRUNC(order_date, MONTH) m, SUM(qty * price_at_purchase) FROM $W.order_items_month_baseline\` WHERE order_date >= '2026-07-01' AND order_date < '2026-10-01' GROUP BY m" \
  "SELECT month, SUM(revenue) FROM $W.monthly_demand\` WHERE month >= '2026-07-01' AND month < '2026-10-01' GROUP BY month"
