\set ON_ERROR_STOP on
\pset pager off
\ir ../sql/medications/validate_and_insert_medication.sql

\echo 'Commit a valid medication entry on the project schema'
BEGIN;
INSERT INTO drug_reference (drug_code, drug_label, drug_class)
VALUES ('CARE_DEMO_VALID_RX', 'Validation fixture', 'Validation fixture');
INSERT INTO participant (participant_id, source_seqn, cycle_id)
VALUES (
    'CARE_DEMO_TX', 999997,
    (SELECT cycle_id FROM survey_cycle ORDER BY start_year, cycle_id LIMIT 1)
);
INSERT INTO physiological_profile (participant_id, body_mass_index, systolic_bp)
VALUES ('CARE_DEMO_TX', 25, 120);
SELECT insert_medication_safe('CARE_DEMO_TX', 1, 'CARE_DEMO_VALID_RX', 30);
COMMIT;

\echo 'Reject an invalid medication and roll back an earlier update'
BEGIN;
UPDATE physiological_profile SET body_mass_index = 42
WHERE participant_id = 'CARE_DEMO_TX';
\set ON_ERROR_STOP off
SELECT insert_medication_safe('CARE_DEMO_TX', 2, 'CARE_DEMO_MISSING_RX', 30);
\set trigger_state :SQLSTATE
SELECT body_mass_index FROM physiological_profile WHERE participant_id = 'CARE_DEMO_TX';
\set aborted_state :SQLSTATE
ROLLBACK;
\set ON_ERROR_STOP on

SELECT :'trigger_state' AS invalid_drug_sqlstate, :'aborted_state' AS blocked_query_sqlstate;
SELECT (:'trigger_state' = 'P0001' AND :'aborted_state' = '25P02') AS expected_states \gset
\if :expected_states
\else
DO $$ BEGIN RAISE EXCEPTION 'Unexpected transaction SQLSTATE'; END $$;
\endif

\echo 'Record the failure in a new transaction after rollback'
BEGIN;
INSERT INTO transaction_log (operation, error_message)
VALUES ('CARE_DEMO_TX', 'Invalid drug code rejected and the transaction rolled back')
RETURNING log_id \gset
COMMIT;

SELECT f.body_mass_index AS bmi_after_rollback,
       COUNT(*) FILTER (WHERE m.source_row_no = 1) AS valid_entries,
       COUNT(*) FILTER (WHERE m.source_row_no = 2) AS rejected_entries,
       EXISTS (SELECT 1 FROM transaction_log WHERE log_id = :log_id) AS failure_audit_persisted
FROM physiological_profile AS f
JOIN medication_entry AS m USING (participant_id)
WHERE f.participant_id = 'CARE_DEMO_TX'
GROUP BY f.body_mass_index;

BEGIN;
DELETE FROM participant WHERE participant_id = 'CARE_DEMO_TX';
DELETE FROM drug_reference WHERE drug_code = 'CARE_DEMO_VALID_RX';
DELETE FROM transaction_log WHERE log_id = :log_id;
COMMIT;
