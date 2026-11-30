"""Read-only audit helpers: table fingerprints, row counts and project-key checks."""
from __future__ import annotations

import hashlib
from decimal import Decimal

CORE_TABLES = ["state", "county", "manufacturer", "turbine_model", "project", "turbine"]
STAGING_TABLES = ["stg_uswtdb_raw", "stg_turbine_clean"]
AUDIT_TABLES = ["ingestion_run", "data_quality_log"]
ML_TABLES = ["ml_training_session", "ml_split_project", "ml_model_run", "ml_model_metric", "ml_feature_importance", "prediction"]
ALL_TABLES = AUDIT_TABLES + STAGING_TABLES + CORE_TABLES + ML_TABLES


def table_columns(cur, table: str) -> list[str]:
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = %s ORDER BY ordinal_position",
        (table,),
    )
    return [r[0] for r in cur.fetchall()]


def primary_key(cur, table: str) -> list[str]:
    cur.execute(
        "SELECT column_name FROM information_schema.key_column_usage "
        "WHERE table_schema = DATABASE() AND table_name = %s AND constraint_name = 'PRIMARY' "
        "ORDER BY ordinal_position",
        (table,),
    )
    return [r[0] for r in cur.fetchall()]


def fingerprint(cur, table: str, exclude: tuple[str, ...] = ()) -> tuple[int, str]:
    """(row count, SHA-256 over every row's full content ordered by primary key).

    Two equal fingerprints mean the table content is identical (NULL-aware,
    via JSON_ARRAY). Columns in ``exclude`` (e.g. lineage run ids) are ignored.
    """
    cols = [c for c in table_columns(cur, table) if c not in exclude]
    pk = ", ".join(f"`{c}`" for c in primary_key(cur, table))
    cur.execute("SET SESSION group_concat_max_len = 1073741824")
    cur.execute(
        f"SELECT COUNT(*), IFNULL(SHA2(GROUP_CONCAT(SHA2(JSON_ARRAY({', '.join(f'`{c}`' for c in cols)}), 256) "
        f"ORDER BY {pk} SEPARATOR ''), 256), 'empty') FROM `{table}`"
    )
    n, h = cur.fetchone()
    return int(n), h


def fingerprints(cur, tables=CORE_TABLES + STAGING_TABLES, exclude=()) -> dict[str, tuple[int, str]]:
    return {t: fingerprint(cur, t, exclude) for t in tables}


def row_counts(cur, tables=ALL_TABLES) -> dict[str, int]:
    out = {}
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM `{t}`")
        out[t] = cur.fetchone()[0]
    return out


def mysql_char(value) -> str:
    """Python rendering identical to MySQL CAST(<SMALLINT|DECIMAL(8,3)> AS CHAR)."""
    if isinstance(value, Decimal):
        return format(value.quantize(Decimal("0.001")), "f")
    return str(value)


def python_project_key(name, year, tnum, cap, disamb) -> str:
    """Independent re-implementation of project.project_key (see 01_schema.sql)."""
    parts = [name,
             "<NULL>" if year is None else mysql_char(year),
             mysql_char(tnum),
             "<NULL>" if cap is None else mysql_char(cap),
             disamb]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
