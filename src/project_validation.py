"""Run CareCenter database checks from the dashboard."""

from functools import partial
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlparse import split

from .db import survey_record_counts
from .sql_activity import record_sql_result

DATABASE = Path(__file__).resolve().parents[1] / "database"
PARTICIPANT_CHANGES = "sql/participants/manage_participant.sql"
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
MEDICATION_SEED = "validation/transactions/participant_medication_seed.sql"
MEDICATION_INSERT = text("""
    INSERT INTO public.medication_entry (participant_id, source_row_no, drug_code, duration_days)
    VALUES ('CARE_DEMO_TX', :source_row_no, CASE WHEN :valid
        THEN (SELECT MIN(drug_code) FROM public.drug_reference)
        ELSE 'CARE_DEMO_MISSING_RX' END, 30)
""")
DEMO_BMI = "SELECT body_mass_index FROM public.physiological_profile WHERE participant_id = 'CARE_DEMO_TX'"


class ParticipantDemoConflict(Exception):
    pass


def sql_statements(path):
    return split((DATABASE / path).read_text(encoding="utf-8"))


def output(label, columns=(), rows=(), notices=()):
    return {"label": label, "columns": list(columns), "rows": rows, "notices": list(notices)}


def query_output(connection, label, statement):
    with connection.exec_driver_sql(statement) as result:
        columns = result.keys()
        rows = [list(row) for row in result]
        record_sql_result(connection, columns, rows)
        return output(label, columns, rows)


def record_counts(connection):
    rows = survey_record_counts(connection)
    record_sql_result(connection, ("relation", "rows"), rows)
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


def participant_crud(connection, *, step):
    start, end = PARTICIPANT_STEP_RANGES[step]
    statements = sql_statements(PARTICIPANT_CHANGES)
    outputs = []
    connection.exec_driver_sql("BEGIN")
    try:
        for label, statement in zip(PARTICIPANT_CHANGE_LABELS[start:end], statements[start:end], strict=True):
            result = query_output(connection, label, statement)
            result["sql"] = statement
            outputs.append(result)
        if step in {"update", "delete"} and not outputs[0]["rows"]:
            raise ParticipantDemoConflict("No matching demo participant. Insert the demo participant first.")
        connection.exec_driver_sql("COMMIT")
    except Exception as error:
        connection.exec_driver_sql("ROLLBACK")
        if step == "insert" and isinstance(error, DBAPIError) and getattr(error.orig, "pgcode", None) == "23505":
            raise ParticipantDemoConflict(
                "The demo participant ID is already in use. Review the existing row in Prisma Studio."
            ) from error
        raise

    summary = "Step completed in PostgreSQL."
    if step == "verify":
        summary = (
            "PostgreSQL found zero participant and profile rows."
            if outputs[0]["rows"] == [[0, 0]]
            else "The participant or profile is still present."
        )
    return {"source": f"database/{PARTICIPANT_CHANGES}", "outputs": outputs, "summary": summary}


def seed_medication_demo(connection):
    connection.exec_driver_sql((DATABASE / MEDICATION_SEED).read_text(encoding="utf-8"))


def insert_demo_medication(connection, *, valid):
    connection.execute(MEDICATION_INSERT, {"source_row_no": 1 if valid else 2, "valid": valid}).close()


def expected_sqlstate(operation, *states):
    try:
        operation()
    except DBAPIError as error:
        state = getattr(error.orig, "pgcode", None)
        if state in states:
            return state
        raise
    raise RuntimeError(f"Expected PostgreSQL to return one of {states}")


