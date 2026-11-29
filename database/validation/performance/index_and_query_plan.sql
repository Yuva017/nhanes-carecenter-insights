SELECT tablename AS relation, indexname AS index_name, indexdef AS definition
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename IN ('participant', 'medication_entry', 'dietary_entry')
ORDER BY tablename, indexname;

EXPLAIN (ANALYZE, BUFFERS)
SELECT participant_id, source_seqn
FROM public.participant
WHERE cycle_id = 10
ORDER BY participant_id
LIMIT 25;
