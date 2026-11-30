"""Register the shipped, already-trained model in this MySQL database (no retraining).

Usage (after init_db.py and load_data.py):
    python scripts/register_model.py                                  # imports models/session_002/registry.json
    python scripts/register_model.py --export 2                       # (maintainers) write registry for session 2
"""
import argparse
import json
from pathlib import Path

import _bootstrap  # noqa: F401
from wtdb.config import PROJECT_ROOT
from wtdb.model_registry import export_session, import_session

DEFAULT = PROJECT_ROOT / "models" / "latest_session.json"


def default_registry() -> Path:
    latest = json.loads(DEFAULT.read_text(encoding="utf-8"))
    return PROJECT_ROOT / Path(latest["manifest"]).parent / "registry.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", type=Path, help="registry.json to import (default: the latest shipped session)")
    ap.add_argument("--export", type=int, metavar="SESSION_ID", help="export a session from this database instead")
    args = ap.parse_args()
    if args.export:
        out = PROJECT_ROOT / "models" / f"session_{args.export:03d}" / "registry.json"
        doc = export_session(args.export, out)
        print(f"exported session {args.export}: {len(doc['model_runs'])} runs, "
              f"{len(doc['split_projects'])} split projects -> {out.relative_to(PROJECT_ROOT)}")
        return
    import_session(args.registry or default_registry())


if __name__ == "__main__":
    main()
