-- TEST CONTAINER ONLY. Synthetic history for the 006 dashboard check, run as
-- postgres (Supabase-like) after approve_enable.sql and 006_dashboard_reader.sql.
-- Two complete runs (yesterday and today) observe one owned channel and one
-- non-owned channel, each with one video. All values are invented.
BEGIN;
SET LOCAL ROLE c1_owner;

INSERT INTO c1.collection_runs (run_id, cohort_id, version, manifest_hash, scheduled_for, collection_date,
  inventory_revision, inventory_cutoff, started_at, deadline_at, phase, status, ended_at)
SELECT r.run_id::uuid, 'component_1_derana_vs_cm', '0.3.0',
  '945cecc929247adfeda0d8c9bd4d512f0cc471990d492ee7a81a73efd0b0a1bb',
  now() - r.age, ((now() - r.age) AT TIME ZONE 'Asia/Colombo')::date, 0, now() - r.age,
  now() - r.age, now() - r.age + interval '1 hour', 'finished', 'complete', now() - r.age + interval '5 minutes'
FROM (VALUES ('00000000-0000-4000-8000-000000000001', interval '1 day 1 hour'),
             ('00000000-0000-4000-8000-000000000002', interval '1 hour')) AS r (run_id, age);

INSERT INTO c1.collection_work (work_id, run_id, cohort_id, version, work_key, phase, dispatch_order, status)
VALUES ('00000000-0000-4000-9000-000000000001', '00000000-0000-4000-8000-000000000001',
        'component_1_derana_vs_cm', '0.3.0', 'channels:synthetic', 'channels', 0, 'committed'),
       ('00000000-0000-4000-9000-000000000002', '00000000-0000-4000-8000-000000000002',
        'component_1_derana_vs_cm', '0.3.0', 'channels:synthetic', 'channels', 0, 'committed');

-- UCRDDfbYPHX_GUJ4lcQYTc8A is owned (derana); UCn0XmAUFv6d2tofMFEesSNw is not (holdout organization).
INSERT INTO c1.videos (video_id, channel_id, admitted_at, admission_source, inventory_revision, title, published_at)
VALUES ('synthOwnedVid1', 'UCRDDfbYPHX_GUJ4lcQYTc8A', now() - interval '2 days', 'synthetic', 0, 'synthetic owned', now() - interval '3 days'),
       ('synthOtherVid1', 'UCn0XmAUFv6d2tofMFEesSNw', now() - interval '2 days', 'synthetic', 0, 'synthetic other', now() - interval '3 days');

INSERT INTO c1.channel_stats_history (channel_id, observed_at, cohort_id, version, run_id, work_id,
  subscriber_count, view_count, video_count, payload_hash)
SELECT s.channel_id, now() - s.age, 'component_1_derana_vs_cm', '0.3.0', s.run_id::uuid, s.work_id::uuid,
  s.subs, s.views, s.videos, repeat(s.h, 64)
FROM (VALUES
  ('UCRDDfbYPHX_GUJ4lcQYTc8A', interval '1 day 1 hour', '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-9000-000000000001', 1000, 50000, 100, 'a'),
  ('UCRDDfbYPHX_GUJ4lcQYTc8A', interval '1 hour', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-9000-000000000002', 1010, 50500, 101, 'b'),
  ('UCn0XmAUFv6d2tofMFEesSNw', interval '1 day 1 hour', '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-9000-000000000001', 9000, 900000, 900, 'c'),
  ('UCn0XmAUFv6d2tofMFEesSNw', interval '1 hour', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-9000-000000000002', 9100, 910000, 901, 'd')
) AS s (channel_id, age, run_id, work_id, subs, views, videos, h);

INSERT INTO c1.video_stats_history (video_id, channel_id, observed_at, cohort_id, version, run_id, work_id,
  view_count, like_count, comment_count, payload_hash)
SELECT s.video_id, s.channel_id, now() - s.age, 'component_1_derana_vs_cm', '0.3.0', s.run_id::uuid, s.work_id::uuid,
  s.views, 1, 1, repeat(s.h, 64)
FROM (VALUES
  ('synthOwnedVid1', 'UCRDDfbYPHX_GUJ4lcQYTc8A', interval '1 day 1 hour', '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-9000-000000000001', 10, 'e'),
  ('synthOwnedVid1', 'UCRDDfbYPHX_GUJ4lcQYTc8A', interval '1 hour', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-9000-000000000002', 20, 'f'),
  ('synthOtherVid1', 'UCn0XmAUFv6d2tofMFEesSNw', interval '1 day 1 hour', '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-9000-000000000001', 30, '1'),
  ('synthOtherVid1', 'UCn0XmAUFv6d2tofMFEesSNw', interval '1 hour', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-9000-000000000002', 40, '2')
) AS s (video_id, channel_id, age, run_id, work_id, views, h);
COMMIT;
