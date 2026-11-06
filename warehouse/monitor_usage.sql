-- L04 · ADR-0004 · The two numbers to watch for the pricing decision.
-- Monthly bytes processed and average slots used during office hours.
-- Thresholds (ADR-0004): revisit on-demand above 100 TiB/month, or above an
-- average of 50 slots used continuously during office hours.
--
-- JOBS_BY_USER shows your own jobs; with bigquery.jobs.listAll on the project,
-- replace it with JOBS_BY_PROJECT to see the whole group's usage.
-- Run: bq query --use_legacy_sql=false --maximum_bytes_billed=104857600 < warehouse/monitor_usage.sql

SELECT
  DATE_TRUNC(DATE(creation_time), MONTH) AS month,
  COUNT(*) AS queries,
  ROUND(SUM(total_bytes_processed) / POW(2, 40), 6) AS tib_processed,
  ROUND(SUM(total_bytes_billed) / POW(2, 40), 6) AS tib_billed,
  ROUND(GREATEST(SUM(total_bytes_billed) / POW(2, 40) - 1, 0) * 7.50, 2) AS on_demand_usd_after_free_tib,
  ROUND(SUM(total_slot_ms) / 3.6e6, 3) AS slot_hours,
  -- average slots over office hours (Mon-Fri, 9:00-18:00, about 198 hours a month)
  ROUND(SUM(IF(EXTRACT(DAYOFWEEK FROM creation_time) BETWEEN 2 AND 6
               AND EXTRACT(HOUR FROM creation_time) BETWEEN 9 AND 17,
               total_slot_ms, 0)) / (198 * 3.6e6), 4) AS avg_slots_office_hours
FROM `data-engineering-i1.region-europe-west1.INFORMATION_SCHEMA.JOBS_BY_USER`
WHERE job_type = 'QUERY'
  AND state = 'DONE'
GROUP BY month
ORDER BY month;
