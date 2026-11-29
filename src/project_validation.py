"""Run CareCenter database checks from the dashboard."""

import csv
from functools import partial
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlparse import split

from .db import SURVEY_TABLES, survey_record_counts

DATABASE = Path(__file__).resolve().parents[1] / "database"
PARTICIPANT_SQL = "sql/participants"
PARTICIPANT_CHANGES = f"{PARTICIPANT_SQL}/manage_participant.sql"
PARTICIPANT_CHANGE_LABELS = (
    "Insert a participant with a valid survey cycle",
    "Insert the participant’s demographic profile",
    "Update the participant’s age",
    "Delete the participant",
    "Verify the participant and demographic profile were deleted",
)
PARTICIPANT_STEP_RANGES = {
    "insert": (0, 2),
    "update": (2, 3),
    "delete": (3, 4),
    "verify": (4, 5),
}


def sql_statements(path):
    return split((DATABASE / path).read_text(encoding="utf-8"))


def output(label, columns=(), rows=(), notices=()):
    return {"label": label, "columns": list(columns), "rows": rows, "notices": list(notices)}


def query_output(connection, label, statement):
    with connection.exec_driver_sql(statement) as result:
        return output(label, result.keys(), [list(row) for row in result])


def record_counts(connection):
    rows = survey_record_counts(connection)
    total = sum(count for _, count in rows)
    threshold = 3_000
    return {
        "source": "src/db.py",
        "summary": f"{total:,} records across {len(rows)} survey tables. "
                   + ("Meets the 3,000-record target." if total >= threshold else "Below the 3,000-record target."),
        "outputs": [
            output("Live NHANES row counts", ("relation", "records"), [list(row) for row in rows] + [["Total", total]])
        ],
    }


def load_project_sample(connection, tables=SURVEY_TABLES):
    connection.exec_driver_sql((DATABASE / "create.sql").read_text(encoding="utf-8"))
    for table in tables:
        with (DATABASE / "sample" / f"{table}.csv").open(encoding="utf-8", newline="") as sample:
            reader = csv.DictReader(sample)
            columns = ", ".join(reader.fieldnames)
            values = ", ".join(f":{column}" for column in reader.fieldnames)
            rows = [
                {column: None if value == "" else value for column, value in row.items()}
                for row in reader
            ]
            connection.execute(text(f"INSERT INTO pg_temp.{table} ({columns}) VALUES ({values})"), rows)


def run_participant_changes(connection, labels, *, start=0):
    begin, *statements, commit = sql_statements(PARTICIPANT_CHANGES)
    connection.exec_driver_sql(begin)
    for statement in statements[:start]:
        connection.exec_driver_sql(statement).close()

    outputs = []
    selected = statements[start:start + len(labels)]
    for label, statement in zip(labels, selected, strict=True):
        result = query_output(connection, label, statement)
        result["sql"] = statement
        outputs.append(result)
    connection.exec_driver_sql(commit)
    return outputs


def participant_crud(connection, *, step):
    load_project_sample(connection, tables=("survey_cycle",))
    start, end = PARTICIPANT_STEP_RANGES[step]
    labels = PARTICIPANT_CHANGE_LABELS[start:end]
    return {
        "source": f"database/{PARTICIPANT_CHANGES}",
        "outputs": run_participant_changes(connection, labels, start=start),
    }


