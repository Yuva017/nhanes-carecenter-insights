WITH measured AS (
    SELECT sc.cycle_id, sc.period_label, sc.start_year,
           LEAST(age_years / 10, 8) AS age_decade,
           f.systolic_bp
    FROM participant AS p
    JOIN demographic_profile USING (participant_id)
    JOIN physiological_profile AS f USING (participant_id)
    JOIN survey_cycle AS sc ON sc.cycle_id = p.cycle_id
    WHERE age_years >= 20 AND f.systolic_bp IS NOT NULL
), summaries AS (
    SELECT cycle_id, period_label, start_year, age_decade, COUNT(*) AS observations,
           PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75])
               WITHIN GROUP (ORDER BY systolic_bp) AS quartiles
    FROM measured
    GROUP BY GROUPING SETS ((age_decade), (cycle_id, period_label, start_year, age_decade))
)
SELECT cycle_id, period_label, age_decade, observations,
       ROUND(quartiles[1]::numeric, 1) AS q1_systolic,
       ROUND(quartiles[2]::numeric, 1) AS median_systolic,
       ROUND(quartiles[3]::numeric, 1) AS q3_systolic
FROM summaries
ORDER BY start_year NULLS FIRST, cycle_id, age_decade;
