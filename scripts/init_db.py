"""Create (or upgrade) all tables, constraints, indexes, reference data and views.

Usage:
    python scripts/init_db.py            # idempotent: safe to run repeatedly
    python scripts/init_db.py --reset    # DROP everything first (asks for confirmation)
"""
import argparse

import _bootstrap  # noqa: F401
from wtdb.config import SQL_DIR
from wtdb.db import get_engine, run_sql_file

VIEWS = ["v_model_leaderboard", "v_capacity_by_year", "v_ml_training_set",
         "v_project_summary", "v_turbine_detail"]
# children before parents so foreign keys never block a drop
TABLES = ["prediction", "ml_feature_importance", "ml_model_metric", "ml_model_run",
          "ml_split_project", "ml_training_session",
          "turbine", "project", "turbine_model", "manufacturer", "county", "state",
          "stg_turbine_clean", "stg_uswtdb_raw", "data_quality_log", "ingestion_run"]
SCRIPTS = ["01_schema.sql", "02_seed_reference.sql", "03_views.sql"]


def migrate_ml_tables(cur):
    """Phase 5 moved split details from ml_model_run into ml_training_session.

    If an older ml_model_run (without session_id) exists and the ML tables are
    still EMPTY, drop them so 01_schema.sql recreates them. Never drops data.
    """
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
                "AND table_name = 'ml_model_run' AND column_name = 'session_id'")
    has_session = cur.fetchone()[0] == 1
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() "
                "AND table_name = 'ml_model_run'")
    if cur.fetchone()[0] == 0 or has_session:
        return
    old = ["prediction", "ml_feature_importance", "ml_model_metric", "ml_model_run"]
    total = 0
    for t in old:
        cur.execute(f"SELECT COUNT(*) FROM `{t}`")
        total += cur.fetchone()[0]
    if total:
        raise SystemExit("ml tables use the pre-Phase-5 layout and contain data; migrate manually or use --reset")
    cur.execute("DROP VIEW IF EXISTS v_model_leaderboard")
    for t in old:
        cur.execute(f"DROP TABLE IF EXISTS `{t}`")
    print("migrated: recreated empty ML tables with the Phase 5 layout")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="drop all project tables and views first")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation with --reset")
    args = ap.parse_args()

    raw = get_engine().raw_connection()
    cur = raw.cursor()
    try:
        if args.reset:
            if not args.yes and input("Drop ALL project tables and data? type 'yes': ").strip() != "yes":
                print("aborted")
                return
            for v in VIEWS:
                cur.execute(f"DROP VIEW IF EXISTS `{v}`")
            for t in TABLES:
                cur.execute(f"DROP TABLE IF EXISTS `{t}`")
            print(f"dropped {len(VIEWS)} views and {len(TABLES)} tables")
        migrate_ml_tables(cur)
        for name in SCRIPTS:
            n = run_sql_file(cur, SQL_DIR / name)
            raw.commit()
            print(f"applied sql/{name} ({n} statements)")
        cur.execute("SELECT table_type, COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema = DATABASE() GROUP BY table_type")
        print("schema objects:", dict(cur.fetchall()))
    finally:
        cur.close()
        raw.close()


if __name__ == "__main__":
    main()
