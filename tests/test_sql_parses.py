"""Offline check: every SQL file parses as BigQuery SQL and uses the date params.

This catches typos without a BigQuery connection. It does not prove the
queries are correct; the dry run in src/run_queries.py --dry-run validates
them against the real schema.
"""

from pathlib import Path

import pytest
import sqlglot

SQL_FILES = sorted((Path(__file__).resolve().parents[1] / "sql").glob("*.sql"))


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_parses_as_bigquery(path: Path) -> None:
    statements = sqlglot.parse(path.read_text(), read="bigquery")
    assert statements and all(s is not None for s in statements)


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_filters_on_date_params(path: Path) -> None:
    sql = path.read_text()
    assert "@start_suffix" in sql and "@end_suffix" in sql, "unbounded scan of events_*"
