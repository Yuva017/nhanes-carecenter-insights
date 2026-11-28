"""Print the row counts for all CareCenter tables."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import get_engine, survey_record_counts


def main() -> None:
    engine = get_engine()
    total = 0
    with engine.connect() as connection:
        for table, row_count in survey_record_counts(connection):
            total += row_count
            print(f"{table:24s} {row_count:>8d}")
    print("-" * 33)
    print(f"{'TOTAL':24s} {total:>8d}")


if __name__ == "__main__":
    main()
