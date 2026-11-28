SELECT s.period_label, COUNT(p.participant_id) AS participants
FROM survey_cycle AS s
LEFT JOIN participant AS p USING (cycle_id)
GROUP BY s.start_year, s.period_label
ORDER BY s.start_year;

SELECT d.drug_class, COUNT(*) AS entries, COUNT(DISTINCT m.participant_id) AS participants
FROM medication_entry AS m
JOIN drug_reference AS d USING (drug_code)
GROUP BY d.drug_class
ORDER BY entries DESC, d.drug_class
LIMIT 5;

SELECT s.period_label
FROM survey_cycle AS s
WHERE NOT EXISTS (
    SELECT 1
    FROM participant AS p
    JOIN medication_entry AS m USING (participant_id)
    WHERE p.cycle_id = s.cycle_id
)
ORDER BY s.start_year;
