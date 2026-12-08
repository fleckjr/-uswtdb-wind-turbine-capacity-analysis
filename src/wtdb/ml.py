"""Machine-learning pipeline: predict turbine rated capacity (kW) from MySQL data.

* Data comes ONLY from the MySQL view ``v_ml_training_set`` (never the CSV).
* Train/test split is at PROJECT level (GroupShuffleSplit on ``split_group`` =
  project_id), and hyper-parameters are chosen with grouped 5-fold CV inside the
  training projects only. The test projects are touched once, for final scoring.
* Leakage-prone columns (p_cap, swept area, total height) are not in the view
  and are additionally blocked by ``PROHIBITED_FEATURES``.
* Every session, split, model, metric and importance is written to MySQL; fitted
  pipelines are saved with joblib under ``models/``.
"""
from __future__ import annotations

import hashlib
import json
import platform
import time
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GridSearchCV, GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor
from sqlalchemy import text

from .config import PROJECT_ROOT
from .db import get_engine

MODELS_DIR = PROJECT_ROOT / "models"
TRAINING_VIEW = "v_ml_training_set"
TARGET = "target_capacity_kw"
GROUP = "split_group"
RANDOM_SEED = 42
TEST_SIZE = 0.20
CV_FOLDS = 5

NUMERIC_FEATURES = ["rotor_diameter_m", "hub_height_m", "online_year", "project_turbine_count",
                    "is_offshore", "latitude", "longitude"]
# categorical column -> minimum count (in the training data) to get its own one-hot column;
# rarer levels share one "infrequent" column, unseen levels at prediction time map to it too.
CATEGORICAL_MIN_FREQ = {"manufacturer_name": 100, "census_region": 1, "model_name": 20}
FEATURE_SETS = {
    "design": NUMERIC_FEATURES + ["manufacturer_name", "census_region"],
    "design_plus_model": NUMERIC_FEATURES + ["manufacturer_name", "census_region", "model_name"],
}
# Never allowed as model inputs (leakage / derived / identifiers / the target itself).
PROHIBITED_FEATURES = {
    "project_capacity_mw", "p_cap",                 # ~ p_tnum * t_cap  -> target leakage
    "rotor_swept_area_m2", "t_rsa",                 # = pi * (t_rd / 2)^2
    "total_height_m", "t_ttlh",                     # = t_hh + t_rd / 2
    TARGET, "rated_capacity_kw", "t_cap",           # target
    GROUP, "project_id", "case_id",                 # identifiers
}


@dataclass
class ModelSpec:
    name: str
    algorithm: str
    estimator: object
    param_grid: dict | None
    scale_numeric: bool = False


def model_specs() -> list[ModelSpec]:
    return [
        ModelSpec("Mean baseline", "DummyRegressor", DummyRegressor(strategy="mean"), None),
        ModelSpec("Linear Regression", "LinearRegression", LinearRegression(), None, scale_numeric=True),
        ModelSpec("Decision Tree", "DecisionTreeRegressor", DecisionTreeRegressor(random_state=RANDOM_SEED),
                  {"model__max_depth": [10, 20, None], "model__min_samples_leaf": [1, 10]}),
        ModelSpec("Random Forest", "RandomForestRegressor",
                  RandomForestRegressor(n_estimators=200, max_features=0.5, random_state=RANDOM_SEED, n_jobs=1),
                  {"model__max_depth": [20, None], "model__min_samples_leaf": [1, 5]}),
        ModelSpec("Gradient Boosting", "GradientBoostingRegressor",
                  GradientBoostingRegressor(n_estimators=300, random_state=RANDOM_SEED),
                  {"model__learning_rate": [0.05, 0.1], "model__max_depth": [3, 5]}),
    ]