def project_queries(connection):
    load_project_sample(connection)
    for statement in sql_statements(f"{PARTICIPANT_SQL}/participant_routines.sql"):
        connection.exec_driver_sql(statement)

    reads = sql_statements("validation/queries/project_selects.sql")
    for filename in ("bmi_above_overall_average.sql", "medications_with_chemical_comments.sql"):
        reads.extend(sql_statements(f"{PARTICIPANT_SQL}/{filename}"))
    outputs = [
        query_output(connection, label, statement)
        for label, statement in zip(
            (
                "1. Join and group participants by survey cycle",
                "2. Count medication entries and distinct participants by class",
                "3. Find survey cycles without linked medication entries",
                "4. Compare participant BMI with the sample average",
                "5. Join medication entries with chemical comments",
            ),
            reads,
            strict=True,
        )
    ]

    change_labels = [f"{index}. {label}" for index, label in enumerate(PARTICIPANT_CHANGE_LABELS, start=6)]
    outputs.extend(run_participant_changes(connection, change_labels))

    for label, statement in (
        ("11. Call the add participant function", """
            SELECT 'Participant added' AS result FROM pg_temp.add_participant(
                'CARE_DEMO_ROUTINE', 999998,
                (SELECT cycle_id FROM survey_cycle ORDER BY start_year, cycle_id LIMIT 1),
                44::smallint, 'female'
            )
        """),
        ("12. Call the participant summary function", """
            SELECT * FROM pg_temp.participant_summary('CARE_DEMO_ROUTINE')
        """),
        ("13. Call the delete participant function", """
            SELECT 'Participant deleted' AS result FROM pg_temp.delete_participant('CARE_DEMO_ROUTINE')
        """),
        ("14. Confirm the participant was deleted", """
            SELECT COUNT(*) AS participant_after_delete
            FROM participant WHERE participant_id = 'CARE_DEMO_ROUTINE'
        """),
    ):
        outputs.append(query_output(connection, label, statement))
    return {
        "source": "database/validation/project_queries.sql",
        "summary": f"{len(outputs)} SQL operations completed on the temporary CareCenter sample.",
        "outputs": outputs,
    }


def expected_sqlstate(connection, statement, expected):
    try:
        connection.exec_driver_sql(statement)
    except DBAPIError as error:
        if getattr(error.orig, "pgcode", None) == expected:
            return expected
        raise
    raise RuntimeError(f"Expected PostgreSQL to return SQLSTATE {expected}")


def project_transaction(connection):
    load_project_sample(connection)
    for statement in sql_statements("sql/medications/validate_and_insert_medication.sql"):
        connection.exec_driver_sql(
            statement.replace(
                "EXECUTE FUNCTION trg_medication_validate(",
                "EXECUTE FUNCTION pg_temp.trg_medication_validate(",
            ),
            execution_options={"no_parameters": True},
        )

    connection.exec_driver_sql("""
        BEGIN;
        INSERT INTO drug_reference (drug_code, drug_label, drug_class)
        VALUES ('CARE_DEMO_VALID_RX', 'Validation fixture', 'Validation fixture');
        INSERT INTO participant (participant_id, source_seqn, cycle_id)
        VALUES ('CARE_DEMO_TX', 999997, (SELECT MIN(cycle_id) FROM survey_cycle));
        INSERT INTO physiological_profile (participant_id, body_mass_index, systolic_bp)
        VALUES ('CARE_DEMO_TX', 25, 120);
        SELECT pg_temp.insert_medication_safe('CARE_DEMO_TX', 1, 'CARE_DEMO_VALID_RX', 30);
        COMMIT;
    """)
    connection.exec_driver_sql("BEGIN")
    try:
        connection.exec_driver_sql("""
            UPDATE physiological_profile SET body_mass_index = 42
            WHERE participant_id = 'CARE_DEMO_TX'
        """)
        trigger_state = expected_sqlstate(connection, """
            SELECT pg_temp.insert_medication_safe('CARE_DEMO_TX', 2, 'CARE_DEMO_MISSING_RX', 30)
        """, "P0001")
        aborted_state = expected_sqlstate(connection, """
            SELECT body_mass_index FROM physiological_profile WHERE participant_id = 'CARE_DEMO_TX'
        """, "25P02")
    finally:
        connection.exec_driver_sql("ROLLBACK")

    connection.exec_driver_sql("""
        BEGIN;
        INSERT INTO transaction_log (operation, error_message)
        VALUES ('CARE_DEMO_TX', 'Invalid drug code rejected and the transaction rolled back');
        COMMIT;
    """)
    result = query_output(connection, "State after rollback and audit commit", """
        SELECT f.body_mass_index AS bmi_after_rollback,
               COUNT(*) FILTER (WHERE m.source_row_no = 1) AS valid_entries,
               COUNT(*) FILTER (WHERE m.source_row_no = 2) AS rejected_entries,
               EXISTS (SELECT 1 FROM transaction_log WHERE operation = 'CARE_DEMO_TX') AS failure_audit_persisted
        FROM physiological_profile AS f
        LEFT JOIN medication_entry AS m USING (participant_id)
        WHERE f.participant_id = 'CARE_DEMO_TX'
        GROUP BY f.body_mass_index
    """)
    if result["rows"] != [[25, 1, 0, True]]:
        raise RuntimeError("The trigger and rollback check returned an unexpected database state")
    return {
        "source": "database/validation/project_transaction.sql",
        "summary": "The trigger rejected the invalid drug. Rollback restored BMI to 25 and kept the valid entry.",
        "outputs": [
            result,
            output("Expected PostgreSQL errors", ("step", "SQLSTATE"), [
                ["Trigger rejected an unknown drug", trigger_state],
                ["Next statement was blocked in the aborted transaction", aborted_state],
            ]),
        ],
    }


