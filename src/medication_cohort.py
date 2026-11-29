"""Analyze loaded medication data and prepare review results."""

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .sql_activity import capture_sql, record_sql_result

SQL_DIR = Path(__file__).resolve().parents[1] / "database" / "sql" / "cohorts"
AgeBand = Literal["all", "under20", "20to39", "40to59", "60plus"]
AGE_BOUNDS = {
    "all": (None, None),
    "under20": (None, 19),
    "20to39": (20, 39),
    "40to59": (40, 59),
    "60plus": (60, None),
}
DrugClass = Annotated[str, StringConstraints(min_length=1, max_length=120)]


class MedicationReview(BaseModel):
    cycle_id: int | None = None
    age_band: AgeBand = "all"
    drug_classes: list[DrugClass] = Field(min_length=1, max_length=12)
    minimum_participants: int = Field(ge=1, le=2_147_483_647)


OPTIONS = text("SELECT cycle_id, period_label FROM public.survey_cycle ORDER BY start_year, cycle_id")
SUMMARY = text("""
    SELECT * FROM pg_temp.medication_cohort_summary(:cycle, :minimum_age, :maximum_age)
    ORDER BY participants DESC NULLS LAST, drug_class
""")
BUILD_REVIEW = text(
    "CALL pg_temp.build_medication_review(CAST(:selected AS text[]), :threshold, CAST(:cohort AS jsonb))"
)


def list_survey_periods(engine, queries):
    with engine.connect() as connection, capture_sql(connection, queries):
        with connection.execute(OPTIONS) as result:
            rows = result.mappings().all()
            record_sql_result(connection, result.keys(), rows)
            return [dict(row) for row in rows]


def analyze_medication_cohort(engine, cycle_id, age_band, queries, review=None):
    min_age, max_age = AGE_BOUNDS[age_band]
    with engine.connect() as connection, capture_sql(connection, queries):
        transaction = connection.begin()
        try:
            connection.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
            connection.exec_driver_sql((SQL_DIR / "medication_cohort.sql").read_text(encoding="utf-8"))
            with connection.execute(
                SUMMARY, {"cycle": cycle_id, "minimum_age": min_age, "maximum_age": max_age}
            ) as query_result:
                records = query_result.mappings().all()
                record_sql_result(connection, query_result.keys(), records)
            cohort_size = records[0]["cohort_size"]
            rows = [
                {"drug_class": row["drug_class"], "participants": row["participants"], "entries": row["entries"]}
                for row in records if row["drug_class"] is not None
            ]
            result = {"cohort_size": cohort_size, "rows": rows}
            if review is not None:
                result["review"] = build_review(connection, rows, review)
        finally:
            transaction.rollback()
            if queries is not None:
                queries.append({"sql": "ROLLBACK", "status": "completed"})
    return result


def build_review(connection, rows, review):
    connection.exec_driver_sql((SQL_DIR / "medication_review.sql").read_text(encoding="utf-8"))
    try:
        with connection.begin_nested():
            connection.execute(
                BUILD_REVIEW,
                {
                    "selected": review.drug_classes,
                    "threshold": review.minimum_participants,
                    "cohort": json.dumps(rows),
                },
            )
    except DBAPIError as error:
        if getattr(error.orig, "pgcode", None) not in {"P2001", "P2002"}:
            raise
        return {"status": "rejected", "reason": error.orig.diag.message_primary, "rows": []}
    selected = set(review.drug_classes)
    return {"status": "accepted", "rows": [row for row in rows if row["drug_class"] in selected]}
