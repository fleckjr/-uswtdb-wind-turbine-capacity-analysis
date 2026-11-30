"""End-to-end verification of the ingestion pipeline against the real dataset.

Checks
  1. Raw dataset preserved: CSV file unchanged, staging byte-identical to the CSV.
  2. Deterministic project_key: Python re-implementation == MySQL generated column;
     NULL-safe UNIQUE enforcement; text normalization rules.
  3. County FIPS validation: bad / mismatched FIPS never drops a turbine.
  4. Idempotency: loading the same CSV again changes nothing (content fingerprints).
  5. Rollback: a failure mid-ingestion leaves the database exactly as before;
     a real change is detected, applied, and reverted cleanly.
  6. Clean rebuild reproduces identical surrogate keys.

Usage:  python scripts/check_pipeline.py [--rebuild]
        --rebuild also runs check 6, which DROPS ALL TABLES (including ML results
        and prediction history) and reloads the data.
Writes reports/pipeline_checks.md. Requires a database already loaded once.
"""
import argparse
import csv
import json
import tempfile
from pathlib import Path

import _bootstrap  # noqa: F401
from wtdb.audit import CORE_TABLES, STAGING_TABLES, fingerprints, python_project_key, row_counts
from wtdb.config import DEFAULT_CSV, REPORTS_DIR, SQL_DIR
from wtdb.db import get_engine, parse_steps
from wtdb.ingest import SimulatedFailure, file_sha256, ingest, read_source, row_hash

LINEAGE = ("source_line", "first_run_id", "last_changed_run_id")
results: list[tuple[str, bool, str]] = []
log_lines: list[str] = []


def say(msg=""):
    print(msg)
    log_lines.append(msg)


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    say(f"[{'PASS' if ok else 'FAIL'}] {name} {('- ' + detail) if detail else ''}")


def quiet(*_a, **_k):
    pass


def conn():
    raw = get_engine().raw_connection()
    return raw, raw.cursor()


