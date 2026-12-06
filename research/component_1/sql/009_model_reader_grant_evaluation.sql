-- REVIEW ONLY. Never run automatically. Run only at evaluation time, after the
-- final model, the freeze manifest it was trained on and its hashes are
-- recorded. Run in the Supabase SQL Editor as postgres with c1_owner membership
-- (002a1; re-grant it first if 005 was run). Restores the model reader's SELECT
-- on the holdout view as granted in 002b. Training access is unchanged. The DO
-- block rolls the whole transaction back if either view is not readable.
BEGIN;
SET LOCAL ROLE c1_owner;
GRANT SELECT ON c1.evaluation_observations TO c1_model_reader;

DO $verify$
BEGIN
  IF NOT has_table_privilege('c1_model_reader', 'c1.evaluation_observations', 'SELECT')
    OR NOT has_table_privilege('c1_model_reader', 'c1.training_observations', 'SELECT')
    OR NOT has_schema_privilege('c1_model_reader', 'c1', 'USAGE')
  THEN
    RAISE EXCEPTION 'C1 model reader evaluation grant verification failed';
  END IF;
  RAISE NOTICE 'C1 model reader: training_observations and evaluation_observations';
END; $verify$;
COMMIT;
