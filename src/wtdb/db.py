"""Database helpers: engine creation and execution of SQL script files."""
from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from .config import database_url

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(database_url(), pool_pre_ping=True, future=True)
    return _engine


def split_sql_script(sql: str) -> list[str]:
    """Split a DDL/DML script into statements.

    Full-line ``--`` comments are dropped first; statements are separated by a
    semicolon at the end of a line. (Our scripts never put ';' at a line end
    inside string literals.)
    """
    lines = [ln for ln in sql.splitlines() if not ln.lstrip().startswith("--")]
    body = "\n".join(lines)
    return [s.strip() for s in re.split(r";\s*$", body, flags=re.M) if s.strip()]


def parse_steps(sql: str) -> list[tuple[str, str]]:
    """Parse a transform script made of ``-- @step <name>`` blocks (one statement each)."""
    steps: list[tuple[str, str]] = []
    for block in re.split(r"^--\s*@step\s+", sql, flags=re.M)[1:]:
        name, _, body = block.partition("\n")
        statements = split_sql_script(body)
        if len(statements) != 1:
            raise ValueError(f"step {name.strip()!r} must contain exactly one statement")
        steps.append((name.strip(), statements[0]))
    return steps


def run_sql_file(cursor, path: Path) -> int:
    """Execute every statement of a script file with a DBAPI cursor. Returns statement count."""
    statements = split_sql_script(Path(path).read_text(encoding="utf-8"))
    for stmt in statements:
        cursor.execute(stmt)
        if cursor.with_rows:
            cursor.fetchall()
    return len(statements)
