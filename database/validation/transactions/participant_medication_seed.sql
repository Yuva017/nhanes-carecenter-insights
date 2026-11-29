INSERT INTO public.participant (participant_id, source_seqn, cycle_id)
VALUES (
    'CARE_DEMO_TX', 999997,
    (SELECT cycle_id FROM public.survey_cycle ORDER BY start_year, cycle_id LIMIT 1)
);

INSERT INTO public.physiological_profile (participant_id, body_mass_index, systolic_bp)
VALUES ('CARE_DEMO_TX', 25, 120);
