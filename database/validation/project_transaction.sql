\set ON_ERROR_STOP on
\pset pager off
BEGIN;
SET LOCAL search_path TO public, pg_catalog, pg_temp;
\ir ../sql/medications/validate_and_insert_medication.sql
\ir transactions/participant_medication_seed.sql

SELECT insert_medication_safe('CARE_DEMO_TX', 1, (SELECT MIN(drug_code) FROM public.drug_reference), 30);
SAVEPOINT before_medication_change;
UPDATE public.physiological_profile SET body_mass_index = 42
WHERE participant_id = 'CARE_DEMO_TX';
\set ON_ERROR_STOP off
SELECT insert_medication_safe('CARE_DEMO_TX', 2, 'CARE_DEMO_MISSING_RX', 30);
\set trigger_state :SQLSTATE
SELECT body_mass_index FROM public.physiological_profile WHERE participant_id = 'CARE_DEMO_TX';
\set aborted_state :SQLSTATE
ROLLBACK TO SAVEPOINT before_medication_change;
\set ON_ERROR_STOP on

SELECT :'trigger_state' AS invalid_drug_sqlstate, :'aborted_state' AS blocked_query_sqlstate;
SELECT (:'trigger_state' = 'P0001' AND :'aborted_state' = '25P02') AS expected_states \gset
\if :expected_states
\else
DO $$ BEGIN RAISE EXCEPTION 'Unexpected transaction SQLSTATE'; END $$;
\endif

SELECT f.body_mass_index AS bmi_after_rollback,
       COUNT(*) FILTER (WHERE m.source_row_no = 1) AS valid_entries,
       COUNT(*) FILTER (WHERE m.source_row_no = 2) AS rejected_entries
FROM public.physiological_profile AS f
LEFT JOIN public.medication_entry AS m USING (participant_id)
WHERE f.participant_id = 'CARE_DEMO_TX'
GROUP BY f.body_mass_index;
ROLLBACK;
