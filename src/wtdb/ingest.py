"""Reproducible, idempotent CSV -> MySQL ingestion for the USWTDB dataset.

Pipeline (one database transaction per run, all-or-nothing):

1. Register the run in ``ingestion_run`` (committed separately so that a
   failed run is still recorded with status 'failed').
2. Stream the CSV *as text* (no type inference: "NA", "missing", "-9999"
   are preserved verbatim) and compute a SHA-256 hash per row.
3. Stage rows into ``stg_uswtdb_raw``: new case_ids are inserted, rows whose
   hash changed are updated, unchanged rows are not touched.
4. Run the SQL transformation steps in ``sql/10_transform.sql`` (cleaning,
   collision handling, dimension and fact upserts, data-quality findings).
5. Write per-column placeholder / invalid-value statistics and run totals.
6. COMMIT. Any exception -> ROLLBACK, run marked 'failed' with the error.
"""
from __future__ import annotations

import csv
import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import PROJECT_ROOT, SQL_DIR
from .db import get_engine, parse_steps

# Exact header of the published USWTDB CSV (after stripping the UTF-8 BOM).
SOURCE_COLUMNS = [
    "Geo Point", "Geo Shape", "case_id", "faa_ors", "faa_asn", "usgs_pr_id", "eia_id",
    "t_state", "t_county", "t_fips", "p_name", "p_year", "p_tnum", "p_cap", "t_manu",
    "t_model", "t_cap", "t_hh", "t_rd", "t_rsa", "t_ttlh", "t_retrofit", "t_retro_yr",
    "t_offshore", "t_conf_atr", "t_conf_loc", "t_img_date", "t_img_src", "xlong", "ylat",
]
# Staging column names (identical except the two portal-added geometry columns).
STAGING_COLUMNS = ["geo_point", "geo_shape"] + SOURCE_COLUMNS[2:]
RAW_VALUE_COLUMNS = [c for c in STAGING_COLUMNS if c != "case_id"]

MAX_RAW_LEN = 255
LOCK_NAME = "uswtdb_ingest"

# raw column -> typed column in stg_turbine_clean, for "value present but invalid" counts.
# (t_state / t_fips have dedicated rules in 10_transform.sql.)
INVALID_VALUE_MAP = {
    "p_year": "online_year", "p_cap": "project_capacity_mw", "t_cap": "rated_capacity_kw",
    "t_hh": "hub_height_m", "t_rd": "rotor_diameter_m", "t_ttlh": "total_height_m",
    "t_rsa": "swept_area_src_m2", "t_retro_yr": "retrofit_year", "t_img_date": "image_date_utc",
    "faa_ors": "faa_ors", "faa_asn": "faa_asn", "eia_id": "eia_plant_id",
    "usgs_pr_id": "usgs_pr_id", "t_manu": "manufacturer_name", "t_model": "model_name",
    "t_county": "county_name",
}
CLEANED_VALUE_CODES = ("PLACEHOLDER_-9999", "LITERAL_MISSING", "EMPTY_STRING",
                       "INVALID_SET_NULL", "STATE_NA_OFFSHORE", "STATE_UNRECOGNIZED")


class SimulatedFailure(RuntimeError):
    """Raised on purpose (--simulate-failure) to demonstrate rollback."""


@dataclass
class IngestionResult:
    run_id: int
    status: str
    stats: dict = field(default_factory=dict)
    step_rowcounts: dict = field(default_factory=dict)
    seconds: float = 0.0


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def row_hash(values: list[str]) -> str:
    return hashlib.sha256("\x1f".join(values).encode("utf-8")).hexdigest()


def read_source(path: Path):
    """Yield (line_number, values) for data rows, plus a list of unparseable lines.

    Values are kept as the exact strings in the file (csv module, no NA parsing).
    """
    good: list[tuple[int, list[str]]] = []
    bad: list[tuple[int, str]] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        if header != SOURCE_COLUMNS:
            raise ValueError(
                "CSV header does not match the expected USWTDB layout.\n"
                f"expected: {SOURCE_COLUMNS}\nfound:    {header}"
            )
        seen: set[int] = set()
        for values in reader:
            line = reader.line_num
            if len(values) != len(SOURCE_COLUMNS):
                bad.append((line, f"expected {len(SOURCE_COLUMNS)} fields, found {len(values)}"))
                continue
            cid = values[2].strip()
            if not cid.isdigit() or not (0 < int(cid) < 2**32):
                bad.append((line, f"invalid case_id {cid!r}"))
                continue
            if int(cid) in seen:
                bad.append((line, f"duplicate case_id {cid} in file"))
                continue
            if any(len(v) > MAX_RAW_LEN for v in values):
                bad.append((line, f"value longer than {MAX_RAW_LEN} characters"))
                continue
            seen.add(int(cid))
            good.append((line, values))
    return good, bad


