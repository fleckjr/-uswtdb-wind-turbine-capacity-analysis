"""Automated tests for the Phase 5 ML pipeline (run after scripts/train_models.py).

Verifies, for the latest successful training session:
  1. no project appears in both train and test (DB split table + recomputation),
  2. no prohibited leakage features (view, stored feature lists, guard function),
  3. metrics are calculated correctly (own formula vs scikit-learn; stored test
     metrics reproduced from the saved models on the DB-reconstructed test set),
  4. models can be saved and reloaded (SHA-256 matches, round-trip predictions identical),
  5. predictions are valid finite numbers (test set + edge-case inputs),
  6. results are persisted correctly in MySQL.

Usage:  python scripts/test_ml.py      -> writes reports/ml_tests.md, exit code 0 if all pass
"""
import hashlib
import json
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sqlalchemy import text

import _bootstrap  # noqa: F401
from wtdb.config import PROJECT_ROOT, REPORTS_DIR
from wtdb.db import get_engine
from wtdb.ml import (FEATURE_SETS, GROUP, data_sha256, PROHIBITED_FEATURES, TARGET, build_pipeline, check_features,
                     load_model, load_training_data, metrics, model_specs, prepare_features, project_split)

results = []
skipped = []   # (area, name, reason): checks that cannot run because a non-selected model file is not distributed


