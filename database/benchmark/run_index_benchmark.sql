\set ON_ERROR_STOP on
\pset pager off
BEGIN;
\ir planner_settings.sql
DROP INDEX IF EXISTS idx_bench_participant_cycle_order;
DROP INDEX IF EXISTS idx_bench_medication_drug_order;
DROP INDEX IF EXISTS idx_bench_dietary_energy_amount;
ANALYZE participant, medication_entry, dietary_entry;

\echo 'Before: primary keys and existing schema indexes'
\ir explain_queries.sql
\ir indexes.sql
\echo 'After: query-specific indexes'
\ir explain_queries.sql
ROLLBACK;