def _placeholder_dq_sql() -> str:
    parts = []
    for col in RAW_VALUE_COLUMNS:
        parts.append(
            f"SELECT '{col}' AS column_name, 'PLACEHOLDER_-9999' AS issue_code, 'set_null' AS action, "
            f"SUM(TRIM(`{col}`) IN ('-9999','-9999.0')) AS affected_rows, "
            f"'numeric missing-value placeholder converted to NULL' AS detail FROM stg_uswtdb_raw"
        )
        parts.append(
            f"SELECT '{col}', 'LITERAL_MISSING', 'set_null', SUM(TRIM(`{col}`) = 'missing'), "
            f"'literal \"missing\" converted to NULL' FROM stg_uswtdb_raw"
        )
        parts.append(
            f"SELECT '{col}', 'EMPTY_STRING', 'set_null', SUM(TRIM(`{col}`) = ''), "
            f"'empty value converted to NULL' FROM stg_uswtdb_raw"
        )
    for raw, clean in INVALID_VALUE_MAP.items():
        parts.append(
            f"SELECT '{raw}', 'INVALID_SET_NULL', 'set_null', COUNT(*), "
            f"'value present but unparseable or out of range; set to NULL in {clean}' "
            f"FROM stg_uswtdb_raw r JOIN stg_turbine_clean c ON c.case_id = r.case_id "
            f"WHERE TRIM(r.`{raw}`) NOT IN ('', '-9999', '-9999.0', 'missing') AND c.`{clean}` IS NULL"
        )
    union = "\nUNION ALL\n".join(parts)
    return (
        "INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)\n"
        f"SELECT @run_id, x.column_name, x.issue_code, x.action, x.affected_rows, x.detail FROM (\n{union}\n) x "
        "WHERE x.affected_rows > 0"
    )


def _scalar(cur, sql: str, params=None):
    cur.execute(sql, params or ())
    row = cur.fetchone()
    return row[0] if row else None


