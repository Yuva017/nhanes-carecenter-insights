-- Include every loaded participant in the age-group denominator.
WITH participants_by_age AS MATERIALIZED (
    SELECT p.participant_id, p.cycle_id,
           CASE WHEN d.age_years IS NULL THEN 'unknown'
                WHEN d.age_years < 20 THEN 'under 20'
                WHEN d.age_years < 40 THEN '20-39'
                WHEN d.age_years < 60 THEN '40-59'
                ELSE '60+' END AS age_group
    FROM participant AS p
    LEFT JOIN demographic_profile AS d USING (participant_id)
), cohorts AS (
    SELECT cycle_id, age_group, COUNT(*) AS cohort_size
    FROM participants_by_age
    GROUP BY cycle_id, age_group
), class_counts AS (
    SELECT p.cycle_id, p.age_group,
           COALESCE(NULLIF(BTRIM(d.drug_class), ''), 'Unclassified') AS drug_class,
           COUNT(*) AS entry_count,
           COUNT(DISTINCT p.participant_id) AS participant_count
    FROM participants_by_age AS p
    JOIN medication_entry AS m USING (participant_id)
    JOIN drug_reference AS d USING (drug_code)
    GROUP BY p.cycle_id, p.age_group, 3
)
SELECT sc.cycle_id, sc.period_label, c.age_group, c.cohort_size, cc.drug_class,
       COALESCE(cc.entry_count, 0) AS entry_count,
       COALESCE(cc.participant_count, 0) AS participant_count
FROM cohorts AS c
JOIN survey_cycle AS sc USING (cycle_id)
LEFT JOIN class_counts AS cc USING (cycle_id, age_group)
ORDER BY sc.start_year, sc.cycle_id, c.age_group, cc.drug_class;
