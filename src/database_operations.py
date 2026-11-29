"""Run medication operations against the CareCenter schema and roll back test writes."""

from typing import Literal

from .project_validation import expected_sqlstate, insert_demo_medication, seed_medication_demo
from .sql_activity import capture_sql, record_sql_result

Scenario = Literal["summary", "record", "reject"]
SUMMARY = """
    SELECT CASE WHEN COUNT(*) = 0 THEN 'Needs review' ELSE 'Recorded' END AS status,
           COUNT(*) AS medication_count
    FROM public.medication_entry WHERE participant_id = 'CARE_DEMO_TX'
"""


def reject_demo_medication(connection):
    with connection.begin_nested():
        insert_demo_medication(connection, valid=False)


def medication_summary(connection):
    with connection.exec_driver_sql(SUMMARY) as result:
        row = dict(result.mappings().one())
        record_sql_result(connection, result.keys(), [row])
        return row


def run_medication_operation(engine, scenario: Scenario, queries: list | None = None) -> dict:
    with engine.connect() as connection, capture_sql(connection, queries):
        transaction = connection.begin()
        try:
            connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
            seed_medication_demo(connection)
            before = medication_summary(connection)
            trigger = "Not invoked"
            steps = ["Read the sample medication count from the project tables."]
            if scenario == "record":
                insert_demo_medication(connection, valid=True)
                trigger = "Accepted valid code"
                steps.append("PostgreSQL accepted the medication entry.")
            elif scenario == "reject":
                state = expected_sqlstate(lambda: reject_demo_medication(connection), "23503", "P0001")
                trigger = f"Rejected invalid code ({state})"
                steps.append("PostgreSQL rejected the unknown drug code and restored the savepoint.")
            after = medication_summary(connection)
            steps.append("Read the case again before rolling back the test rows.")
        finally:
            transaction.rollback()
            if queries is not None:
                queries.append({"sql": "ROLLBACK", "status": "completed"})
    return {"before": before, "after": after, "trigger": trigger, "steps": steps}
