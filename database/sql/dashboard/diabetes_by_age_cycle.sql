WITH responses AS (
    SELECT p.cycle_id,
           CASE WHEN d.age_years < 20 THEN 'under 20'
                WHEN d.age_years < 40 THEN '20-39'
                WHEN d.age_years < 60 THEN '40-59'
                ELSE '60+' END AS age_group,
           q.diabetes_code
    FROM questionnaire_profile AS q
    JOIN demographic_profile AS d USING (participant_id)
    JOIN participant AS p USING (participant_id)
    WHERE d.age_years IS NOT NULL
      AND q.diabetes_code IN ('1', '1.0', '2', '2.0', '3', '3.0')
)
SELECT sc.cycle_id, sc.period_label, r.age_group,
       COUNT(*) FILTER (WHERE r.diabetes_code IN ('1', '1.0')) AS reported_diabetes,
       COUNT(*) FILTER (WHERE r.diabetes_code IN ('3', '3.0')) AS reported_borderline,
       COUNT(*) AS respondents
FROM responses AS r
JOIN survey_cycle AS sc USING (cycle_id)
GROUP BY sc.cycle_id, sc.period_label, sc.start_year, r.age_group
ORDER BY sc.start_year, sc.cycle_id, r.age_group;
