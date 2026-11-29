INSERT INTO public.participant (participant_id, source_seqn, cycle_id)
VALUES (
    'CARE_DEMO_CRUD', 999999,
    (SELECT cycle_id FROM public.survey_cycle ORDER BY start_year, cycle_id LIMIT 1)
)
RETURNING participant_id, cycle_id;

INSERT INTO public.demographic_profile (participant_id, age_years, sex_code, race_code, poverty_ratio)
VALUES ('CARE_DEMO_CRUD', 34, 'male', 'nh_white', 2.5)
RETURNING participant_id, age_years;

UPDATE public.demographic_profile AS d
SET age_years = 35
WHERE d.participant_id = 'CARE_DEMO_CRUD'
  AND EXISTS (
      SELECT 1 FROM public.participant AS p
      WHERE p.participant_id = d.participant_id AND p.source_seqn = 999999
  )
RETURNING participant_id, age_years;

DELETE FROM public.participant
WHERE participant_id = 'CARE_DEMO_CRUD' AND source_seqn = 999999
RETURNING participant_id;

SELECT
    (SELECT COUNT(*) FROM public.participant
     WHERE participant_id = 'CARE_DEMO_CRUD') AS participant_rows_after_delete,
    (SELECT COUNT(*) FROM public.demographic_profile
     WHERE participant_id = 'CARE_DEMO_CRUD') AS dependent_profiles_after_delete;
