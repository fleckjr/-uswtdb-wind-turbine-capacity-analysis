"""Train and evaluate all regression models from MySQL (v_ml_training_set).

Usage:
    python scripts/train_models.py            # full grid search (several minutes)
    python scripts/train_models.py --quick    # first grid value only (smoke test)
Results are stored in MySQL (ml_training_session, ml_split_project, ml_model_run,
ml_model_metric, ml_feature_importance) and models under models/session_NNN/.
"""
import argparse
import json

import _bootstrap  # noqa: F401
from wtdb.ml import inspect_training_data, load_training_data, train_session


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="reduced grid for a fast smoke test")
    ap.add_argument("--inspect-only", action="store_true", help="only print the training-view inspection")
    args = ap.parse_args()
    info = inspect_training_data(load_training_data())
    print("training view inspection:", json.dumps(info, indent=2))
    if args.inspect_only:
        return
    train_session(quick=args.quick)


if __name__ == "__main__":
    main()
