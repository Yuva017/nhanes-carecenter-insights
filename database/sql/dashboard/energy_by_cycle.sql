-- Average repeated energy records within each participant before comparing periods.
WITH participant_energy AS (
    SELECT participant_id, AVG(amount) AS energy
    FROM dietary_entry
    WHERE dietary_code = 'DRXTKCAL' AND amount IS NOT NULL
    GROUP BY participant_id
)
SELECT sc.period_label, COUNT(*) AS observations,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY energy)::numeric, 1) AS median_energy
FROM participant_energy
JOIN participant USING (participant_id)
JOIN survey_cycle AS sc USING (cycle_id)
GROUP BY sc.cycle_id, sc.period_label, sc.start_year
ORDER BY sc.start_year, sc.cycle_id;
