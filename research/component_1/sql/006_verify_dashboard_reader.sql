-- REVIEW ONLY. Read-only check after 006_dashboard_reader.sql. Run with psql from
-- a session logged in as c1_dashboard_reader (the SQL Editor runs as postgres,
-- so its results would be meaningless). Catalog privilege functions only; no
-- base table is read, and the transaction is always rolled back.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';

SELECT current_user AS login_role,
  has_schema_privilege('c1', 'USAGE') AS c1_usage_expected_true,
  has_schema_privilege('c1', 'CREATE') AS c1_create_expected_false,
  has_database_privilege(current_database(), 'CREATE') AS db_create_expected_false,
  has_database_privilege(current_database(), 'TEMP') AS db_temp_review,
  (SELECT string_agg(c.relname, ', ' ORDER BY c.relname)
     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'c1' AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
       AND has_table_privilege(c.oid, 'SELECT')) AS c1_selectable_expected_dashboard_views_only,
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

SELECT (SELECT count(*) FROM c1.dashboard_channel_latest) AS owned_channels,
  (SELECT count(*) FROM c1.dashboard_channel_latest WHERE observed_at IS NOT NULL) AS owned_channels_with_snapshot,
  (SELECT count(*) FROM c1.dashboard_channel_daily) AS daily_rows_last_60_days,
  (SELECT count(*) FROM c1.dashboard_collection_runs) AS runs_last_60_days,
  (SELECT max(started_at) FROM c1.dashboard_collection_runs) AS last_run_started;

ROLLBACK;
