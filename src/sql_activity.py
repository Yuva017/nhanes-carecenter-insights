"""Capture SQL issued for one dashboard request on its own connection."""

from collections.abc import Mapping
from contextlib import contextmanager
import json
from math import isfinite

from sqlalchemy import event

RESULT_PREVIEW_ROWS = 10
_TRACE_KEY = "carecenter_sql_activity"


def _preview_value(value):
    if value is None or isinstance(value, (int, bool)):
        return value
    if isinstance(value, float) and isfinite(value):
        return value
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    else:
        value = str(value)
    return f"{value[:1200]}…" if len(value) > 1200 else value


def record_sql_result(connection, columns, rows, *, row_count=None, truncated=False, notices=()):
    queries = connection.info.get(_TRACE_KEY)
    if not queries:
        return
    columns = list(columns)
    if row_count is None and not truncated:
        row_count = len(rows)
    preview = []
    for row in rows[:RESULT_PREVIEW_ROWS]:
        values = (row[column] for column in columns) if isinstance(row, Mapping) else row
        preview.append([_preview_value(value) for value in values])
    queries[-1]["result"] = {
        "columns": columns,
        "rows": preview,
        "row_count": row_count,
        "truncated": truncated or len(rows) > len(preview) or (row_count is not None and row_count > len(preview)),
        "notices": list(notices),
    }


@contextmanager
def capture_sql(connection, queries):
    """Record SQL text and completion without logging parameter values."""
    if queries is None:
        yield
        return

    def before_execute(*, statement, **_):
        queries.append({"sql": statement.strip(), "status": "failed"})

    def after_execute(*, cursor, **_):
        entry = queries[-1]
        entry["status"] = "completed"
        if cursor.description is None and getattr(cursor, "statusmessage", None):
            entry["command_tag"] = cursor.statusmessage

    event.listen(connection, "before_cursor_execute", before_execute, named=True)
    event.listen(connection, "after_cursor_execute", after_execute, named=True)
    info = connection.info
    info[_TRACE_KEY] = queries
    try:
        yield
    finally:
        info.pop(_TRACE_KEY, None)
        event.remove(connection, "before_cursor_execute", before_execute)
        event.remove(connection, "after_cursor_execute", after_execute)
