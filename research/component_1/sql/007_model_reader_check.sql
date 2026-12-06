-- REVIEW ONLY. Read-only check for c1_model_reader, run after 008 and after the
-- password is set. Run with psql from a session logged in as c1_model_reader (the
-- SQL Editor runs as postgres, so its results would be meaningless). Reads
-- c1.training_observations and the catalog only; evaluation_observations appears
-- in a privilege check only. The transaction is always rolled back.
-- Freeze cutoff: observed_at < 2026-12-14 00:00 Asia/Colombo (exclusive).
BEGIN READ ONLY;
SET LOCAL statement_timeout = '60s';

-- 1. Privileges.
SELECT current_user AS login_role,
  has_schema_privilege('c1', 'USAGE') AS c1_usage_expected_true,
  has_schema_privilege('c1', 'CREATE') AS c1_create_expected_false,
  has_database_privilege(current_database(), 'CREATE') AS db_create_expected_false,
  has_database_privilege(current_database(), 'TEMP') AS db_temp_review,
  has_table_privilege('c1.training_observations', 'SELECT') AS training_select_expected_true,
  has_table_privilege('c1.evaluation_observations', 'SELECT') AS evaluation_select_expected_false,
  (SELECT string_agg(c.relname, ', ' ORDER BY c.relname)
     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'c1' AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
       AND has_table_privilege(c.oid, 'SELECT')) AS c1_selectable_expected_training_only,
  (SELECT count(*)
     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'c1' AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
       AND (has_table_privilege(c.oid, 'INSERT') OR has_table_privilege(c.oid, 'UPDATE')
         OR has_table_privilege(c.oid, 'DELETE') OR has_table_privilege(c.oid, 'TRUNCATE')))
    AS c1_writable_expected_0,
  (SELECT string_agg(DISTINCT n.nspname, ', ')
     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname NOT IN ('c1', 'pg_catalog', 'information_schema')
       AND n.nspname NOT LIKE 'pg\_%'
       AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
       AND has_schema_privilege(n.oid, 'USAGE') AND has_table_privilege(c.oid, 'SELECT'))
    AS other_schemas_readable_review;

-- 2. Columns of the training view (15 expected, as in 001_schema.sql).
SELECT ordinal_position, column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'c1' AND table_name = 'training_observations'
ORDER BY ordinal_position;

-- 3. Per channel (18 Derana channels expected).
SELECT channel_id, organization_id,
  count(*) AS observations,
  count(*) FILTER (WHERE observed_at < '2026-12-14 00:00:00+05:30') AS observations_before_cutoff,
  count(DISTINCT video_id) AS videos,
  count(DISTINCT run_id) AS runs,
  count(*) FILTER (WHERE subscriber_count IS NULL) AS without_channel_snapshot,
  to_char(min(observed_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS first_observed_utc,
  to_char(max(observed_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS last_observed_utc,
  to_char(min(observed_at) AT TIME ZONE 'Asia/Colombo', 'YYYY-MM-DD HH24:MI') AS first_observed_colombo,
  to_char(max(observed_at) AT TIME ZONE 'Asia/Colombo', 'YYYY-MM-DD HH24:MI') AS last_observed_colombo
FROM c1.training_observations
GROUP BY channel_id, organization_id
ORDER BY channel_id;

-- 4. Totals.
SELECT count(*) AS observations,
  count(*) FILTER (WHERE observed_at < '2026-12-14 00:00:00+05:30') AS observations_before_cutoff,
  count(DISTINCT channel_id) AS channels_expected_18,
  string_agg(DISTINCT organization_id, ', ') AS organizations_expected_derana,
  count(DISTINCT video_id) AS videos,
  count(DISTINCT run_id) AS runs,
  count(*) - count(DISTINCT (video_id, observed_at)) AS duplicate_observations_expected_0,
  count(*) FILTER (WHERE published_at IS NULL) AS without_published_at,
  count(*) FILTER (WHERE view_count IS NULL) AS without_view_count,
  to_char(min(observed_at) AT TIME ZONE 'Asia/Colombo', 'YYYY-MM-DD HH24:MI') AS first_observed_colombo,
  to_char(max(observed_at) AT TIME ZONE 'Asia/Colombo', 'YYYY-MM-DD HH24:MI') AS last_observed_colombo
FROM c1.training_observations;

ROLLBACK;
