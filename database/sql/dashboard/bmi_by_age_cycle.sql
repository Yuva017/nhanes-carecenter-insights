-- Describe BMI among loaded participants with a recorded age.
WITH participants_by_age AS (
    SELECT sc.period_label, sc.start_year,
           CASE WHEN d.age_years < 20 THEN 'under 20'
                WHEN d.age_years < 40 THEN '20-39'
                WHEN d.age_years < 60 THEN '40-59'
                ELSE '60+' END AS age_group,
           p.body_mass_index
    FROM participant AS pt
    JOIN survey_cycle AS sc ON sc.cycle_id = pt.cycle_id
    JOIN demographic_profile AS d ON d.participant_id = pt.participant_id
    LEFT JOIN physiological_profile AS p ON p.participant_id = pt.participant_id
    WHERE d.age_years IS NOT NULL
), bmi_stats AS (
    SELECT period_label, MIN(start_year) AS start_year, age_group,
           COUNT(*) AS participants,
           COUNT(body_mass_index) AS observations,
           ROUND(AVG(body_mass_index), 2) AS avg_bmi,
           PERCENTILE_CONT(ARRAY[0.25, 0.50, 0.75])
               WITHIN GROUP (ORDER BY body_mass_index::double precision) AS quartiles
    FROM participants_by_age
    GROUP BY period_label, age_group
)
SELECT period_label, age_group, participants, observations, avg_bmi,
       ROUND(quartiles[1]::numeric, 2) AS q1_bmi,
       ROUND(quartiles[2]::numeric, 2) AS median_bmi,
       ROUND(quartiles[3]::numeric, 2) AS q3_bmi
FROM bmi_stats
ORDER BY start_year, period_label, age_group;
