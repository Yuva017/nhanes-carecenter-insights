"""Serve the CareCenter dashboard and database checks."""

from functools import lru_cache
import json
import logging

from fastapi import FastAPI, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .analytics.export import ANALYTICS, PROJECT_ROOT, load_query
from .dashboard_validation import ValidationExercise, run_dashboard_validation
from .database_operations import Scenario, run_medication_operation
from .db import get_engine
from .medication_cohort import AgeBand, MedicationReview, analyze_medication_cohort, list_survey_periods
from .project_validation import MedicationRollback, MedicationRollbackInputError, ParticipantDemoConflict, list_rollback_options
from .sql_activity import RESULT_PREVIEW_ROWS, capture_sql, record_sql_result

logger = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "no-store"}
app = FastAPI(title="CareCenter Insights")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://yuva017.github.io"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@lru_cache(maxsize=1)
def engine():
    return get_engine()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/charts/{dataset}", response_class=Response)
@app.get("/data/{dataset}.json", response_class=Response, include_in_schema=False)
def dashboard_data(dataset: str, include_sql: bool = False):
    query_file = ANALYTICS.get(dataset)
    if query_file is None:
        raise HTTPException(status_code=404, detail="Chart dataset not found")
    queries = [] if include_sql else None
    try:
        query = text(load_query(query_file))
        with engine().connect() as connection, capture_sql(connection, queries):
            rows = pd.read_sql_query(query, connection)
            if include_sql:
                preview = json.loads(rows.head(RESULT_PREVIEW_ROWS).to_json(orient="values"))
                record_sql_result(connection, rows.columns, preview, row_count=len(rows))
    except (KeyError, OSError, SQLAlchemyError) as error:
        logger.warning("Could not load chart %s (%s)", dataset, type(error).__name__)
        return unavailable("Chart data is unavailable", queries)
    rows_json = rows.to_json(orient="records")
    headers = {**NO_STORE, "X-CareCenter-Data-Source": "PostgreSQL"}
    if include_sql:
        return JSONResponse({"rows": json.loads(rows_json), "queries": queries}, headers=headers)
    return Response(rows_json, media_type="application/json", headers=headers)


def result_response(body, queries, *, status_code: int = 200):
    if queries is not None:
        body["queries"] = queries
    return JSONResponse(body, status_code=status_code, headers=NO_STORE)


def unavailable(message: str, queries):
    return result_response({"detail": message}, queries, status_code=503)


@app.post("/api/operations/medications/{scenario}")
def medication_operation(scenario: Scenario, include_sql: bool = False):
    queries = [] if include_sql else None
    try:
        result = run_medication_operation(engine(), scenario, queries)
    except (KeyError, OSError, SQLAlchemyError, RuntimeError) as error:
        logger.warning("Could not run medication operation %s (%s)", scenario, type(error).__name__)
        return unavailable("Database operations are unavailable", queries)
    return result_response(result, queries)


@app.get("/api/medication-cohort/options")
def medication_cohort_options(include_sql: bool = False):
    queries = [] if include_sql else None
    try:
        result = {"periods": list_survey_periods(engine(), queries)}
    except (KeyError, OSError, SQLAlchemyError) as error:
        logger.warning("Medication cohort options unavailable (%s)", type(error).__name__)
        return unavailable("Survey periods are unavailable", queries)
    return result_response(result, queries)


@app.get("/api/medication-cohort")
def medication_cohort(cycle_id: int | None = None, age_band: AgeBand = "all", include_sql: bool = False):
    return cohort_response(cycle_id, age_band, include_sql)


@app.post("/api/medication-cohort/review")
def medication_cohort_review(review: MedicationReview, include_sql: bool = False):
    return cohort_response(review.cycle_id, review.age_band, include_sql, review)


def cohort_response(cycle_id, age_band, include_sql, review=None):
    queries = [] if include_sql else None
    try:
        result = analyze_medication_cohort(engine(), cycle_id, age_band, queries, review)
    except (KeyError, OSError, SQLAlchemyError) as error:
        logger.warning("Medication cohort unavailable (%s)", type(error).__name__)
        return unavailable("Medication cohort data is unavailable", queries)
    return result_response(result, queries)


@app.get("/api/validation/medication-rollback/options")
def rollback_options(include_sql: bool = False):
    queries = [] if include_sql else None
    try:
        result = list_rollback_options(engine(), queries)
    except (KeyError, OSError, SQLAlchemyError) as error:
        logger.warning("Medication rollback options unavailable (%s)", type(error).__name__)
        return unavailable("Survey periods and drug codes are unavailable.", queries)
    return result_response(result, queries)


@app.post("/api/validation/{exercise}")
def dashboard_validation(exercise: ValidationExercise, include_sql: bool = False, rollback: MedicationRollback | None = None):
    queries = [] if include_sql else None
    if rollback is not None and exercise not in {"project-transaction", "transactions"}:
        return result_response({"detail": "These inputs apply to the medication rollback exercise."}, queries, status_code=422)
    try:
        result = run_dashboard_validation(engine(), exercise, queries, rollback)
    except ParticipantDemoConflict as error:
        return result_response({"detail": str(error)}, queries, status_code=409)
    except MedicationRollbackInputError as error:
        return result_response({"detail": str(error)}, queries, status_code=422)
    except (KeyError, OSError, SQLAlchemyError, RuntimeError) as error:
        logger.warning("Validation exercise %s unavailable (%s)", exercise, type(error).__name__)
        return unavailable("The validation exercise could not finish. Check SQL activity and try again.", queries)
    return result_response(jsonable_encoder(result), queries)


class DashboardFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", DashboardFiles(directory=PROJECT_ROOT / "public", html=True), name="dashboard")
