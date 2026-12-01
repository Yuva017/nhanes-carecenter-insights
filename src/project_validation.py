"""Run CareCenter database checks from the dashboard."""

from decimal import Decimal
from functools import partial
import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlparse import split

from .db import survey_record_counts
from .sql_activity import capture_sql, record_sql_result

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
DEMO_PARTICIPANT = text("""
    INSERT INTO public.participant (participant_id, source_seqn, cycle_id)
    VALUES (:participant_id, 999997, COALESCE(:cycle_id, (
        SELECT cycle_id FROM public.survey_cycle ORDER BY start_year, cycle_id LIMIT 1
    )))
""")
DEMO_PROFILE = text("""
    INSERT INTO public.physiological_profile (participant_id, body_mass_index, systolic_bp)
    VALUES (:participant_id, :starting_bmi, 120)
""")
MEDICATION_INSERT = text("""
    INSERT INTO public.medication_entry (participant_id, source_row_no, drug_code, duration_days)
    VALUES (:participant_id, :source_row_no, CASE WHEN :source_row_no = 1
        THEN COALESCE(:valid_drug_code, (SELECT MIN(drug_code) FROM public.drug_reference))
        ELSE :rejected_drug_code END, :duration_days)
""")
DEMO_BMI = text("""
    SELECT body_mass_index FROM public.physiological_profile WHERE participant_id = :participant_id
""")
DEMO_UPDATE = text("""
    UPDATE public.physiological_profile SET body_mass_index = :attempted_bmi
    WHERE participant_id = :participant_id
""")
DEMO_STATE = text("""
    SELECT f.body_mass_index AS bmi,
           COUNT(m.medication_id) AS medication_entries,
           COUNT(*) FILTER (WHERE m.source_row_no = 2) AS second_medication_entries
    FROM public.physiological_profile AS f
    LEFT JOIN public.medication_entry AS m USING (participant_id)
    WHERE f.participant_id = :participant_id
    GROUP BY f.body_mass_index
""")

ParticipantID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
DrugCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
DemoBMI = Annotated[Decimal, Field(gt=0, max_digits=7, decimal_places=2)]
MedicationDays = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
DEFAULT_REJECTED_DRUG_CODE = "CARE_DEMO_MISSING_RX"


class MedicationRollback(BaseModel):
    participant_id: ParticipantID = "CARE_DEMO_TX"
    cycle_id: int | None = None
    valid_drug_code: DrugCode | None = None
    rejected_drug_code: DrugCode | None = None
    starting_bmi: DemoBMI = Decimal("25")
    attempted_bmi: DemoBMI = Decimal("42")
    duration_days: MedicationDays = Decimal("30")


class ParticipantDemoConflict(Exception):
    pass


class MedicationRollbackInputError(ValueError):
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


def list_rollback_options(engine, queries):
    options = {}
    with engine.connect() as connection, capture_sql(connection, queries):
        for key, statement in (
            ("periods", "SELECT cycle_id, period_label FROM public.survey_cycle ORDER BY start_year, cycle_id"),
            ("drugs", "SELECT drug_code, drug_label FROM public.drug_reference ORDER BY drug_code"),
        ):
            with connection.exec_driver_sql(statement) as result:
                rows = result.mappings().all()
                record_sql_result(connection, result.keys(), rows, row_count=len(rows))
                options[key] = [dict(row) for row in rows]
    return options


def seed_medication_demo(connection, demo=None):
    inputs = (demo or MedicationRollback()).model_dump()
    connection.execute(DEMO_PARTICIPANT, inputs).close()
    connection.execute(DEMO_PROFILE, inputs).close()


def insert_demo_medication(connection, *, second=False, demo=None):
    inputs = (demo or MedicationRollback(rejected_drug_code=DEFAULT_REJECTED_DRUG_CODE)).model_dump()
    connection.execute(MEDICATION_INSERT, {
        **inputs, "source_row_no": 2 if second else 1,
    }).close()


def expected_sqlstate(operation, *states):
    try:
        operation()
    except DBAPIError as error:
        state = getattr(error.orig, "pgcode", None)
        if state in states:
            return state
        raise
    raise RuntimeError(f"Expected PostgreSQL to return one of {states}")


def project_transaction(connection, demo=None):
    demo = demo or MedicationRollback(rejected_drug_code=DEFAULT_REJECTED_DRUG_CODE)
    if demo.starting_bmi == demo.attempted_bmi:
        raise MedicationRollbackInputError("Enter a different BMI for the attempted update.")

    inputs = demo.model_dump()
    has_second_medication = demo.rejected_drug_code is not None
    trigger_state = None
    connection.exec_driver_sql("BEGIN")
    try:
        try:
            seed_medication_demo(connection, demo)
            insert_demo_medication(connection, demo=demo)
        except DBAPIError as error:
            state = getattr(error.orig, "pgcode", None)
            constraint = getattr(error.orig.diag, "constraint_name", None)
            if state == "23505" and constraint == "participant_pkey":
                raise ParticipantDemoConflict("That participant ID already exists. Enter a new demo ID.") from error
            if state == "23503" and constraint == "fk_participant_cycle":
                raise MedicationRollbackInputError("Choose a survey period that exists in the database.") from error
            if (state == "23503" and constraint == "fk_med_drug") or state == "P0001":
                raise MedicationRollbackInputError("Choose a valid drug code from the reference list.") from error
            raise

        if has_second_medication:
            connection.exec_driver_sql("SAVEPOINT before_medication_change")
        connection.execute(DEMO_UPDATE, inputs).close()
        if has_second_medication:
            try:
                insert_demo_medication(connection, second=True, demo=demo)
            except DBAPIError as error:
                trigger_state = getattr(error.orig, "pgcode", None)
                if trigger_state not in {"23503", "P0001"}:
                    raise
                aborted_state = expected_sqlstate(lambda: connection.execute(DEMO_BMI, inputs), "25P02")
                connection.exec_driver_sql("ROLLBACK TO SAVEPOINT before_medication_change")
        with connection.execute(DEMO_STATE, inputs) as result:
            columns = result.keys()
            rows = [list(row) for row in result]
            record_sql_result(connection, columns, rows)
    finally:
        connection.exec_driver_sql("ROLLBACK")

    if trigger_state is not None:
        expected = [demo.starting_bmi, 1, 0]
        summary = f"PostgreSQL rejected {demo.rejected_drug_code} and restored BMI to {demo.starting_bmi}."
        outputs = [
            output("State after rollback to savepoint", ("bmi_after_rollback", "valid_entries", "rejected_entries"), rows),
            output("Expected PostgreSQL errors", ("step", "SQLSTATE"), [
                ["Medication drug code rejected", trigger_state],
                ["Next statement was blocked in the aborted transaction", aborted_state],
            ]),
        ]
    else:
        entries = 2 if has_second_medication else 1
        expected = [demo.attempted_bmi, entries, entries - 1]
        medication = "two medications" if has_second_medication else "one medication"
        summary = f"PostgreSQL updated BMI to {demo.attempted_bmi} and inserted {medication}."
        outputs = [output("Successful changes before cleanup", columns, rows)]
    if rows != [expected]:
        raise RuntimeError("The transaction check returned an unexpected database state")
    return {
        "source": "src/project_validation.py",
        "summary": f"{summary} The final rollback cleared the test rows.",
        "outputs": outputs,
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