# ------------------------------------------------------------------ data
def load_training_data(engine=None) -> pd.DataFrame:
    engine = engine or get_engine()
    with engine.connect() as c:
        df = pd.read_sql(text(f"SELECT * FROM {TRAINING_VIEW} ORDER BY case_id"), c)
    for col in [TARGET, GROUP, "case_id"]:
        df[col] = df[col].astype("int64")
    return prepare_features(df)


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce model inputs to the dtypes used in training (also used at prediction time).

    Numerics -> float, categoricals -> object with np.nan for missing (None is
    not recognised as missing by SimpleImputer)."""
    df = df.copy()
    for col in NUMERIC_FEATURES:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    for col in CATEGORICAL_MIN_FREQ:
        if col in df:
            df[col] = pd.Series([np.nan if (v is None or (isinstance(v, float) and np.isnan(v)) or v == "")
                                 else str(v) for v in df[col]], index=df.index, dtype=object)
    return df


def data_sha256(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()


def inspect_training_data(df: pd.DataFrame) -> dict:
    return {
        "rows": len(df),
        "projects": int(df[GROUP].nunique()),
        "columns": list(df.columns),
        "missing_per_column": {c: int(n) for c, n in df.isna().sum().items() if n},
        "target_min_max": [int(df[TARGET].min()), int(df[TARGET].max())],
        "turbines_per_project_max": int(df.groupby(GROUP).size().max()),
        "distinct": {c: int(df[c].nunique()) for c in CATEGORICAL_MIN_FREQ},
        "prohibited_columns_present": sorted(PROHIBITED_FEATURES & set(df.columns) - {TARGET, GROUP, "case_id"}),
    }


def project_split(df: pd.DataFrame, test_size: float = TEST_SIZE, seed: int = RANDOM_SEED):
    """Indices of train / test rows such that no project appears on both sides."""
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(gss.split(df, df[TARGET], groups=df[GROUP]))
    overlap = set(df[GROUP].iloc[train_idx]) & set(df[GROUP].iloc[test_idx])
    if overlap:
        raise AssertionError(f"project overlap between train and test: {sorted(overlap)[:5]}")
    return train_idx, test_idx


# ------------------------------------------------------------------ pipeline
def check_features(features: list[str]) -> None:
    bad = PROHIBITED_FEATURES & set(features)
    if bad:
        raise ValueError(f"prohibited (leakage / derived / identifier) features requested: {sorted(bad)}")


def build_pipeline(spec: ModelSpec, feature_set: str) -> Pipeline:
    features = FEATURE_SETS[feature_set]
    check_features(features)
    numeric = [f for f in features if f in NUMERIC_FEATURES]
    num_steps = [("impute", SimpleImputer(strategy="median"))]
    if spec.scale_numeric:
        num_steps.append(("scale", StandardScaler()))
    transformers = [("num", Pipeline(num_steps), numeric)]
    for col in [f for f in features if f in CATEGORICAL_MIN_FREQ]:
        transformers.append((col, Pipeline([
            ("impute", SimpleImputer(strategy="constant", fill_value="Unknown")),
            ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", sparse_output=False,
                                     min_frequency=CATEGORICAL_MIN_FREQ[col])),
        ]), [col]))
    pre = ColumnTransformer(transformers, remainder="drop", verbose_feature_names_out=True)
    return Pipeline([("pre", pre), ("model", sklearn.base.clone(spec.estimator))])


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    resid = y_true - y_pred
    ss_res = float(np.sum(resid ** 2))
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    return {"r2": 1.0 - ss_res / ss_tot, "rmse_kw": float(np.sqrt(np.mean(resid ** 2))),
            "mae_kw": float(np.mean(np.abs(resid)))}


def impurity_importance(pipe: Pipeline, features: list[str]) -> dict[str, float]:
    """Tree impurity importances of one-hot columns summed back to the original feature."""
    model = pipe.named_steps["model"]
    if not hasattr(model, "feature_importances_"):
        return {}
    names = pipe.named_steps["pre"].get_feature_names_out()
    out = {f: 0.0 for f in features}
    for name, imp in zip(names, model.feature_importances_):
        block, _, col = name.partition("__")
        key = col if block == "num" else block
        out[key] += float(imp)
    return out


def linear_coefficients(pipe: Pipeline) -> dict[str, float]:
    """Coefficients of the standardized numeric inputs (kW per 1 SD change), linear model only."""
    model = pipe.named_steps["model"]
    if not isinstance(model, LinearRegression):
        return {}
    names = pipe.named_steps["pre"].get_feature_names_out()
    return {n.split("__", 1)[1]: float(c) for n, c in zip(names, model.coef_) if n.startswith("num__")}


# ------------------------------------------------------------------ training session
@dataclass
class TrainedModel:
    spec: ModelSpec
    feature_set: str
    pipeline: Pipeline
    best_params: dict
    fit_seconds: float
    metrics: dict = field(default_factory=dict)          # split -> metrics
    importance: dict = field(default_factory=dict)       # method -> {feature: (value, std)}
    test_pred: np.ndarray | None = None
    artifact_path: Path | None = None
    artifact_sha256: str | None = None
    model_run_id: int | None = None


def _slug(text_: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text_.lower()).strip("_")


def _jsonable(params: dict) -> dict:
    out = {}
    for k, v in params.items():
        out[k] = v if isinstance(v, (int, float, str, bool, type(None))) else str(v)
    return out


def train_session(feature_sets=("design", "design_plus_model"), quick: bool = False, log=print) -> dict:
    """Run one full training session and persist everything. Returns a summary dict."""
    engine = get_engine()
    t0 = time.time()
    df = load_training_data(engine)
    info = inspect_training_data(df)
    if info["prohibited_columns_present"]:
        raise ValueError(f"training view exposes prohibited columns: {info['prohibited_columns_present']}")
    sha = data_sha256(df)
    train_idx, test_idx = project_split(df)
    train, test = df.iloc[train_idx], df.iloc[test_idx]
    log(f"data: {len(df):,} rows / {info['projects']:,} projects | train {len(train):,} rows "
        f"({train[GROUP].nunique():,} projects) | test {len(test):,} rows ({test[GROUP].nunique():,} projects)")

    with engine.begin() as c:
        ingestion_run = c.exec_driver_sql(
            "SELECT MAX(run_id) FROM ingestion_run WHERE status = 'success'").scalar()
        session_id = c.exec_driver_sql(
            """INSERT INTO ml_training_session (ingestion_run_id, training_view, training_data_sha256, n_rows,
                 n_projects, split_strategy, test_size, cv_folds, random_seed, n_train_rows, n_test_rows,
                 n_train_projects, n_test_projects)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ingestion_run, TRAINING_VIEW, sha, len(df), info["projects"],
             "GroupShuffleSplit by project_id (held-out test projects); GroupKFold CV within training projects",
             TEST_SIZE, CV_FOLDS, RANDOM_SEED, len(train), len(test),
             int(train[GROUP].nunique()), int(test[GROUP].nunique()))).lastrowid
    log(f"session {session_id} registered")

    session_dir = MODELS_DIR / f"session_{session_id:03d}"
    trained: list[TrainedModel] = []
    try:
        cv = GroupKFold(n_splits=CV_FOLDS)
        scoring = {"r2": "r2", "rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error"}
        for fs in feature_sets:
            features = FEATURE_SETS[fs]
            for spec in model_specs():
                pipe = build_pipeline(spec, fs)
                grid = spec.param_grid or {}
                if quick and grid:
                    grid = {k: v[:1] for k, v in grid.items()}
                search = GridSearchCV(pipe, grid or {"model": [pipe.named_steps["model"]]}, scoring=scoring,
                                      refit="r2", cv=cv, n_jobs=-1, return_train_score=False)
                ts = time.time()
                search.fit(train[features], train[TARGET], groups=train[GROUP])
                best = search.best_estimator_
                tm = TrainedModel(spec, fs, best, {k.replace("model__", ""): v for k, v in search.best_params_.items()
                                                   if k != "model"}, round(time.time() - ts, 1))
                i = search.best_index_
                cvr = search.cv_results_
                tm.metrics["cv_mean"] = {"r2": cvr["mean_test_r2"][i], "rmse_kw": -cvr["mean_test_rmse"][i],
                                         "mae_kw": -cvr["mean_test_mae"][i]}
                tm.metrics["cv_std"] = {"r2": cvr["std_test_r2"][i], "rmse_kw": cvr["std_test_rmse"][i],
                                        "mae_kw": cvr["std_test_mae"][i]}
                tm.metrics["train"] = metrics(train[TARGET], best.predict(train[features]))
                tm.test_pred = best.predict(test[features])
                tm.metrics["test"] = metrics(test[TARGET], tm.test_pred)
                if spec.algorithm != "DummyRegressor":
                    pi = permutation_importance(best, test[features], test[TARGET], scoring="r2",
                                                n_repeats=3 if quick else 5, random_state=RANDOM_SEED, n_jobs=-1)
                    tm.importance["permutation"] = {f: (float(m), float(s)) for f, m, s in
                                                    zip(features, pi.importances_mean, pi.importances_std)}
                    imp = impurity_importance(best, features)
                    if imp:
                        tm.importance["impurity"] = {f: (v, None) for f, v in imp.items()}
                    coef = linear_coefficients(best)
                    if coef:
                        tm.importance["coefficient"] = {f: (v, None) for f, v in coef.items()}
                session_dir.mkdir(parents=True, exist_ok=True)
                path = session_dir / f"{_slug(spec.name)}__{fs}.joblib"
                joblib.dump({"pipeline": best, "features": features, "feature_set": fs, "target": TARGET,
                             "model_name": spec.name, "session_id": session_id,
                             "sklearn_version": sklearn.__version__}, path, compress=3)
                tm.artifact_path = path
                tm.artifact_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
                trained.append(tm)
                te, cvm = tm.metrics["test"], tm.metrics["cv_mean"]
                log(f"  {spec.name:18s} [{fs:17s}] CV R2 {cvm['r2']:.4f} | test R2 {te['r2']:.4f} "
                    f"RMSE {te['rmse_kw']:7.1f} MAE {te['mae_kw']:7.1f} | {tm.fit_seconds:6.1f}s {tm.best_params}")

        # model selection by CV only (never by test score): best CV R2 among design-feature models
        candidates = [t for t in trained if t.feature_set == "design" and t.spec.algorithm != "DummyRegressor"]
        selected = max(candidates, key=lambda t: t.metrics["cv_mean"]["r2"])
        _persist(engine, session_id, trained, selected, train, test)
        _write_manifest(session_dir, session_id, trained, selected, info, sha)
    except Exception as exc:
        with engine.begin() as c:
            c.exec_driver_sql("UPDATE ml_training_session SET status='failed', finished_at=CURRENT_TIMESTAMP(3), "
                              "error_message=%s WHERE session_id=%s", (f"{type(exc).__name__}: {exc}"[:60000], session_id))
        raise
    log(f"session {session_id} done in {time.time() - t0:.0f}s; selected: {selected.spec.name} ({selected.feature_set})")
    return {"session_id": session_id, "trained": trained, "selected": selected, "train": train, "test": test,
            "info": info}


