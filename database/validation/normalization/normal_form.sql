SELECT 'participant_id determines cycle_id' AS dependency, COUNT(*) AS violations
FROM (
    SELECT participant_id FROM public.participant
    GROUP BY participant_id HAVING COUNT(DISTINCT cycle_id) > 1
) AS inconsistent
UNION ALL
SELECT 'cycle_id determines period_label', COUNT(*)
FROM (
    SELECT cycle_id FROM public.survey_cycle
    GROUP BY cycle_id HAVING COUNT(DISTINCT period_label) > 1
) AS inconsistent
UNION ALL
SELECT 'drug_code determines its label and class', COUNT(*)
FROM (
    SELECT drug_code FROM public.drug_reference
    GROUP BY drug_code HAVING COUNT(DISTINCT (drug_label, drug_class)) > 1
) AS inconsistent;

SELECT c.relname AS relation, pg_get_constraintdef(k.oid) AS candidate_key
FROM pg_constraint AS k
JOIN pg_class AS c ON c.oid = k.conrelid
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND k.contype IN ('p', 'u')
ORDER BY c.relname, k.contype;
