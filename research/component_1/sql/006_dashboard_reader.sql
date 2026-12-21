-- REVIEW ONLY. Never run automatically. Run after 001, 002b and 004, in the
-- Supabase SQL Editor as postgres with c1_owner membership (002a1; re-grant it
-- first if 005 was run). Three transactions: (A) login role, (B) views and
-- grants as c1_owner, (C) CONNECT. No passwords, channel names or channel ids.
-- c1_dashboard_reader reads three aggregate views only. Each returns only
-- channels that are 'owned' in an approved cohort, have no other role in any
-- cohort, and whose organization is not holdout. No base table, model view or
-- run summary is granted.

-- (A) Administrative provisioning. Plain CREATE fails if the role exists.
BEGIN;
CREATE ROLE c1_dashboard_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5;
COMMIT;

-- (B) Owner-rights views (security_invoker = false): the reader needs SELECT on
-- the view only. security_barrier stops reader predicates from running before
-- the owned/holdout filter. The owned CTE is identical in all three views.
BEGIN;
SET LOCAL ROLE c1_owner;

CREATE VIEW c1.dashboard_channel_latest WITH (security_barrier = true, security_invoker = false) AS
WITH owned AS (
  SELECT ch.channel_id, ch.channel_name
  FROM c1.channels ch
  JOIN c1.organizations o ON o.organization_id = ch.organization_id
  WHERE o.is_holdout = false
    AND EXISTS (SELECT 1 FROM c1.cohort_channels m
      JOIN c1.cohorts c ON c.cohort_id = m.cohort_id AND c.version = m.version
      WHERE m.channel_id = ch.channel_id AND m.role = 'owned' AND c.approval_status = 'approved')
    AND NOT EXISTS (SELECT 1 FROM c1.cohort_channels m
      WHERE m.channel_id = ch.channel_id AND m.role <> 'owned')
), ranked AS (
  SELECT h.channel_id, h.observed_at, h.subscriber_count, h.view_count, h.video_count,
    row_number() OVER (PARTITION BY h.channel_id ORDER BY h.observed_at DESC) AS rn
  FROM c1.channel_stats_history h
  JOIN owned w ON w.channel_id = h.channel_id
)
SELECT w.channel_id, w.channel_name,
  cur.observed_at, cur.subscriber_count, cur.view_count, cur.video_count,
  round(cur.view_count::numeric / NULLIF(cur.subscriber_count, 0), 2) AS views_per_subscriber,
  prev.observed_at AS previous_observed_at,
  cur.subscriber_count - prev.subscriber_count AS subscribers_change,
  cur.view_count - prev.view_count AS views_change,
  (SELECT count(*) FROM c1.videos v WHERE v.channel_id = w.channel_id) AS videos_tracked
FROM owned w
LEFT JOIN ranked cur ON cur.channel_id = w.channel_id AND cur.rn = 1
LEFT JOIN ranked prev ON prev.channel_id = w.channel_id AND prev.rn = 2;

-- One row per channel per Asia/Colombo day (the latest observation that day).
CREATE VIEW c1.dashboard_channel_daily WITH (security_barrier = true, security_invoker = false) AS
WITH owned AS (
  SELECT ch.channel_id, ch.channel_name
  FROM c1.channels ch
  JOIN c1.organizations o ON o.organization_id = ch.organization_id
  WHERE o.is_holdout = false
    AND EXISTS (SELECT 1 FROM c1.cohort_channels m
      JOIN c1.cohorts c ON c.cohort_id = m.cohort_id AND c.version = m.version
      WHERE m.channel_id = ch.channel_id AND m.role = 'owned' AND c.approval_status = 'approved')
    AND NOT EXISTS (SELECT 1 FROM c1.cohort_channels m
      WHERE m.channel_id = ch.channel_id AND m.role <> 'owned')
)
SELECT DISTINCT ON (h.channel_id, (h.observed_at AT TIME ZONE 'Asia/Colombo')::date)
  h.channel_id, (h.observed_at AT TIME ZONE 'Asia/Colombo')::date AS collection_day,
  h.observed_at, h.subscriber_count, h.view_count, h.video_count
FROM c1.channel_stats_history h
JOIN owned w ON w.channel_id = h.channel_id
WHERE h.observed_at >= now() - interval '60 days'
ORDER BY h.channel_id, (h.observed_at AT TIME ZONE 'Asia/Colombo')::date, h.observed_at DESC;

-- Run timing and status, with snapshot counts for owned channels only. Run
-- summaries, failure codes, attempts and cohort identifiers are not exposed.
CREATE VIEW c1.dashboard_collection_runs WITH (security_barrier = true, security_invoker = false) AS
WITH owned AS (
  SELECT ch.channel_id, ch.channel_name
  FROM c1.channels ch
  JOIN c1.organizations o ON o.organization_id = ch.organization_id
  WHERE o.is_holdout = false
    AND EXISTS (SELECT 1 FROM c1.cohort_channels m
      JOIN c1.cohorts c ON c.cohort_id = m.cohort_id AND c.version = m.version
      WHERE m.channel_id = ch.channel_id AND m.role = 'owned' AND c.approval_status = 'approved')
    AND NOT EXISTS (SELECT 1 FROM c1.cohort_channels m
      WHERE m.channel_id = ch.channel_id AND m.role <> 'owned')
), channel_counts AS (
  SELECT h.run_id, count(*) AS channel_snapshots
  FROM c1.channel_stats_history h
  JOIN owned w ON w.channel_id = h.channel_id
  WHERE h.observed_at >= now() - interval '61 days'
  GROUP BY h.run_id
), video_counts AS (
  SELECT h.run_id, count(*) AS video_snapshots
  FROM c1.video_stats_history h
  JOIN owned w ON w.channel_id = h.channel_id
  WHERE h.observed_at >= now() - interval '61 days'
  GROUP BY h.run_id
)
SELECT r.collection_date, r.scheduled_for, r.started_at, r.ended_at, r.status,
  coalesce(cc.channel_snapshots, 0) AS owned_channel_snapshots,
  coalesce(vc.video_snapshots, 0) AS owned_video_snapshots
FROM c1.collection_runs r
JOIN c1.cohorts c ON c.cohort_id = r.cohort_id AND c.version = r.version
LEFT JOIN channel_counts cc ON cc.run_id = r.run_id
LEFT JOIN video_counts vc ON vc.run_id = r.run_id
WHERE c.approval_status = 'approved'
  AND r.scheduled_for >= now() - interval '60 days'
  AND EXISTS (SELECT 1 FROM c1.cohort_channels m JOIN owned w ON w.channel_id = m.channel_id
    WHERE m.cohort_id = r.cohort_id AND m.version = r.version);

REVOKE ALL ON c1.dashboard_channel_latest, c1.dashboard_channel_daily, c1.dashboard_collection_runs FROM PUBLIC;
GRANT USAGE ON SCHEMA c1 TO c1_dashboard_reader;
GRANT SELECT ON c1.dashboard_channel_latest, c1.dashboard_channel_daily, c1.dashboard_collection_runs TO c1_dashboard_reader;
COMMIT;

-- (C) DATABASE CONNECT, as in 002b: additive, administrative actor, no CREATE/TEMP.
BEGIN;
DO $connect$
BEGIN
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO c1_dashboard_reader', current_database());
END; $connect$;
COMMIT;