def check(area, name, ok, detail=""):
    results.append((area, name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {area}: {name} {('- ' + detail) if detail else ''}")


def q(conn, sql, **params):
    return pd.read_sql(text(sql), conn, params=params)


def main():
    engine = get_engine()
    with engine.connect() as c:
        sid = c.execute(text("SELECT MAX(session_id) FROM ml_training_session WHERE status='success'")).scalar()
        if sid is None:
            raise SystemExit("no successful training session - run scripts/train_models.py first")
        sess = q(c, "SELECT * FROM ml_training_session WHERE session_id=:s", s=sid).iloc[0]
        split = q(c, "SELECT project_id, split, n_turbines FROM ml_split_project WHERE session_id=:s", s=sid)
        runs = q(c, "SELECT * FROM ml_model_run WHERE session_id=:s ORDER BY model_run_id", s=sid)
        mets = q(c, "SELECT m.* FROM ml_model_metric m JOIN ml_model_run r USING (model_run_id) WHERE r.session_id=:s", s=sid)
        imps = q(c, "SELECT i.* FROM ml_feature_importance i JOIN ml_model_run r USING (model_run_id) WHERE r.session_id=:s", s=sid)
        view_cols = list(q(c, "SELECT * FROM v_ml_training_set LIMIT 0").columns)
        leader = q(c, "SELECT * FROM v_model_leaderboard WHERE session_id=:s", s=sid)
        n_selected = c.execute(text("SELECT COUNT(*) FROM ml_model_run WHERE is_selected=1")).scalar()
    print(f"testing session {sid}\n")

    # ------------------------------------------------------------ 1 split
    both = split.groupby("project_id").split.nunique()
    check("split", "no project_id is in both train and test (ml_split_project)", (both > 1).sum() == 0,
          f"{(split.split == 'train').sum()} train / {(split.split == 'test').sum()} test projects")
    df = load_training_data(engine)
    test_ids = set(split.loc[split.split == "test", "project_id"])
    train_ids = set(split.loc[split.split == "train", "project_id"])
    check("split", "every training-view project assigned to exactly one side",
          set(df[GROUP]) == train_ids | test_ids and not (train_ids & test_ids))
    tr_idx, te_idx = project_split(df)
    check("split", "split is reproducible from the seed (same test projects as stored)",
          set(df[GROUP].iloc[te_idx]) == test_ids)
    test = df[df[GROUP].isin(test_ids)]
    train = df[df[GROUP].isin(train_ids)]
    check("split", "row counts match ml_training_session",
          len(train) == sess.n_train_rows and len(test) == sess.n_test_rows
          and len(train_ids) == sess.n_train_projects and len(test_ids) == sess.n_test_projects,
          f"{len(train):,} train rows / {len(test):,} test rows")
    check("split", "per-project turbine counts stored correctly",
          dict(zip(split.project_id, split.n_turbines)) == df.groupby(GROUP).size().to_dict())
    check("split", "training data unchanged since the session (SHA-256 of view rows)",
          data_sha256(df) == sess.training_data_sha256)

    # ------------------------------------------------------------ 2 leakage
    check("leakage", "training view exposes no prohibited column",
          not (PROHIBITED_FEATURES - {TARGET, GROUP, "case_id"}) & set(view_cols), ", ".join(view_cols))
    stored = [set(json.loads(f)) for f in runs.features]
    check("leakage", "no stored model uses a prohibited feature", all(not (s & PROHIBITED_FEATURES) for s in stored))
    check("leakage", "p_cap / swept area / total height absent from every feature set",
          all(not ({"project_capacity_mw", "rotor_swept_area_m2", "total_height_m"} & set(f)) for f in FEATURE_SETS.values()))
    try:
        check_features(["rotor_diameter_m", "project_capacity_mw"])
        guarded = False
    except ValueError:
        guarded = True
    check("leakage", "check_features() rejects a prohibited feature", guarded)
    try:
        FEATURE_SETS["__bad__"] = FEATURE_SETS["design"] + ["total_height_m"]
        build_pipeline(model_specs()[1], "__bad__")
        guarded = False
    except ValueError:
        guarded = True
    finally:
        FEATURE_SETS.pop("__bad__", None)
    check("leakage", "build_pipeline() refuses a feature set containing total_height_m", guarded)
    check("leakage", "model_name only in the design_plus_model feature set",
          "model_name" not in FEATURE_SETS["design"] and "model_name" in FEATURE_SETS["design_plus_model"])

    # ------------------------------------------------------------ 3 metrics formula
    rng = np.random.default_rng(0)
    yt, yp = rng.uniform(50, 5000, 1000), rng.uniform(50, 5000, 1000)
    m = metrics(yt, yp)
    check("metrics", "metrics() equals scikit-learn r2 / RMSE / MAE",
          np.isclose(m["r2"], r2_score(yt, yp)) and np.isclose(m["rmse_kw"], np.sqrt(mean_squared_error(yt, yp)))
          and np.isclose(m["mae_kw"], mean_absolute_error(yt, yp)))
    check("metrics", "perfect prediction gives R2=1, RMSE=0, MAE=0",
          metrics(yt, yt) == {"r2": 1.0, "rmse_kw": 0.0, "mae_kw": 0.0})

    # ------------------------------------------------------------ 3-5 per model
    edge = prepare_features(pd.DataFrame([
        dict(rotor_diameter_m=127, hub_height_m=89, online_year=2021, project_turbine_count=100, is_offshore=0,
             latitude=35.0, longitude=-101.0, manufacturer_name="GE Wind", census_region="South", model_name="GE2.8-127"),
        dict(rotor_diameter_m=60, hub_height_m=50, online_year=2001, project_turbine_count=1, is_offshore=0,
             latitude=45.0, longitude=-93.0, manufacturer_name="Brand New Maker", census_region=None, model_name="XYZ-1"),
        dict(rotor_diameter_m=220, hub_height_m=150, online_year=2025, project_turbine_count=60, is_offshore=1,
             latitude=41.0, longitude=-70.5, manufacturer_name=None, census_region=None, model_name=None),
    ]))
    for r in runs.itertuples():
        label = f"{r.model_name} [{r.feature_set}]"
        path = PROJECT_ROOT / r.artifact_path
        if not path.exists() and not r.is_selected:
            # only the selected model is shipped in the repository; the others exist after train_models.py
            skipped.append(("persistence", f"{label}: model-file checks (6)", f"{r.artifact_path} not present"))
            print(f"[SKIP] persistence: {label}: model file not distributed ({r.artifact_path})")
            continue
        ok_file = path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == r.artifact_sha256
        check("persistence", f"{label}: artifact exists and SHA-256 matches DB", ok_file, r.artifact_path)
        if not ok_file:
            continue
        bundle = load_model(path)
        feats = bundle["features"]
        check("persistence", f"{label}: artifact feature list equals DB features", feats == json.loads(r.features))
        pred = bundle["pipeline"].predict(test[feats])
        stored = mets[(mets.model_run_id == r.model_run_id) & (mets.split == "test")].iloc[0]
        ok = (np.isclose(stored.r2, r2_score(test[TARGET], pred), atol=1e-9)
              and np.isclose(stored.rmse_kw, np.sqrt(mean_squared_error(test[TARGET], pred)), atol=1e-6)
              and np.isclose(stored.mae_kw, mean_absolute_error(test[TARGET], pred), atol=1e-6))
        check("metrics", f"{label}: stored test metrics reproduced from reloaded model",
              ok, f"R2 {stored.r2:.4f}, RMSE {stored.rmse_kw:.1f}, MAE {stored.mae_kw:.1f}")
        check("predictions", f"{label}: test predictions finite", np.isfinite(pred).all() and len(pred) == len(test))
        ep = bundle["pipeline"].predict(edge[feats])
        check("predictions", f"{label}: unseen / missing categorical inputs give finite predictions",
              np.isfinite(ep).all(), ", ".join(f"{v:,.0f}" for v in ep))
        with tempfile.TemporaryDirectory() as tmp:
            p2 = Path(tmp) / "roundtrip.joblib"
            joblib.dump(bundle, p2, compress=3)
            same = np.array_equal(joblib.load(p2)["pipeline"].predict(test[feats].head(500)), pred[:500])
        check("persistence", f"{label}: save -> reload round trip gives identical predictions", same)

    # ------------------------------------------------------------ 6 DB persistence
    check("database", "session status success with finished_at", sess.status == "success" and pd.notna(sess.finished_at))
    check("database", "10 model runs (5 algorithms incl. baseline x 2 feature sets)",
          len(runs) == 10 and set(runs.feature_set) == set(FEATURE_SETS), f"{len(runs)} runs")
    per_run = mets.groupby("model_run_id").split.apply(set)
    check("database", "each run has train / test / cv_mean / cv_std metrics",
          all(s == {"train", "test", "cv_mean", "cv_std"} for s in per_run) and len(per_run) == len(runs))
    non_dummy = runs[runs.algorithm != "DummyRegressor"].model_run_id
    perm = imps[imps.method == "permutation"].groupby("model_run_id").feature_name.apply(set)
    check("database", "permutation importance stored for every feature of every real model",
          all(perm.get(rid, set()) == set(json.loads(runs.set_index("model_run_id").at[rid, "features"]))
              for rid in non_dummy))
    check("database", "exactly one model is_selected across all sessions", n_selected == 1)
    sel = runs[runs.is_selected == 1]
    if len(sel):
        cvr2 = mets[mets.split == "cv_mean"].set_index("model_run_id").r2
        design = runs[(runs.feature_set == "design") & (runs.algorithm != "DummyRegressor")]
        check("database", "selected model = best CV R2 among design-feature models (test set not used)",
              sel.iloc[0].model_run_id == cvr2.loc[design.model_run_id].idxmax(),
              f"{sel.iloc[0].model_name} [{sel.iloc[0].feature_set}]")
    check("database", "v_model_leaderboard returns every run of the session", len(leader) == len(runs))
    check("database", "metric values are finite and RMSE >= MAE >= 0",
          np.isfinite(mets[["r2", "rmse_kw", "mae_kw"]].values).all()
          and (mets[mets.split != "cv_std"].pipe(lambda d: (d.rmse_kw >= d.mae_kw) & (d.mae_kw >= 0))).all())

    passed = sum(ok for *_, ok, _ in results)
    skip_note = f", {len(skipped)} model files not present (their 6 checks each skipped)" if skipped else ""
    print(f"\n{passed}/{len(results)} checks passed{skip_note}")
    REPORTS_DIR.mkdir(exist_ok=True)
    lines = ["# ML Pipeline Tests", "", f"_Generated by `scripts/test_ml.py` for training session {sid}._", "",
             "| Area | Check | Result | Detail |", "|---|---|---|---|"]
    lines += [f"| {a} | {n} | {'PASS' if ok else '**FAIL**'} | {d.replace('|', '/')} |" for a, n, ok, d in results]
    lines += [f"| {a} | {n} | SKIPPED | {d} |" for a, n, d in skipped]
    lines += ["", f"**{passed}/{len(results)} checks passed.**"
              + (f" {len(skipped)} non-selected model files are not in this checkout (only the selected model is "
                 "distributed); run `scripts/train_models.py` to recreate them and run those checks." if skipped else ""), ""]
    (REPORTS_DIR / "ml_tests.md").write_text("\n".join(lines), encoding="utf-8")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
