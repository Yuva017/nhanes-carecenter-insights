-- Keep participants with no linked entries in the denominator.
WITH entry_counts AS (
    SELECT participant_id, COUNT(*) AS entries
    FROM medication_entry
    GROUP BY participant_id
), participant_groups AS (
    SELECT p.cycle_id,
           CASE WHEN d.age_years IS NULL THEN 'unknown'
                WHEN d.age_years < 20 THEN 'under 20'
                WHEN d.age_years < 40 THEN '20-39'
                WHEN d.age_years < 60 THEN '40-59'
                ELSE '60+' END AS age_group,
           CASE WHEN e.entries >= 5 THEN 4
                WHEN e.entries >= 3 THEN 3
                ELSE COALESCE(e.entries, 0) END AS band
    FROM participant AS p
    LEFT JOIN demographic_profile AS d USING (participant_id)
    LEFT JOIN entry_counts AS e USING (participant_id)
)
SELECT sc.period_label, g.age_group, g.band, COUNT(*) AS participants
FROM participant_groups AS g
JOIN survey_cycle AS sc USING (cycle_id)
GROUP BY sc.cycle_id, sc.period_label, sc.start_year, g.age_group, g.band
ORDER BY sc.start_year, sc.cycle_id, g.age_group, g.band;