def _persist(engine, session_id, trained, selected, train, test):
    versions = {"python": platform.python_version(), "scikit-learn": sklearn.__version__,
                "numpy": np.__version__, "pandas": pd.__version__, "joblib": joblib.__version__}
    split_rows = ([(session_id, int(p), "train", int(n)) for p, n in train.groupby(GROUP).size().items()]
                  + [(session_id, int(p), "test", int(n)) for p, n in test.groupby(GROUP).size().items()])
    with engine.begin() as c:   # one transaction: all model results or none
        c.exec_driver_sql("INSERT INTO ml_split_project (session_id, project_id, split, n_turbines) "
                          "VALUES (%s,%s,%s,%s)", split_rows)
        c.exec_driver_sql("UPDATE ml_model_run SET is_selected = 0 WHERE is_selected = 1")
        for t in trained:
            params = t.pipeline.named_steps["model"].get_params()
            rid = c.exec_driver_sql(
                """INSERT INTO ml_model_run (session_id, model_name, algorithm, feature_set, features, hyperparameters,
                     param_grid, random_seed, fit_seconds, artifact_path, artifact_sha256, library_versions, is_selected)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (session_id, t.spec.name, t.spec.algorithm, t.feature_set,
                 json.dumps(FEATURE_SETS[t.feature_set]), json.dumps(_jsonable(params)),
                 json.dumps(t.spec.param_grid) if t.spec.param_grid else None, RANDOM_SEED, t.fit_seconds,
                 str(t.artifact_path.relative_to(PROJECT_ROOT)), t.artifact_sha256, json.dumps(versions),
                 int(t is selected))).lastrowid
            t.model_run_id = rid
            c.exec_driver_sql("INSERT INTO ml_model_metric (model_run_id, split, r2, rmse_kw, mae_kw) VALUES (%s,%s,%s,%s,%s)",
                              [(rid, split, float(m["r2"]), float(m["rmse_kw"]), float(m["mae_kw"]))
                               for split, m in t.metrics.items()])
            rows = [(rid, f, method, v, s) for method, d in t.importance.items() for f, (v, s) in d.items()]
            if rows:
                c.exec_driver_sql("INSERT INTO ml_feature_importance (model_run_id, feature_name, method, importance, "
                                  "importance_std) VALUES (%s,%s,%s,%s,%s)", rows)
        c.exec_driver_sql("UPDATE ml_training_session SET status='success', finished_at=CURRENT_TIMESTAMP(3) "
                          "WHERE session_id=%s", (session_id,))


def _write_manifest(session_dir: Path, session_id, trained, selected, info, sha):
    manifest = {
        "session_id": session_id, "training_view": TRAINING_VIEW, "training_data_sha256": sha,
        "target": TARGET, "target_unit": "kW", "random_seed": RANDOM_SEED,
        "required_inputs": {
            "rotor_diameter_m": "float, metres", "hub_height_m": "float, metres",
            "online_year": "int, project online year", "project_turbine_count": "int, turbines in project (p_tnum)",
            "is_offshore": "0/1", "latitude": "float, decimal degrees", "longitude": "float, decimal degrees",
            "manufacturer_name": "str or None (rare/unknown -> infrequent bucket)",
            "census_region": "Northeast/Midwest/South/West/Territory or None",
            "model_name": "str or None (design_plus_model feature set only)"},
        "prohibited_features": sorted(PROHIBITED_FEATURES),
        "library_versions": {"scikit-learn": sklearn.__version__, "numpy": np.__version__,
                             "pandas": pd.__version__, "joblib": joblib.__version__},
        "selected_model": {"model_run_id": selected.model_run_id, "file": selected.artifact_path.name},
        "models": [{"model_run_id": t.model_run_id, "model_name": t.spec.name, "feature_set": t.feature_set,
                    "features": FEATURE_SETS[t.feature_set], "best_params": _jsonable(t.best_params),
                    "file": t.artifact_path.name, "sha256": t.artifact_sha256,
                    "test_metrics": {k: round(float(v), 4) for k, v in t.metrics["test"].items()}}
                   for t in trained],
    }
    (session_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (MODELS_DIR / "latest_session.json").write_text(
        json.dumps({"session_id": session_id, "manifest": str((session_dir / "manifest.json").relative_to(PROJECT_ROOT)),
                    "selected_artifact": str(selected.artifact_path.relative_to(PROJECT_ROOT))}, indent=2),
        encoding="utf-8")


def load_model(path: Path) -> dict:
    bundle = joblib.load(path)
    check_features(bundle["features"])
    return bundle
