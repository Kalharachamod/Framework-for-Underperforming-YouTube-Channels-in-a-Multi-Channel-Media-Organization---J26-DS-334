BEGIN READ ONLY;
-- Nightly run health: status, attempts used and work items by status and failure
-- code. Run with psql as c1_collector (see docs/component_1_model_data.md).
-- SELECT only on c1.cohorts, c1.collection_runs and c1.collection_work, which
-- 002b_access.sql grants to c1_collector with USING (true) read policies. Staged
-- API responses, outcomes and run summaries are not selected. The transaction is
-- always rolled back. Dates are collection nights in Asia/Colombo.
SET LOCAL statement_timeout = '30s';
\pset pager off
\pset border 2
\pset null '-'

\echo
\echo '=== 1. Runs per night ==='
-- Max refresh batches: the INITIAL_BUDGET limit in store.mjs (budget minus channel
-- batches of 50 minus the candidate reserve). Refresh batches hold 50 videos each.
SELECT r.collection_date AS "Night",
  r.status AS "Status",
  r.phase AS "Phase",
  r.failure_code AS "Run failure",
  to_char(r.started_at AT TIME ZONE 'Asia/Colombo', 'HH24:MI') AS "Started",
  to_char(r.ended_at AT TIME ZONE 'Asia/Colombo', 'HH24:MI') AS "Ended",
  r.attempts_reserved AS "Attempts used",
  c.total_attempt_budget AS "Budget",
  r.discovery_attempts AS "Discovery pages",
  r.inventory_complete AS "Refresh complete",
  r.discovery_complete AS "Discovery complete",
  (SELECT count(*) FROM c1.collection_work w
     WHERE w.run_id = r.run_id AND w.phase = 'refresh') AS "Refresh batches",
  c.total_attempt_budget - ceil(cardinality(c.channel_ids) / 50.0)::integer
    - c.candidate_attempt_reserve AS "Max refresh batches",
  (SELECT coalesce(sum(cardinality(w.selected_ids)), 0) FROM c1.collection_work w
     WHERE w.run_id = r.run_id AND w.phase = 'refresh') AS "Refresh videos due"
FROM c1.collection_runs r
JOIN c1.cohorts c ON c.cohort_id = r.cohort_id AND c.version = r.version
ORDER BY r.scheduled_for;

\echo
\echo '=== 2. Work items per night by phase, status and failure code ==='
SELECT r.collection_date AS "Night",
  w.phase AS "Phase",
  w.status AS "Work status",
  w.failure_code AS "Failure code",
  count(*) AS "Work items",
  sum(cardinality(w.selected_ids)) AS "Video IDs",
  sum(w.attempts) AS "Attempts"
FROM c1.collection_work w
JOIN c1.collection_runs r ON r.run_id = w.run_id
GROUP BY r.collection_date, w.phase, w.status, w.failure_code
ORDER BY r.collection_date,
  array_position(ARRAY['refresh', 'channels', 'discovery', 'candidates'], w.phase),
  w.status, w.failure_code NULLS FIRST;

\echo
\echo '=== 3. Budget deferrals per night (nights with any deferred or failed work) ==='
SELECT r.collection_date AS "Night",
  count(*) FILTER (WHERE w.failure_code = 'TOTAL_BUDGET') AS "TOTAL_BUDGET",
  count(*) FILTER (WHERE w.failure_code = 'DISCOVERY_BUDGET') AS "DISCOVERY_BUDGET",
  count(*) FILTER (WHERE w.failure_code = 'RETRY_LIMIT') AS "RETRY_LIMIT",
  count(*) FILTER (WHERE w.status = 'deferred') AS "Deferred",
  count(*) FILTER (WHERE w.status = 'failed') AS "Failed",
  coalesce(sum(cardinality(w.selected_ids)) FILTER (WHERE w.status IN ('deferred', 'failed')), 0)
    AS "Video IDs not confirmed"
FROM c1.collection_work w
JOIN c1.collection_runs r ON r.run_id = w.run_id
GROUP BY r.collection_date
HAVING count(*) FILTER (WHERE w.status IN ('deferred', 'failed')) > 0
ORDER BY r.collection_date;

\echo
\echo '=== 4. Nights with no run row (INITIAL_BUDGET and other pre-run refusals leave none) ==='
SELECT d::date AS "Night without a run"
FROM generate_series(
  (SELECT min(collection_date) FROM c1.collection_runs),
  (now() AT TIME ZONE 'Asia/Colombo')::date,
  interval '1 day') AS d
WHERE NOT EXISTS (SELECT 1 FROM c1.collection_runs r WHERE r.collection_date = d::date)
ORDER BY 1;

ROLLBACK;
