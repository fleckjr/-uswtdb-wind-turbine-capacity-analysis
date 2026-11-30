"""Load the USWTDB CSV into MySQL (idempotent; re-running the same file changes nothing).

Usage:
    python scripts/load_data.py                       # loads data/raw/uswtdb.csv
    python scripts/load_data.py --csv path/to/file.csv
    python scripts/load_data.py --simulate-failure turbine_insert   # rollback demo
"""
import argparse
import json
import sys

import _bootstrap  # noqa: F401
from wtdb.config import DEFAULT_CSV
from wtdb.ingest import SimulatedFailure, ingest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=str(DEFAULT_CSV), help="path to the USWTDB CSV")
    ap.add_argument("--simulate-failure", metavar="STEP",
                    help="raise an error after STEP to demonstrate transaction rollback")
    args = ap.parse_args()
    try:
        result = ingest(args.csv, simulate_failure=args.simulate_failure)
    except SimulatedFailure as exc:
        print(f"simulated failure raised as requested: {exc}; all changes rolled back")
        sys.exit(2)
    print(json.dumps({"run_id": result.run_id, "status": result.status,
                      "seconds": result.seconds, **result.stats}, indent=2))


if __name__ == "__main__":
    main()