def fp_all(cur):
    return fingerprints(cur, CORE_TABLES + STAGING_TABLES, exclude=LINEAGE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true",
                    help="also run check 6: drop ALL tables (incl. ML results) and reload to compare IDs")
    args = ap.parse_args()
    csv_path = DEFAULT_CSV
    raw, cur = conn()

    # ------------------------------------------------------------------ 1
    say("## 1. Raw dataset preservation")
    sha_before = file_sha256(csv_path)
    good, bad = read_source(csv_path)
    cur.execute("SELECT * FROM stg_uswtdb_raw ORDER BY case_id")
    cols = [d[0] for d in cur.description]
    staged = {r[0]: r for r in cur.fetchall()}
    mismatches = 0
    for _line, values in good:
        r = staged.get(int(values[2]))
        stg_vals = list(r[1:30]) if r else None
        if stg_vals != values[:2] + values[3:] or r[cols.index("row_hash")] != row_hash(values):
            mismatches += 1
    check("every CSV row staged verbatim (all 30 values + hash)", mismatches == 0 and len(staged) == len(good),
          f"{len(good):,} CSV rows, {len(staged):,} staged, {mismatches} mismatches")

    # ------------------------------------------------------------------ 2
    say("\n## 2. Deterministic project_key")
    cur.execute("SELECT project_name, online_year, turbine_count, project_capacity_mw, key_disambiguator, project_key FROM project")
    rows = cur.fetchall()
    diff = sum(python_project_key(*r[:5]) != r[5] for r in rows)
    check("Python re-implementation of project_key equals MySQL generated value", diff == 0,
          f"{len(rows):,} projects, {diff} differences")
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT project_key) FROM project")
    n, d = cur.fetchone()
    check("project_key unique", n == d, f"{n} rows / {d} distinct")

    # NULL-safe uniqueness: a plain UNIQUE would accept this duplicate, project_key rejects it
    cur.execute("SELECT project_name, turbine_count, key_disambiguator FROM project "
                "WHERE online_year IS NULL AND project_capacity_mw IS NULL LIMIT 1")
    name, tnum, dis = cur.fetchone()
    try:
        cur.execute("START TRANSACTION")
        cur.execute("INSERT INTO project (project_name, online_year, turbine_count, project_capacity_mw, key_disambiguator) "
                    "VALUES (%s, NULL, %s, NULL, %s)", (name, tnum, dis))
        dup_blocked = False
    except Exception as exc:  # expect 1062 duplicate entry
        dup_blocked = "1062" in str(exc)
    raw.rollback()
    check("duplicate project with NULL year/capacity rejected by UNIQUE(project_key)", dup_blocked,
          f"tried to re-insert ({name!r}, NULL, {tnum}, NULL)")

    cur.execute("SELECT CAST(CAST(24 AS DECIMAL(8,3)) AS CHAR), CAST(ROUND(CAST('83.16' AS DOUBLE),3) AS DECIMAL(8,3))")
    s24, s83 = cur.fetchone()
    check("DECIMAL(8,3) renders with fixed scale ('24.000') so equal numbers hash equally",
          str(s24) == "24.000" and str(s83) == "83.160", f"{s24!r}, {s83!r}")
    cur.execute("SELECT REGEXP_REPLACE(TRIM('  Foo \t  Wind   Farm  '), '[[:space:]]+', ' ')")
    norm = cur.fetchone()[0]
    check("text normalization: trim + collapse internal whitespace", norm == "Foo Wind Farm", repr(norm))
    cur.execute("SELECT 'Abc' = 'abc' COLLATE utf8mb4_bin, "
                "(SELECT COLLATION_NAME FROM information_schema.columns WHERE table_schema = DATABASE() "
                " AND table_name = 'project' AND column_name = 'project_name')")
    eq, coll = cur.fetchone()
    check("key text compared byte-wise (utf8mb4_bin), consistent with SHA2 hash", eq == 0 and coll == "utf8mb4_bin", coll)

    # ------------------------------------------------------------------ 3
    say("\n## 3. County FIPS validation (executed in a transaction that is rolled back)")
    steps = dict(parse_steps((SQL_DIR / "10_transform.sql").read_text(encoding="utf-8")))
    cur.execute("SELECT case_id FROM stg_uswtdb_raw WHERE t_state = 'TX' ORDER BY case_id LIMIT 4")
    ids = [r[0] for r in cur.fetchall()]
    cur.execute("START TRANSACTION")
    cur.execute("UPDATE stg_uswtdb_raw SET t_fips = '35001' WHERE case_id = %s", (ids[0],))   # NM FIPS on TX row
    cur.execute("UPDATE stg_uswtdb_raw SET t_fips = 'ABC12' WHERE case_id = %s", (ids[1],))   # not numeric
    cur.execute("UPDATE stg_uswtdb_raw SET t_fips = '-9999' WHERE case_id = %s", (ids[2],))   # placeholder
    cur.execute("UPDATE stg_uswtdb_raw SET t_fips = '48999', t_county = 'missing' WHERE case_id = %s", (ids[3],))  # unknown county, no name
    for s in ("clean_reset", "clean_build", "collision_split", "county_insert", "county_unresolved"):
        cur.execute(steps[s])
    cur.execute(f"SELECT case_id, county_fips, reject_reason FROM stg_turbine_clean WHERE case_id IN ({','.join(['%s']*4)})", ids)
    got = cur.fetchall()
    raw.rollback()
    kept = len(got) == 4 and all(r[1] is None and r[2] is None for r in got)
    check("invalid / mismatched / missing / unknown FIPS -> county NULL, turbine kept (not rejected)", kept,
          json.dumps([[r[0], r[1], r[2]] for r in got]))
    cur.execute("SELECT COUNT(*) FROM county c JOIN state s USING (state_code) WHERE LEFT(c.county_fips,2) <> s.state_fips")
    check("all stored county FIPS prefixes match their state FIPS", cur.fetchone()[0] == 0)
    cur.execute("SELECT (SELECT COUNT(*) FROM stg_uswtdb_raw WHERE validation_status='valid'), (SELECT COUNT(*) FROM turbine)")
    v, t = cur.fetchone()
    check("every valid staged row present in turbine", v == t, f"{v:,} valid staged, {t:,} turbines")

    # ------------------------------------------------------------------ 4
    say("\n## 4. Idempotency: load the identical CSV again")
    before = fp_all(cur)
    counts_before = row_counts(cur, CORE_TABLES + STAGING_TABLES)
    raw.commit()
    res = ingest(csv_path, log=quiet)
    raw.commit()
    after = fp_all(cur)
    counts_after = row_counts(cur, CORE_TABLES + STAGING_TABLES)
    s = res.stats
    say("second-load statistics: " + json.dumps({k: s[k] for k in (
        "rows_read", "rows_staged_new", "rows_staged_changed", "rows_staged_unchanged",
        "projects_inserted", "turbines_inserted", "turbines_updated", "rows_rejected")}))
    check("second load inserted/changed nothing",
          s["rows_staged_new"] == s["rows_staged_changed"] == s["projects_inserted"] ==
          s["turbines_inserted"] == s["turbines_updated"] == s["counties_inserted"] ==
          s["manufacturers_inserted"] == s["models_inserted"] == 0, f"run {res.run_id}")
    check("row counts identical before/after", counts_before == counts_after,
          ", ".join(f"{k}={v:,}" for k, v in counts_after.items()))
    check("content fingerprints identical before/after (core + staging, all columns)",
          before == after, "; ".join(f"{k}:{v[1][:10]}" for k, v in after.items()))
    cur.execute("""SELECT COUNT(*) FROM (SELECT 1 FROM project GROUP BY project_name, IFNULL(online_year,-1),
                   turbine_count, IFNULL(project_capacity_mw,-1), key_disambiguator HAVING COUNT(*)>1) x""")
    check("no duplicate projects", cur.fetchone()[0] == 0)

    # ------------------------------------------------------------------ 5
    say("\n## 5. Transaction rollback and change detection")
    with tempfile.TemporaryDirectory() as tmp:
        modified = Path(tmp) / "uswtdb_modified.csv"
        with open(csv_path, encoding="utf-8-sig", newline="") as src, \
             open(modified, "w", encoding="utf-8", newline="") as dst:
            rd, wr = csv.reader(src), csv.writer(dst, quoting=csv.QUOTE_MINIMAL)
            wr.writerow(next(rd))
            changed = 0
            for row in rd:
                if changed < 3 and row[17] not in ("-9999", "-9999.0"):   # t_hh column
                    row[17] = f"{float(row[17]) + 1:.1f}"
                    changed += 1
                wr.writerow(row)
        base = fp_all(cur)
        cur.execute("SELECT COUNT(*) FROM ingestion_run")
        runs_before = cur.fetchone()[0]
        raw.commit()
        try:
            ingest(modified, simulate_failure="turbine_update", log=quiet)
            failed = False
        except SimulatedFailure:
            failed = True
        cur.execute("SELECT status, error_message FROM ingestion_run ORDER BY run_id DESC LIMIT 1")
        st, err = cur.fetchone()
        raw.commit()
        after_fail = fp_all(cur)
        check("simulated failure after turbine_update raised and run recorded as failed",
              failed and st == "failed", f"status={st}, error={err}")
        check("database content identical to before the failed run (full rollback)", after_fail == base)
        cur.execute("SELECT COUNT(*) FROM data_quality_log WHERE run_id = (SELECT MAX(run_id) FROM ingestion_run)")
        check("failed run left no data-quality rows", cur.fetchone()[0] == 0)

        res_mod = ingest(modified, log=quiet)
        check("modified file: exactly 3 staged rows changed and 3 turbines updated",
              res_mod.stats["rows_staged_changed"] == 3 and res_mod.stats["turbines_updated"] == 3,
              json.dumps({k: res_mod.stats[k] for k in ("rows_staged_changed", "turbines_updated", "turbines_inserted")}))
        res_back = ingest(csv_path, log=quiet)
        raw.commit()
        restored = fp_all(cur)
        check("reloading the original file reverts exactly those 3 rows",
              res_back.stats["turbines_updated"] == 3 and restored == base)
        cur.execute("SELECT COUNT(*) FROM ingestion_run")
        check("every attempt (incl. failed) is recorded in ingestion_run", cur.fetchone()[0] == runs_before + 3)

    # ------------------------------------------------------------------ 6
    if args.rebuild:
        say("\n## 6. Clean rebuild reproduces identical surrogate keys")
        cur.execute("SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', project_id, project_key) ORDER BY project_id), 256), "
                    "(SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', model_id, model_key) ORDER BY model_id), 256) FROM turbine_model), "
                    "(SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', manufacturer_id, manufacturer_name) ORDER BY manufacturer_id), 256) FROM manufacturer) "
                    "FROM project")
        ids_before = cur.fetchone()
        core_before = fingerprints(cur, CORE_TABLES)
        cur.close()
        raw.close()
        import subprocess, sys
        here = Path(__file__).resolve().parent
        subprocess.run([sys.executable, str(here / "init_db.py"), "--reset", "--yes"], check=True, capture_output=True)
        ingest(csv_path, log=quiet)
        raw, cur = conn()
        cur.execute("SET SESSION group_concat_max_len = 1073741824")
        cur.execute("SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', project_id, project_key) ORDER BY project_id), 256), "
                    "(SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', model_id, model_key) ORDER BY model_id), 256) FROM turbine_model), "
                    "(SELECT SHA2(GROUP_CONCAT(CONCAT_WS(':', manufacturer_id, manufacturer_name) ORDER BY manufacturer_id), 256) FROM manufacturer) "
                    "FROM project")
        ids_after = cur.fetchone()
        check("drop + reload assigns identical project_id / model_id / manufacturer_id", ids_before == ids_after)
        check("drop + reload produces identical core table content", fingerprints(cur, CORE_TABLES) == core_before)

    check("source CSV unchanged on disk after all checks", file_sha256(csv_path) == sha_before, sha_before[:16])

    passed = sum(ok for _, ok, _ in results)
    say(f"\n{passed}/{len(results)} checks passed")
    REPORTS_DIR.mkdir(exist_ok=True)
    table = ["| # | Check | Result | Detail |", "|---|---|---|---|"]
    for i, (n, ok, d) in enumerate(results, 1):
        table.append(f"| {i} | {n} | {'PASS' if ok else '**FAIL**'} | {d.replace('|', '/')} |")
    (REPORTS_DIR / "pipeline_checks.md").write_text(
        "# Pipeline Verification\n\n_Generated by `scripts/check_pipeline.py` against the real dataset._\n\n"
        + "\n".join(table) + f"\n\n**{passed}/{len(results)} checks passed.**\n\n## Log\n\n```\n"
        + "\n".join(log_lines) + "\n```\n", encoding="utf-8")
    cur.close()
    raw.close()
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
