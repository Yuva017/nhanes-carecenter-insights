EXPLAIN (ANALYZE, BUFFERS)
SELECT participant_id, source_seqn
FROM participant
WHERE cycle_id = 10
ORDER BY participant_id
LIMIT 25;

EXPLAIN (ANALYZE, BUFFERS)
SELECT medication_id, participant_id, duration_days
FROM medication_entry
WHERE drug_code = 'a10061'
ORDER BY medication_id
LIMIT 50;

EXPLAIN (ANALYZE, BUFFERS)
SELECT participant_id, amount
FROM dietary_entry
WHERE dietary_code = 'DRXTKCAL' AND amount BETWEEN 1800 AND 1810
ORDER BY amount, participant_id
LIMIT 50;
