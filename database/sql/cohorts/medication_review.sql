CREATE PROCEDURE pg_temp.build_medication_review(
    selected_classes text[], threshold integer, cohort jsonb
)
LANGUAGE plpgsql AS $$
DECLARE
    problem text;
    participant_total bigint;
BEGIN
    SELECT selected.class_name, counts.participants
    INTO problem, participant_total
    FROM unnest(selected_classes) WITH ORDINALITY AS selected(class_name, position)
    LEFT JOIN jsonb_to_recordset(cohort) AS counts(drug_class text, participants bigint)
        ON counts.drug_class = selected.class_name
    WHERE counts.participants IS NULL OR counts.participants < threshold
    ORDER BY selected.position
    LIMIT 1;

    IF FOUND THEN
        IF participant_total IS NULL THEN
            RAISE EXCEPTION USING ERRCODE = 'P2002',
                MESSAGE = 'A selected class is no longer in the cohort. Run the analysis again.';
        END IF;
        RAISE EXCEPTION USING ERRCODE = 'P2001',
            MESSAGE = problem || ' has ' || participant_total ||
                      ' participants. The review minimum is ' || threshold || '.';
    END IF;
END;
$$;