def ingest(csv_path: Path, simulate_failure: str | None = None, chunk_size: int = 5000,
           log=print) -> IngestionResult:
    csv_path = Path(csv_path).resolve()
    t0 = time.time()
    steps = parse_steps((SQL_DIR / "10_transform.sql").read_text(encoding="utf-8"))
    step_names = {"after_staging"} | {name for name, _ in steps}
    if simulate_failure and simulate_failure not in step_names:
        raise ValueError(f"unknown step {simulate_failure!r}; choose from {sorted(step_names)}")

    sha = file_sha256(csv_path)
    try:
        source_label = str(csv_path.relative_to(PROJECT_ROOT))
    except ValueError:
        source_label = str(csv_path)
    engine = get_engine()

    # --- 1. register the run (own committed transaction) -------------------
    with engine.begin() as c:
        run_id = c.exec_driver_sql(
            "INSERT INTO ingestion_run (source_file, source_sha256) VALUES (%s, %s)",
            (source_label, sha),
        ).lastrowid
    log(f"[run {run_id}] source={source_label} sha256={sha[:12]}…")

    raw = engine.raw_connection()          # DBAPI connection, autocommit off
    cur = raw.cursor()
    stats: dict = {}
    rowcounts: dict = {}
    try:
        if _scalar(cur, "SELECT GET_LOCK(%s, 0)", (LOCK_NAME,)) != 1:
            raise RuntimeError("another ingestion is running (advisory lock held)")
        cur.execute("SET @run_id = %s", (run_id,))
        cur.execute("START TRANSACTION")

        # --- 2. read the CSV ---------------------------------------------------
        good, bad = read_source(csv_path)
        stats["rows_read"] = len(good) + len(bad)
        stats["rows_unparseable"] = len(bad)
        log(f"[run {run_id}] read {stats['rows_read']:,} data rows ({len(bad)} unparseable)")

        # --- 3. stage (insert new, update changed, skip unchanged) ------------
        cur.execute("SELECT case_id, row_hash FROM stg_uswtdb_raw")
        existing = dict(cur.fetchall())
        new_rows, changed_rows = [], []
        file_ids = set()
        for line, values in good:
            cid = int(values[2].strip())
            file_ids.add(cid)
            h = row_hash(values)
            staged_values = [cid] + values[:2] + values[3:]   # case_id first, then raw text
            if cid not in existing:
                new_rows.append(staged_values + [line, h, run_id, run_id])
            elif existing[cid] != h:
                changed_rows.append(values[:2] + values[3:] + [line, h, run_id, cid])
        stats["rows_staged_new"] = len(new_rows)
        stats["rows_staged_changed"] = len(changed_rows)
        stats["rows_staged_unchanged"] = len(good) - len(new_rows) - len(changed_rows)
        stats["rows_missing_from_source"] = len(set(existing) - file_ids)

        cols = ["case_id"] + RAW_VALUE_COLUMNS + ["source_line", "row_hash", "first_run_id",
                                                  "last_changed_run_id"]
        insert_sql = (f"INSERT INTO stg_uswtdb_raw ({', '.join(f'`{c}`' for c in cols)}) "
                      f"VALUES ({', '.join(['%s'] * len(cols))})")
        update_sql = ("UPDATE stg_uswtdb_raw SET "
                      + ", ".join(f"`{c}` = %s" for c in RAW_VALUE_COLUMNS)
                      + ", source_line = %s, row_hash = %s, last_changed_run_id = %s WHERE case_id = %s")
        for i in range(0, len(new_rows), chunk_size):
            cur.executemany(insert_sql, new_rows[i:i + chunk_size])
        for i in range(0, len(changed_rows), chunk_size):
            cur.executemany(update_sql, changed_rows[i:i + chunk_size])
        log(f"[run {run_id}] staged: {stats['rows_staged_new']:,} new, "
            f"{stats['rows_staged_changed']:,} changed, {stats['rows_staged_unchanged']:,} unchanged")
        if simulate_failure == "after_staging":
            raise SimulatedFailure("simulated failure after staging")

        # --- 4. SQL transformation steps --------------------------------------
        for name, stmt in steps:
            cur.execute(stmt)
            rowcounts[name] = cur.rowcount
            if simulate_failure == name:
                raise SimulatedFailure(f"simulated failure after step {name}")
        log(f"[run {run_id}] transform steps done: "
            f"{rowcounts['turbine_insert']:,} turbines inserted, {rowcounts['turbine_update']:,} updated")

        # --- 5. per-column statistics and run totals --------------------------
        cur.execute(_placeholder_dq_sql())
        if bad:
            sample = "; ".join(f"line {ln}: {why}" for ln, why in bad[:5])
            cur.execute(
                "INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail) "
                "VALUES (%s, '*', 'ROW_UNPARSEABLE', 'rejected', %s, %s)",
                (run_id, len(bad), sample[:255]),
            )
        stats["rows_rejected"] = _scalar(
            cur, "SELECT COUNT(*) FROM stg_turbine_clean WHERE reject_reason IS NOT NULL")
        placeholders = ", ".join(["%s"] * len(CLEANED_VALUE_CODES))
        stats["values_cleaned"] = int(_scalar(
            cur, f"SELECT IFNULL(SUM(affected_rows), 0) FROM data_quality_log "
                 f"WHERE run_id = %s AND issue_code IN ({placeholders})",
            (run_id, *CLEANED_VALUE_CODES)))
        stats.update(
            counties_inserted=rowcounts["county_insert"],
            manufacturers_inserted=rowcounts["manufacturer_insert"],
            models_inserted=rowcounts["model_insert"],
            projects_inserted=rowcounts["project_insert"],
            turbines_inserted=rowcounts["turbine_insert"],
            turbines_updated=rowcounts["turbine_update"],
        )
        cur.execute(
            "UPDATE ingestion_run SET status = 'success', finished_at = CURRENT_TIMESTAMP(3), "
            + ", ".join(f"{k} = %s" for k in stats) + " WHERE run_id = %s",
            (*stats.values(), run_id),
        )
        raw.commit()
        status = "success"
        log(f"[run {run_id}] COMMIT ok")
    except Exception as exc:
        raw.rollback()
        log(f"[run {run_id}] ERROR: {exc!r} -> ROLLBACK")
        with engine.begin() as c:
            c.exec_driver_sql(
                "UPDATE ingestion_run SET status = 'failed', finished_at = CURRENT_TIMESTAMP(3), "
                "error_message = %s WHERE run_id = %s",
                (f"{type(exc).__name__}: {exc}"[:65000], run_id),
            )
        raise
    finally:
        try:
            cur.execute("DO RELEASE_LOCK(%s)", (LOCK_NAME,))
        finally:
            cur.close()
            raw.close()

    return IngestionResult(run_id, status, stats, rowcounts, round(time.time() - t0, 1))
