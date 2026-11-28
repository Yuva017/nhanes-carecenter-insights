\set ON_ERROR_STOP on
BEGIN;
\copy survey_cycle (cycle_id, period_label, start_year, end_year) FROM 'database/sample/survey_cycle.csv' WITH (FORMAT csv, HEADER)
\copy participant (participant_id, source_seqn, cycle_id) FROM 'database/sample/participant.csv' WITH (FORMAT csv, HEADER)
\copy demographic_profile (participant_id, age_years, sex_code, race_code, poverty_ratio) FROM 'database/sample/demographic_profile.csv' WITH (FORMAT csv, HEADER)
\copy mortality_profile (participant_id, vital_status, followup_months) FROM 'database/sample/mortality_profile.csv' WITH (FORMAT csv, HEADER)
\copy questionnaire_profile (participant_id, smoking_code, diabetes_code) FROM 'database/sample/questionnaire_profile.csv' WITH (FORMAT csv, HEADER)
\copy occupation_profile (participant_id, employment_code, hours_worked) FROM 'database/sample/occupation_profile.csv' WITH (FORMAT csv, HEADER)
\copy physiological_profile (participant_id, body_mass_index, systolic_bp) FROM 'database/sample/physiological_profile.csv' WITH (FORMAT csv, HEADER)
\copy drug_reference (drug_code, drug_label, drug_class) FROM 'database/sample/drug_reference.csv' WITH (FORMAT csv, HEADER)
\copy medication_entry (participant_id, source_row_no, drug_code, duration_days) FROM 'database/sample/medication_entry.csv' WITH (FORMAT csv, HEADER)
\copy dietary_entry (participant_id, source_row_no, dietary_code, amount) FROM 'database/sample/dietary_entry.csv' WITH (FORMAT csv, HEADER)
\copy chemical_analyte (analyte_code, analyte_label, measurement_unit, cas_number) FROM 'database/sample/chemical_analyte.csv' WITH (FORMAT csv, HEADER)
\copy chemical_result (participant_id, analyte_code, measured_value) FROM 'database/sample/chemical_result.csv' WITH (FORMAT csv, HEADER)
\copy chemical_comment (participant_id, analyte_code, comment_code) FROM 'database/sample/chemical_comment.csv' WITH (FORMAT csv, HEADER)
\copy survey_weight (participant_id, weight_code, weight_value) FROM 'database/sample/survey_weight.csv' WITH (FORMAT csv, HEADER)
COMMIT;
