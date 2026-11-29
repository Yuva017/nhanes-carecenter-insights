SELECT p.participant_id, s.period_label, d.age_years, f.body_mass_index
FROM public.participant AS p
JOIN public.survey_cycle AS s USING (cycle_id)
LEFT JOIN public.demographic_profile AS d USING (participant_id)
LEFT JOIN public.physiological_profile AS f USING (participant_id)
ORDER BY p.participant_id
LIMIT 10;

SELECT s.period_label, COUNT(*) AS records, ROUND(AVG(f.body_mass_index), 2) AS mean_bmi
FROM public.survey_cycle AS s
JOIN public.participant AS p USING (cycle_id)
JOIN public.physiological_profile AS f USING (participant_id)
GROUP BY s.start_year, s.period_label
HAVING COUNT(f.body_mass_index) > 0
ORDER BY s.start_year;

SELECT f.participant_id, f.body_mass_index
FROM public.physiological_profile AS f
WHERE f.body_mass_index > (SELECT AVG(body_mass_index) FROM public.physiological_profile)
ORDER BY f.body_mass_index DESC, f.participant_id
LIMIT 10;

SELECT s.period_label
FROM public.survey_cycle AS s
WHERE NOT EXISTS (
    SELECT 1 FROM public.participant AS p
    JOIN public.medication_entry AS m USING (participant_id)
    WHERE p.cycle_id = s.cycle_id
)
ORDER BY s.start_year;

(SELECT participant_id FROM public.demographic_profile
 EXCEPT
 SELECT participant_id FROM public.physiological_profile)
ORDER BY participant_id
LIMIT 10;
