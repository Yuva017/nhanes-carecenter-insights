BEGIN;

INSERT INTO participant (participant_id, source_seqn, cycle_id)
VALUES (
    'CARE_DEMO_CRUD', 999999,
    (SELECT cycle_id FROM survey_cycle ORDER BY start_year, cycle_id LIMIT 1)
)
RETURNING participant_id, cycle_id;

INSERT INTO demographic_profile (participant_id, age_years, sex_code, race_code, poverty_ratio)
VALUES ('CARE_DEMO_CRUD', 34, 'male', 'nh_white', 2.5)
RETURNING participant_id, age_years;

UPDATE demographic_profile
SET age_years = 35
WHERE participant_id = 'CARE_DEMO_CRUD'
RETURNING participant_id, age_years;

DELETE FROM participant
WHERE participant_id = 'CARE_DEMO_CRUD'
RETURNING participant_id;

SELECT
    (SELECT COUNT(*) FROM participant
     WHERE participant_id = 'CARE_DEMO_CRUD') AS participant_rows_after_delete,
    (SELECT COUNT(*) FROM demographic_profile
     WHERE participant_id = 'CARE_DEMO_CRUD') AS dependent_profiles_after_delete;

COMMIT;
