"""Run the repository's SQL validation exercises from the dashboard."""

from typing import Literal

from sqlparse import split

from .database_validation import VALIDATION_SCRIPT
from .project_validation import PROJECT_CHECKS, MedicationRollback, project_transaction
from .sql_activity import capture_sql, record_sql_result

ValidationExercise = Literal[
    "schema", "queries", "transactions", "normalization", "concurrency", "performance",
    "project-counts", "project-queries", "project-transaction", "project-indexes",
    "participant-insert", "participant-update", "participant-delete", "participant-verify",
]
SCHEMA_FILE = "schema/relational_schema.sql"
EXERCISES = {
    "schema": SCHEMA_FILE,
    "queries": "queries/query_operation.sql",
    "project-queries": "queries/query_operation.sql",
    "normalization": "normalization/normal_form.sql",
    "concurrency": "concurrency/concurrency_control.sql",
    "performance": "performance/index_and_query_plan.sql",
}
PREVIEW_ROWS = 50


def run_dashboard_validation(engine, exercise: ValidationExercise, queries, rollback: MedicationRollback | None = None):
    with engine.connect() as connection:
        connection = connection.execution_options(isolation_level="AUTOCOMMIT")
        connection.detach()
        with capture_sql(connection, queries):
            connection.exec_driver_sql("SET search_path TO public, pg_catalog, pg_temp")
            connection.exec_driver_sql("SET statement_timeout = '10s'")
            if rollback is not None:
                return project_transaction(connection, rollback)
            if exercise in PROJECT_CHECKS:
                return PROJECT_CHECKS[exercise](connection)
            exercise_file = EXERCISES[exercise]
            count, outputs = run_exercise_file(connection, exercise_file)
    return {"file": exercise_file, "statements_executed": count, "outputs": outputs}


def run_exercise_file(connection, relative_path):
    statements = split((VALIDATION_SCRIPT.parent / relative_path).read_text(encoding="utf-8"))
    notices = connection.connection.dbapi_connection.notices
    outputs = []
    for index, statement in enumerate(statements, start=1):
        notices.clear()
        with connection.exec_driver_sql(statement, execution_options={"no_parameters": True}) as result:
            if result.returns_rows or notices:
                keys = list(result.keys()) if result.returns_rows else []
                fields = [i for i, key in enumerate(keys) if key != "current_database"]
                rows = result.fetchmany(PREVIEW_ROWS + 1) if result.returns_rows else []
                output = {
                    "statement": index,
                    "columns": [keys[i] for i in fields],
                    "rows": [[row[i] for i in fields] for row in rows[:PREVIEW_ROWS]],
                    "truncated": len(rows) > PREVIEW_ROWS,
                    "notices": [notice.strip() for notice in notices],
                }
                outputs.append(output)
                record_sql_result(
                    connection, output["columns"], output["rows"],
                    truncated=output["truncated"], notices=output["notices"],
                )
    return len(statements), outputs
