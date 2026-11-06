#!/usr/bin/env bash
# L04 · Deliverable 4 · Three analytical queries: dry-run estimate, bytes processed
# (cache OFF) and cost at $7.50 per TiB (europe-west1, on demand), untuned vs tuned.
# Also prints whether BigQuery rewrote a query to read a materialised view.
#
# Usage: bash warehouse/measure_queries.sh
set -eo pipefail
cd "$(dirname "$0")/queries"

measure() {  # file -> "dry_run_bytes processed_bytes chosen_view"
  local dry id
  # SQL is passed on stdin: the files start with "--" comments, which bq would read as flags.
  dry=$(bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --dry_run --format=json < "$1" \
        | python3 -c "import sys,json; print(json.load(sys.stdin)['statistics']['query']['totalBytesProcessed'])")
  id="q_$(date +%s)_$RANDOM$RANDOM"
  bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --nouse_cache --job_id="$id" --max_rows=0 < "$1" > /dev/null
  bq --location=europe-west1 show --format=json -j "$id" | python3 -c "
import sys, json
q = json.load(sys.stdin)['statistics']['query']
mv = [m['tableReference']['tableId'] for m in q.get('materializedViewStatistics', {}).get('materializedView', []) if m.get('chosen')]
print($dry, q['totalBytesProcessed'], ','.join(mv) or '-')"
}

echo '| Query | Version | Dry run (bytes) | Bytes processed | Cost at $7.50/TiB | View chosen by BigQuery |'
echo '|---|---|---|---|---|---|'
for q in q1_daily_demand q2_monthly_revenue q3_units_well_rated; do
  read -r ud ub umv <<< "$(measure "${q}_untuned.sql")"
  read -r td tb tmv <<< "$(measure "${q}.sql")"
  python3 -c "
c = lambda b: b / 2**40 * 7.50
print(f'| $q | untuned | {$ud:,} | {$ub:,} | \${c($ub):.8f} | $umv |')
print(f'| $q | tuned | {$td:,} | {$tb:,} | \${c($tb):.8f} | $tmv |')
print(f'| $q | **ratio** | | **{$ub/$tb:.1f}x** | | |')"
done

echo
echo 'Q3 answers (units sold):'
for f in q3_units_well_rated_untuned q3_units_well_rated q3_naive_join; do
  echo "$f: $(bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --format=csv < "$f.sql" | tail -1)"
done
echo "all units ever sold: $(bq query --location=europe-west1 --use_legacy_sql=false --maximum_bytes_billed=104857600 --format=csv 'SELECT SUM(qty) FROM `data-engineering-i1.g08_warehouse.order_items`' | tail -1)"
