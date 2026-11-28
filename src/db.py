"""Database engine and helpers."""

from pathlib import Path

from sqlalchemy import create_engine

from .config import load_config

SURVEY_TABLES = (
    "survey_cycle", "participant", "demographic_profile", "mortality_profile",
    "questionnaire_profile", "occupation_profile", "physiological_profile",
    "dietary_entry", "drug_reference", "medication_entry", "chemical_analyte",
    "chemical_result", "chemical_comment", "survey_weight",
)


def get_engine():
    cfg = load_config()
    return create_engine(cfg["database_url"], pool_size=cfg["database"].get("pool_size", 5))


def survey_record_counts(connection):
    counts = "\nUNION ALL\n".join(
        f"SELECT {position} AS position, '{table}' AS relation, COUNT(*) AS rows FROM public.{table}"
        for position, table in enumerate(SURVEY_TABLES)
    )
    return connection.exec_driver_sql(
        f"SELECT relation, rows FROM ({counts}) AS counts ORDER BY position"
    ).all()


def run_sql_file(engine, path) -> None:
    sql = Path(path).read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)
