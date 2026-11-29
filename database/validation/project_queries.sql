\set ON_ERROR_STOP on
\pset pager off
BEGIN;
SET LOCAL search_path TO public, pg_catalog, pg_temp;
\ir ../sql/participants/participant_routines.sql

\echo '1–3. Participants by cycle, medication counts by class, and cycles without medication'
\ir queries/project_selects.sql

\echo '4. Participants with BMI above the loaded-record mean'
\ir ../sql/participants/bmi_above_overall_average.sql

\echo '5. Participants with medication entries and chemical comments'
\ir ../sql/participants/medications_with_chemical_comments.sql

\echo '6–10. Insert participant, insert profile, update, delete, check cascade'
\ir ../sql/participants/manage_participant.sql

\echo '11–14. Add, summarize, delete and check participant routines'
SELECT add_participant(
    'CARE_DEMO_ROUTINE', 999998,
    (SELECT cycle_id FROM survey_cycle ORDER BY start_year, cycle_id LIMIT 1),
    44::smallint, 'female'
) AS add_participant;
SELECT * FROM participant_summary('CARE_DEMO_ROUTINE');
SELECT delete_participant('CARE_DEMO_ROUTINE') AS delete_participant;
SELECT COUNT(*) AS participant_after_delete
FROM participant WHERE participant_id = 'CARE_DEMO_ROUTINE';
ROLLBACK;
