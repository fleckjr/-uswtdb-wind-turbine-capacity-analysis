"""Command-line access to the integrated system (prediction, history, model info, analytics).

Examples:
    python scripts/predict.py model-info
    python scripts/predict.py predict --rotor 127 --hub 89 --year 2021 --manufacturer "GE Wind" \
        --state TX --turbines 100 --lat 32.5 --lon -100.4
    python scripts/predict.py history [--manufacturer "GE Wind"] [--model GE2.8-127] [--from 2026-11-01] [--to 2026-11-30]
    python scripts/predict.py show 3
    python scripts/predict.py compare 1 2 3
    python scripts/predict.py analytics q06
"""
import argparse
import json
import sys

import pandas as pd

import _bootstrap  # noqa: F401
from wtdb.analytics import run_question
from wtdb.model_info import leaderboard, selected_model_info
from wtdb.prediction import (InputValidationError, TurbineInput, compare_predictions, get_prediction,
                             list_predictions, predict)

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("predict", help="predict rated capacity (kW) and store it")
    p.add_argument("--rotor", type=float, required=True, help="rotor diameter (m)")
    p.add_argument("--hub", type=float, required=True, help="hub height (m)")
    p.add_argument("--year", type=int, required=True, help="project online year")
    p.add_argument("--turbines", type=int, help="number of turbines in the project")
    p.add_argument("--offshore", type=int, default=0, choices=[0, 1])
    p.add_argument("--manufacturer")
    p.add_argument("--model", help="turbine model (stored; not used by the selected model)")
    p.add_argument("--state", help="USPS state code, e.g. TX")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--no-save", action="store_true", help="do not store the prediction")
    h = sub.add_parser("history", help="list stored predictions")
    h.add_argument("--manufacturer")
    h.add_argument("--model")
    h.add_argument("--from", dest="date_from", type=pd.Timestamp)
    h.add_argument("--to", dest="date_to", type=lambda s: pd.Timestamp(s).date())
    h.add_argument("--limit", type=int, default=50)
    s = sub.add_parser("show", help="show one stored prediction")
    s.add_argument("id", type=int)
    c = sub.add_parser("compare", help="compare stored predictions side by side")
    c.add_argument("ids", type=int, nargs="+")
    sub.add_parser("model-info", help="selected model and its stored metrics")
    a = sub.add_parser("analytics", help="run one SQL analytics question (q01..q08)")
    a.add_argument("qid")
    args = ap.parse_args()

    if args.cmd == "predict":
        try:
            r = predict(TurbineInput(args.rotor, args.hub, args.year, args.turbines, args.offshore,
                                     args.manufacturer, args.model, args.state, args.lat, args.lon),
                        save=not args.no_save, source="cli")
        except InputValidationError as e:
            print("invalid input:\n  - " + "\n  - ".join(e.problems))
            sys.exit(2)
        print(f"predicted rated capacity: {r.predicted_capacity_kw:,.1f} kW "
              f"(model run {r.model_run_id}, {r.model_name})")
        if r.prediction_id:
            print(f"stored as prediction #{r.prediction_id} at {r.created_at}")
        for w in r.warnings:
            print(f"  note: {w}")
    elif args.cmd == "history":
        print(list_predictions(args.manufacturer, args.model, args.date_from, args.date_to, limit=args.limit)
              .to_string(index=False))
    elif args.cmd == "show":
        row = get_prediction(args.id)
        print(json.dumps(row, indent=2, default=str) if row else f"prediction #{args.id} not found")
    elif args.cmd == "compare":
        print(compare_predictions(args.ids).to_string())
    elif args.cmd == "model-info":
        info = selected_model_info()
        print(f"selected model : {info['model_name']} ({info['algorithm']}, feature set '{info['feature_set']}')")
        print(f"model run / session : {info['model_run_id']} / {info['session_id']} (trained {info['trained_at']})")
        print(f"training data  : {info['n_train_rows']:,} turbines in {info['n_train_projects']:,} projects; "
              f"test {info['n_test_rows']:,} turbines in {info['n_test_projects']:,} projects")
        print(f"CV R²          : {info['cv_r2']:.4f} ± {info['cv_r2_sd']:.4f}  ({info['cv_folds']}-fold grouped)")
        print(f"test R² / RMSE / MAE : {info['test_r2']:.4f} / {info['test_rmse_kw']:.1f} kW / {info['test_mae_kw']:.1f} kW")
        print("permutation importance (drop in test R²):")
        print(info["permutation_importance"].to_string(index=False))
        print("\nall models in this session:")
        print(leaderboard().to_string(index=False))
    elif args.cmd == "analytics":
        r = run_question(args.qid)
        print(r.question)
        for q, df in r.parts:
            print(f"\n[{q.path.name}] {len(df)} rows")
            print(df.head(20).to_string(index=False))


if __name__ == "__main__":
    main()
