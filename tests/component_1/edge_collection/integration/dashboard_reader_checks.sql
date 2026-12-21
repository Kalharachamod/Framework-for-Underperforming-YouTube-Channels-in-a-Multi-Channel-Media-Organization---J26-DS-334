-- TEST CONTAINER ONLY. Run as c1_dashboard_reader over TLS after
-- dashboard_reader_seed.sql. Every check raises on failure (ON_ERROR_STOP=1)
-- and the transaction is rolled back.
BEGIN READ ONLY;

DO $denied$
DECLARE t text;
BEGIN
  IF current_user <> 'c1_dashboard_reader' THEN
    RAISE EXCEPTION 'FAIL: running as %', current_user;
  END IF;
  FOREACH t IN ARRAY ARRAY['c1.channels', 'c1.organizations', 'c1.cohort_channels', 'c1.videos',
    'c1.channel_stats_history', 'c1.video_stats_history', 'c1.collection_runs', 'c1.collection_work',
    'c1.training_observations', 'c1.evaluation_observations'] LOOP
    BEGIN
      EXECUTE format('SELECT 1 FROM %s LIMIT 1', t);
      RAISE EXCEPTION 'FAIL: % is readable', t;
    EXCEPTION WHEN insufficient_privilege THEN
      RAISE NOTICE 'OK: SELECT on % denied', t;
    END;
  END LOOP;
END $denied$;

DO $rows$
DECLARE n int; observed text[]; daily text[]; runs int; owned_ch int; owned_vid int;
BEGIN
  SELECT count(*), array_agg(channel_id) FILTER (WHERE observed_at IS NOT NULL)
    INTO n, observed FROM c1.dashboard_channel_latest;
  IF n <> 18 OR observed IS DISTINCT FROM ARRAY['UCRDDfbYPHX_GUJ4lcQYTc8A'] THEN
    RAISE EXCEPTION 'FAIL latest: % rows, observed %', n, observed;
  END IF;
  IF EXISTS (SELECT 1 FROM c1.dashboard_channel_latest WHERE channel_id = 'UCn0XmAUFv6d2tofMFEesSNw') THEN
    RAISE EXCEPTION 'FAIL: non-owned channel visible in latest';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c1.dashboard_channel_latest WHERE channel_id = 'UCRDDfbYPHX_GUJ4lcQYTc8A'
      AND subscriber_count = 1010 AND view_count = 50500 AND subscribers_change = 10 AND views_change = 500
      AND views_per_subscriber = 50.00 AND videos_tracked = 1 AND previous_observed_at IS NOT NULL) THEN
    RAISE EXCEPTION 'FAIL: owned latest/previous values wrong';
  END IF;
  RAISE NOTICE 'OK: latest shows 18 owned channels, 1 observed, change since previous correct';

  SELECT array_agg(DISTINCT channel_id) INTO daily FROM c1.dashboard_channel_daily;
  IF daily IS DISTINCT FROM ARRAY['UCRDDfbYPHX_GUJ4lcQYTc8A'] OR (SELECT count(*) FROM c1.dashboard_channel_daily) <> 2 THEN
    RAISE EXCEPTION 'FAIL daily: %', daily;
  END IF;
  RAISE NOTICE 'OK: daily series has 2 owned points only';

  SELECT count(*), sum(owned_channel_snapshots), sum(owned_video_snapshots)
    INTO runs, owned_ch, owned_vid FROM c1.dashboard_collection_runs;
  IF runs <> 2 OR owned_ch <> 2 OR owned_vid <> 2
     OR EXISTS (SELECT 1 FROM c1.dashboard_collection_runs WHERE status <> 'complete') THEN
    RAISE EXCEPTION 'FAIL runs: % runs, % channel and % video snapshots', runs, owned_ch, owned_vid;
  END IF;
  RAISE NOTICE 'OK: runs view counts owned snapshots only (2 runs, 2 channel, 2 video)';
  RAISE NOTICE 'OK: all dashboard checks passed';
END $rows$;

ROLLBACK;
