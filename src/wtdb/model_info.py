"""Model information read from MySQL (never hard-coded): selected model, its
training session, CV/test metrics and feature importances."""
from __future__ import annotations

import json

import pandas as pd
from sqlalchemy import text

from .db import get_engine


def selected_model_info(engine=None) -> dict:
    engine = engine or get_engine()
    with engine.connect() as c:
        run = c.execute(text("""
            SELECT r.model_run_id, r.session_id, r.model_name, r.algorithm, r.feature_set, r.features,
                   r.hyperparameters, r.param_grid, r.artifact_path, r.trained_at, r.fit_seconds,
                   s.training_view, s.n_rows, s.n_train_rows, s.n_test_rows, s.n_train_projects,
                   s.n_test_projects, s.split_strategy, s.cv_folds, s.random_seed, s.finished_at AS session_finished_at
            FROM ml_model_run r JOIN ml_training_session s USING (session_id)
            WHERE r.is_selected = 1""")).mappings().one()
        mets = pd.read_sql(text("SELECT split, r2, rmse_kw, mae_kw FROM ml_model_metric WHERE model_run_id = :r"),
                           c, params={"r": run["model_run_id"]}).set_index("split")
        imp = pd.read_sql(text("""SELECT feature_name, method, importance, importance_std
                                  FROM ml_feature_importance WHERE model_run_id = :r
                                  ORDER BY method, importance DESC"""), c, params={"r": run["model_run_id"]})
    info = dict(run)
    for k in ("features", "hyperparameters", "param_grid"):
        info[k] = json.loads(info[k]) if isinstance(info[k], str) else info[k]
    info["metrics"] = {split: {k: float(v) for k, v in row.items()} for split, row in mets.iterrows()}
    info["cv_r2"] = info["metrics"]["cv_mean"]["r2"]
    info["cv_r2_sd"] = info["metrics"]["cv_std"]["r2"]
    info["test_r2"] = info["metrics"]["test"]["r2"]
    info["test_rmse_kw"] = info["metrics"]["test"]["rmse_kw"]
    info["test_mae_kw"] = info["metrics"]["test"]["mae_kw"]
    info["permutation_importance"] = (imp[imp.method == "permutation"]
                                      .drop(columns="method").reset_index(drop=True))
    info["impurity_importance"] = (imp[imp.method == "impurity"][["feature_name", "importance"]]
                                   .reset_index(drop=True))
    return info


def leaderboard(session_id: int | None = None, engine=None) -> pd.DataFrame:
    """All models of a session (default: the selected model's session) from v_model_leaderboard."""
    engine = engine or get_engine()
    with engine.connect() as c:
        if session_id is None:
            session_id = c.execute(text("SELECT session_id FROM ml_model_run WHERE is_selected = 1")).scalar()
        return pd.read_sql(text("""SELECT model_run_id, model_name, feature_set, is_selected, cv_mean_r2, train_r2,
                                          test_r2, test_rmse_kw, test_mae_kw
                                   FROM v_model_leaderboard WHERE session_id = :s
                                   ORDER BY feature_set, cv_mean_r2 DESC"""), c, params={"s": session_id})


def test_set_predictions(model_run_id: int | None = None, engine=None) -> pd.DataFrame:
    """Held-out test turbines of the model's session with actual and predicted capacity.

    The test set is rebuilt from ml_split_project (the stored split) and the
    v_ml_training_set view; predictions come from the saved joblib pipeline."""
    from .config import PROJECT_ROOT
    from .ml import TARGET, GROUP, load_model, load_training_data

    engine = engine or get_engine()
    with engine.connect() as c:
        if model_run_id is None:
            model_run_id = c.execute(text("SELECT model_run_id FROM ml_model_run WHERE is_selected = 1")).scalar()
        run = c.execute(text("SELECT session_id, artifact_path FROM ml_model_run WHERE model_run_id = :r"),
                        {"r": model_run_id}).mappings().one()
        test_ids = set(pd.read_sql(text("SELECT project_id FROM ml_split_project WHERE session_id = :s AND split = 'test'"),
                                   c, params={"s": run["session_id"]}).project_id)
    df = load_training_data(engine)
    test = df[df[GROUP].isin(test_ids)].copy()
    bundle = load_model(PROJECT_ROOT / run["artifact_path"])
    test["predicted_kw"] = bundle["pipeline"].predict(test[bundle["features"]])
    test["actual_kw"] = test[TARGET]
    test["residual_kw"] = test["actual_kw"] - test["predicted_kw"]
    return test


def interpretation_sections(engine=None) -> dict[str, str]:
    """'### ' sections of docs/phase5_interpretation.md (written from the Phase 5 results)."""
    import re
    from .config import PROJECT_ROOT
    p = PROJECT_ROOT / "docs" / "phase5_interpretation.md"
    if not p.exists():
        return {}
    txt = p.read_text(encoding="utf-8")
    return {m.group(1).strip(): m.group(2).strip()
            for m in re.finditer(r"^### (.+?)\n(.*?)(?=^### |\Z)", txt, flags=re.M | re.S)}
