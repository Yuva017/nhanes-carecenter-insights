CREATE INDEX idx_bench_participant_cycle_order
    ON participant (cycle_id, participant_id) INCLUDE (source_seqn);

CREATE INDEX idx_bench_medication_drug_order
    ON medication_entry (drug_code, medication_id) INCLUDE (participant_id, duration_days);

CREATE INDEX idx_bench_dietary_energy_amount
    ON dietary_entry (amount, participant_id) WHERE dietary_code = 'DRXTKCAL';
