-- REVIEW ONLY. Never run automatically. Run once, before the c1_model_reader
-- password is set, in the Supabase SQL Editor as postgres with c1_owner
-- membership (002a1; re-grant it first if 005 was run). Removes the model
-- reader's SELECT on the holdout view, so model code cannot read holdout data
-- while models are developed. Training access is unchanged. The DO block rolls
-- the whole transaction back if the result is not training-only.
-- 009_model_reader_grant_evaluation.sql grants it back at evaluation time.
BEGIN;
SET LOCAL ROLE c1_owner;
REVOKE SELECT ON c1.evaluation_observations FROM c1_model_reader;

DO $verify$
BEGIN
  IF has_table_privilege('c1_model_reader', 'c1.evaluation_observations', 'SELECT')
    OR NOT has_table_privilege('c1_model_reader', 'c1.training_observations', 'SELECT')
    OR NOT has_schema_privilege('c1_model_reader', 'c1', 'USAGE')
  THEN
    RAISE EXCEPTION 'C1 model reader training-only verification failed';
  END IF;
  RAISE NOTICE 'C1 model reader: training_observations only';
END; $verify$;
COMMIT;