def project_transaction(connection):
    connection.exec_driver_sql("BEGIN")
    try:
        seed_medication_demo(connection)
        insert_demo_medication(connection, valid=True)
        connection.exec_driver_sql("SAVEPOINT before_medication_change")
        connection.exec_driver_sql("""
            UPDATE public.physiological_profile SET body_mass_index = 42
            WHERE participant_id = 'CARE_DEMO_TX'
        """)
        trigger_state = expected_sqlstate(
            lambda: insert_demo_medication(connection, valid=False), "23503", "P0001"
        )
        aborted_state = expected_sqlstate(lambda: connection.exec_driver_sql(DEMO_BMI), "25P02")
        connection.exec_driver_sql("ROLLBACK TO SAVEPOINT before_medication_change")
        result = query_output(connection, "State after rollback to savepoint", """
            SELECT f.body_mass_index AS bmi_after_rollback,
                   COUNT(*) FILTER (WHERE m.source_row_no = 1) AS valid_entries,
                   COUNT(*) FILTER (WHERE m.source_row_no = 2) AS rejected_entries
            FROM public.physiological_profile AS f
            LEFT JOIN public.medication_entry AS m USING (participant_id)
            WHERE f.participant_id = 'CARE_DEMO_TX'
            GROUP BY f.body_mass_index
        """)
    finally:
        connection.exec_driver_sql("ROLLBACK")

    if result["rows"] != [[25, 1, 0]]:
        raise RuntimeError("The rollback check returned an unexpected database state")
    return {
        "source": "database/validation/project_transaction.sql",
        "summary": "PostgreSQL rejected the unknown drug code and restored BMI to 25. The final rollback cleared the test rows.",
        "outputs": [
            result,
            output("Expected PostgreSQL errors", ("step", "SQLSTATE"), [
                ["Medication drug code rejected", trigger_state],
                ["Next statement was blocked in the aborted transaction", aborted_state],
            ]),
        ],
    }


BENCHMARK_CASES = (
    "Participants in survey cycle 10",
    "Medication entries for drug a10061",
    "Dietary energy between 1,800 and 1,810 kcal",
)


def benchmark_sample(connection, queries):
    measurements = []
    for query in queries:
        with connection.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}") as result:
            columns = result.keys()
            plans = result.scalar_one()
            record_sql_result(connection, columns, [(plans,)])
        with connection.exec_driver_sql(query) as result:
            rows = result.all()
            record_sql_result(connection, result.keys(), rows)
        measurements.append((plans[0], rows))
    return measurements


def project_indexes(connection):
    queries = [
        statement.removeprefix("EXPLAIN (ANALYZE, BUFFERS)").strip()
        for statement in sql_statements("benchmark/explain_queries.sql")
    ]
    connection.exec_driver_sql("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
    try:
        connection.exec_driver_sql("""
            SET LOCAL enable_seqscan = on;
            SET LOCAL enable_indexscan = off;
            SET LOCAL enable_indexonlyscan = off;
            SET LOCAL enable_bitmapscan = off;
        """)
        before = benchmark_sample(connection, queries)
        connection.exec_driver_sql((DATABASE / "benchmark/planner_settings.sql").read_text(encoding="utf-8"))
        after = benchmark_sample(connection, queries)
    finally:
        connection.exec_driver_sql("ROLLBACK")

    comparison = []
    plans = []
    for label, (first, first_rows), (second, second_rows) in zip(BENCHMARK_CASES, before, after, strict=True):
        comparison.append([
            label, first["Plan"]["Total Cost"], second["Plan"]["Total Cost"],
            first["Execution Time"], second["Execution Time"], "Yes" if first_rows == second_rows else "No",
        ])
        plans.extend(
            output(f"{label} · {stage}", notices=[json.dumps(plan, indent=2)])
            for stage, plan in (("index scans disabled", first), ("normal planner", second))
        )
    return {
        "source": "database/benchmark/explain_queries.sql",
        "summary": "Compared three queries on the loaded survey tables with index scans disabled and with normal planner settings.",
        "outputs": [
            output(
                "Index comparison",
                ("query", "cost_scans_disabled", "cost_normal", "ms_scans_disabled", "ms_normal", "results_match"),
                comparison,
            ),
            *plans,
        ],
    }


PROJECT_CHECKS = {
    "project-counts": record_counts,
    "project-transaction": project_transaction,
    "transactions": project_transaction,
    "project-indexes": project_indexes,
    "participant-insert": partial(participant_crud, step="insert"),
    "participant-update": partial(participant_crud, step="update"),
    "participant-delete": partial(participant_crud, step="delete"),
    "participant-verify": partial(participant_crud, step="verify"),
}