BENCHMARK_CASES = (
    ("Participants in survey cycle 10", "participant", "participant_id"),
    ("Medication entries for drug a10061", "medication_entry", "medication_id"),
    ("Dietary energy between 1,800 and 1,810 kcal", "dietary_entry", "dietary_id"),
)


def benchmark_sample(connection, queries):
    measurements = []
    for query in queries:
        plan = connection.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}").scalar_one()[0]
        rows = connection.exec_driver_sql(query).all()
        measurements.append((plan, rows))
    return measurements


def project_indexes(connection):
    queries = [
        statement.removeprefix("EXPLAIN (ANALYZE, BUFFERS)").strip()
        for statement in sql_statements("benchmark/explain_queries.sql")
    ]
    connection.exec_driver_sql("BEGIN")
    try:
        connection.exec_driver_sql((DATABASE / "benchmark/planner_settings.sql").read_text(encoding="utf-8"))
        for _, table, key in BENCHMARK_CASES:
            connection.exec_driver_sql(f"CREATE TEMP TABLE {table} AS SELECT * FROM public.{table}")
            connection.exec_driver_sql(f"ALTER TABLE pg_temp.{table} ADD PRIMARY KEY ({key})")
            connection.exec_driver_sql(f"ANALYZE pg_temp.{table}")
        before = benchmark_sample(connection, queries)
        for statement in sql_statements("benchmark/indexes.sql"):
            connection.exec_driver_sql(statement)
        after = benchmark_sample(connection, queries)
    finally:
        connection.exec_driver_sql("ROLLBACK")

    comparison = []
    plans = []
    for (label, _, _), (first, first_rows), (second, second_rows) in zip(BENCHMARK_CASES, before, after, strict=True):
        comparison.append([
            label, first["Plan"]["Total Cost"], second["Plan"]["Total Cost"],
            first["Execution Time"], second["Execution Time"], "Yes" if first_rows == second_rows else "No",
        ])
        plans.extend(
            output(f"{label} · {stage}", notices=[json.dumps(plan, indent=2)])
            for stage, plan in (("before indexing", first), ("after indexing", second))
        )
    return {
        "source": "database/benchmark/run_index_benchmark.sql",
        "summary": "Compared three queries on temporary copies of the loaded NHANES tables. The baseline uses primary-key indexes.",
        "outputs": [
            output(
                "Index comparison",
                ("query", "cost_before", "cost_after", "ms_before", "ms_after", "results_match"),
                comparison,
            ),
            *plans,
        ],
    }


PROJECT_CHECKS = {
    "project-counts": record_counts,
    "project-queries": project_queries,
    "project-transaction": project_transaction,
    "project-indexes": project_indexes,
    "participant-insert": partial(participant_crud, step="insert"),
    "participant-update": partial(participant_crud, step="update"),
    "participant-delete": partial(participant_crud, step="delete"),
    "participant-verify": partial(participant_crud, step="verify"),
}
