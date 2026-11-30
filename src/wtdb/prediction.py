"""Prediction service: selected model -> validated inputs -> kW prediction -> MySQL.

Reuses, never re-implements:
  * the database engine            -> wtdb.db.get_engine (credentials from .env)
  * the fitted preprocessing+model -> the joblib Pipeline saved in Phase 5
                                      (imputers, one-hot encoders, Random Forest)
  * dtype coercion used in training -> wtdb.ml.prepare_features
  * the leakage guard               -> wtdb.ml.load_model / check_features

The selected model is whichever ``ml_model_run.is_selected = 1`` (Phase 5:
Random Forest, ``design`` features, session 2). Its file, SHA-256 and feature
list are cross-checked against the database row and the session manifest.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

from .config import PROJECT_ROOT
from .db import get_engine
from .ml import TRAINING_VIEW, load_model, prepare_features

# Hard limits: inputs outside these are rejected (physically implausible or outside DB constraints).
LIMITS = {
    "rotor_diameter_m": (5.0, 300.0),
    "hub_height_m": (10.0, 300.0),
    "online_year": (1975, 2050),
    "project_turbine_count": (1, 1000),
    "latitude": (-90.0, 90.0),
    "longitude": (-180.0, 180.0),
}


class InputValidationError(ValueError):
    """Raised with a list of human-readable problems when inputs are invalid."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


class ModelIntegrityError(RuntimeError):
    """The model file, the database record and the manifest disagree."""


@dataclass
class TurbineInput:
    """Characteristics a user supplies. Optional fields may be None."""
    rotor_diameter_m: float
    hub_height_m: float
    online_year: int
    project_turbine_count: int | None = None
    is_offshore: int = 0
    manufacturer_name: str | None = None
    model_name: str | None = None
    state_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass
class ValidatedInput:
    values: TurbineInput
    manufacturer_id: int | None
    model_id: int | None
    census_region: str | None
    warnings: list[str] = field(default_factory=list)


@dataclass
class PredictionResult:
    predicted_capacity_kw: float
    model_run_id: int
    model_name: str
    feature_vector: dict
    warnings: list[str]
    prediction_id: int | None = None
    created_at: datetime | None = None


# ------------------------------------------------------------------ model loading
@dataclass
class SelectedModel:
    model_run_id: int
    session_id: int
    model_name: str
    algorithm: str
    feature_set: str
    features: list[str]
    artifact_path: Path
    pipeline: object
    manifest: dict
    training_ranges: dict


_cache: dict[str, SelectedModel] = {}


def load_selected_model(engine=None, refresh: bool = False) -> SelectedModel:
    """Load the model flagged is_selected=1 and verify file, DB and manifest agree."""
    if "selected" in _cache and not refresh:
        return _cache["selected"]
    engine = engine or get_engine()
    with engine.connect() as c:
        row = c.execute(text("""SELECT model_run_id, session_id, model_name, algorithm, feature_set, features,
                                       artifact_path, artifact_sha256
                                FROM ml_model_run WHERE is_selected = 1""")).mappings().all()
        if len(row) != 1:
            raise ModelIntegrityError(f"expected exactly one selected model, found {len(row)}")
        row = row[0]
        rng = c.execute(text(f"""SELECT MIN(rotor_diameter_m) AS rd_min, MAX(rotor_diameter_m) AS rd_max,
                                        MIN(hub_height_m) AS hh_min, MAX(hub_height_m) AS hh_max,
                                        MIN(online_year) AS yr_min, MAX(online_year) AS yr_max
                                 FROM {TRAINING_VIEW}""")).mappings().one()
    path = PROJECT_ROOT / row["artifact_path"]
    if not path.exists():
        raise ModelIntegrityError(f"model file missing: {row['artifact_path']} (run scripts/train_models.py)")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["artifact_sha256"]:
        raise ModelIntegrityError(f"SHA-256 of {row['artifact_path']} does not match ml_model_run")
    bundle = load_model(path)                       # also re-checks prohibited features
    db_features = json.loads(row["features"])
    if bundle["features"] != db_features:
        raise ModelIntegrityError("feature list in model file differs from ml_model_run.features")
    manifest_path = path.parent / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("selected_model", {}).get("model_run_id") != row["model_run_id"]:
        raise ModelIntegrityError("manifest selected_model does not match the database selection")
    missing = [f for f in db_features if f not in manifest["required_inputs"]]
    if missing:
        raise ModelIntegrityError(f"manifest does not document required inputs {missing}")
    model = SelectedModel(row["model_run_id"], row["session_id"], row["model_name"], row["algorithm"],
                          row["feature_set"], db_features, path, bundle["pipeline"], manifest,
                          {k: float(v) for k, v in rng.items()})
    _cache["selected"] = model
    return model


# ------------------------------------------------------------------ validation
def _num(name, value, problems, integer=False, required=True):
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            problems.append(f"{name} is required")
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        problems.append(f"{name} must be a number (got {value!r})")
        return None
    if math.isnan(v) or math.isinf(v):
        problems.append(f"{name} must be a finite number")
        return None
    if integer and v != int(v):
        problems.append(f"{name} must be a whole number (got {value!r})")
        return None
    lo, hi = LIMITS[name]
    if not lo <= v <= hi:
        problems.append(f"{name} must be between {lo:g} and {hi:g} (got {v:g})")
        return None
    return int(v) if integer else v


def validate_input(inp: TurbineInput, engine=None) -> ValidatedInput:
    """Check types, ranges and categorical values against the database. Raises InputValidationError."""
    engine = engine or get_engine()
    problems: list[str] = []
    rd = _num("rotor_diameter_m", inp.rotor_diameter_m, problems)
    hh = _num("hub_height_m", inp.hub_height_m, problems)
    yr = _num("online_year", inp.online_year, problems, integer=True)
    tn = _num("project_turbine_count", inp.project_turbine_count, problems, integer=True, required=False)
    lat = _num("latitude", inp.latitude, problems, required=False)
    lon = _num("longitude", inp.longitude, problems, required=False)
    if (lat is None) != (lon is None) and not any("latitude" in p or "longitude" in p for p in problems):
        problems.append("latitude and longitude must be given together")
    if inp.is_offshore not in (0, 1, True, False):
        problems.append(f"is_offshore must be 0 or 1 (got {inp.is_offshore!r})")
    if rd is not None and hh is not None and hh <= rd / 2:
        problems.append(f"hub_height_m ({hh:g}) must exceed the rotor radius ({rd / 2:g} m), "
                        "otherwise the blades would reach the ground")

    manu = (inp.manufacturer_name or "").strip() or None
    model = (inp.model_name or "").strip() or None
    state = (inp.state_code or "").strip().upper() or None
    manufacturer_id = model_id = region = None
    with engine.connect() as c:
        if manu:
            manufacturer_id = c.execute(text("SELECT manufacturer_id FROM manufacturer WHERE manufacturer_name = :m"),
                                        {"m": manu}).scalar()
            if manufacturer_id is None:
                problems.append(f"unknown manufacturer {manu!r} (must exist in the manufacturer table)")
        if model:
            if manu and manufacturer_id is None:
                pass  # already reported
            else:
                model_id = c.execute(text("""SELECT model_id FROM turbine_model
                                             WHERE model_name = :n AND manufacturer_id <=> :m"""),
                                     {"n": model, "m": manufacturer_id}).scalar()
                if model_id is None:
                    problems.append(f"turbine model {model!r} is not recorded for manufacturer {manu!r}"
                                    if manu else f"turbine model {model!r} not found without a manufacturer; "
                                                 "give its manufacturer")
        if state:
            region = c.execute(text("SELECT census_region FROM state WHERE state_code = :s"), {"s": state}).scalar()
            if region is None:
                problems.append(f"unknown state code {state!r}")
    if problems:
        raise InputValidationError(problems)

    values = TurbineInput(rd, hh, yr, tn, int(bool(inp.is_offshore)), manu, model, state, lat, lon)
    v = ValidatedInput(values, manufacturer_id, model_id, region)
    sel = load_selected_model(engine)
    r = sel.training_ranges
    if not r["rd_min"] <= rd <= r["rd_max"]:
        v.warnings.append(f"rotor diameter {rd:g} m is outside the training range "
                          f"{r['rd_min']:g}–{r['rd_max']:g} m; tree models cannot extrapolate")
    if not r["hh_min"] <= hh <= r["hh_max"]:
        v.warnings.append(f"hub height {hh:g} m is outside the training range {r['hh_min']:g}–{r['hh_max']:g} m")
    if not r["yr_min"] <= yr <= r["yr_max"]:
        v.warnings.append(f"year {yr} is outside the training range {r['yr_min']:.0f}–{r['yr_max']:.0f}")
    if tn is None:
        v.warnings.append("project_turbine_count not given: the model's median imputer fills it")
    if lat is None:
        v.warnings.append("coordinates not given: the model's median imputer fills latitude/longitude")
    if state is None and not values.is_offshore:
        v.warnings.append("no state given: census_region is treated as 'Unknown'")
    if model and "model_name" not in sel.features:
        v.warnings.append(f"model name is stored with the prediction but not used by the selected "
                          f"{sel.feature_set!r} model (t_model excluded to avoid target leakage)")
    return v


def feature_frame(v: ValidatedInput, features: list[str]) -> pd.DataFrame:
    """One-row DataFrame with exactly the columns the fitted pipeline expects (raw, un-encoded).

    Encoding / imputation are NOT done here - the saved pipeline does them."""
    x = v.values
    raw = {"rotor_diameter_m": x.rotor_diameter_m, "hub_height_m": x.hub_height_m, "online_year": x.online_year,
           "project_turbine_count": x.project_turbine_count, "is_offshore": x.is_offshore,
           "latitude": x.latitude, "longitude": x.longitude, "manufacturer_name": x.manufacturer_name,
           "census_region": v.census_region, "model_name": x.model_name}
    unknown = set(features) - set(raw)
    if unknown:
        raise ModelIntegrityError(f"model expects inputs the service cannot supply: {sorted(unknown)}")
    return prepare_features(pd.DataFrame([{f: raw[f] for f in features}]))


# ------------------------------------------------------------------ predict + persist
def predict(inp: TurbineInput, save: bool = True, source: str = "api", engine=None) -> PredictionResult:
    engine = engine or get_engine()
    sel = load_selected_model(engine)
    v = validate_input(inp, engine)
    X = feature_frame(v, sel.features)
    y = float(sel.pipeline.predict(X)[0])
    if not math.isfinite(y) or y < 0:
        raise ModelIntegrityError(f"model returned an invalid prediction: {y}")
    fv = {k: (None if (isinstance(val, float) and math.isnan(val)) else
              (val.item() if isinstance(val, np.generic) else val)) for k, val in X.iloc[0].items()}
    result = PredictionResult(round(y, 1), sel.model_run_id, sel.model_name, fv, v.warnings)
    if save:
        x = v.values
        payload = {"source": source, "session_id": sel.session_id, "model_name": sel.model_name,
                   "feature_set": sel.feature_set, "feature_vector": fv,
                   "user_input": {"manufacturer_name": x.manufacturer_name, "model_name": x.model_name,
                                  "state_code": x.state_code}, "warnings": v.warnings}
        with engine.begin() as c:
            res = c.execute(text("""INSERT INTO prediction (model_run_id, rotor_diameter_m, hub_height_m, online_year,
                                      turbine_count, manufacturer_id, model_id, state_code, is_offshore, latitude,
                                      longitude, predicted_capacity_kw, input_json)
                                    VALUES (:run, :rd, :hh, :yr, :tn, :mid, :moid, :st, :off, :lat, :lon, :y, :js)"""),
                            {"run": sel.model_run_id, "rd": x.rotor_diameter_m, "hh": x.hub_height_m,
                             "yr": x.online_year, "tn": x.project_turbine_count, "mid": v.manufacturer_id,
                             "moid": v.model_id, "st": x.state_code, "off": x.is_offshore, "lat": x.latitude,
                             "lon": x.longitude, "y": y, "js": json.dumps(payload)})
            result.prediction_id = int(res.lastrowid)
            result.created_at = c.execute(text("SELECT created_at FROM prediction WHERE prediction_id = :i"),
                                          {"i": result.prediction_id}).scalar()
    return result


# ------------------------------------------------------------------ history
_HISTORY_SQL = """
SELECT p.prediction_id, p.created_at, p.model_run_id, r.model_name AS ml_model, r.session_id,
       p.rotor_diameter_m, p.hub_height_m, p.online_year, p.turbine_count, p.is_offshore,
       m.manufacturer_name, tm.model_name AS turbine_model, p.state_code, p.latitude, p.longitude,
       ROUND(p.predicted_capacity_kw, 1) AS predicted_capacity_kw,
       JSON_UNQUOTE(JSON_EXTRACT(p.input_json, '$.source')) AS source
FROM prediction p
JOIN      ml_model_run  r  ON r.model_run_id    = p.model_run_id
LEFT JOIN manufacturer  m  ON m.manufacturer_id = p.manufacturer_id
LEFT JOIN turbine_model tm ON tm.model_id       = p.model_id
"""


def list_predictions(manufacturer: str | None = None, turbine_model: str | None = None,
                     date_from: date | datetime | None = None, date_to: date | datetime | None = None,
                     source: str | None = None, limit: int = 200, engine=None) -> pd.DataFrame:
    """Prediction history, newest first, with optional filters (all parameterised SQL)."""
    engine = engine or get_engine()
    where, params = [], {"limit": int(limit)}
    if manufacturer:
        where.append("m.manufacturer_name = :manu")
        params["manu"] = manufacturer
    if turbine_model:
        where.append("tm.model_name = :tmodel")
        params["tmodel"] = turbine_model
    if date_from:
        where.append("p.created_at >= :dfrom")
        params["dfrom"] = date_from
    if date_to:   # inclusive end date
        where.append("p.created_at < :dto")
        params["dto"] = (pd.Timestamp(date_to) + pd.Timedelta(days=1)).normalize() \
            if isinstance(date_to, date) and not isinstance(date_to, datetime) else date_to
    if source:
        where.append("JSON_UNQUOTE(JSON_EXTRACT(p.input_json, '$.source')) = :src")
        params["src"] = source
    sql = _HISTORY_SQL + (" WHERE " + " AND ".join(where) if where else "") + \
        " ORDER BY p.created_at DESC, p.prediction_id DESC LIMIT :limit"
    with engine.connect() as c:
        return pd.read_sql(text(sql), c, params=params)


def get_prediction(prediction_id: int, engine=None) -> dict | None:
    """One stored prediction with its full input_json, or None if it does not exist."""
    engine = engine or get_engine()
    with engine.connect() as c:
        row = c.execute(text(_HISTORY_SQL.replace("JSON_UNQUOTE(JSON_EXTRACT(p.input_json, '$.source')) AS source",
                                                  "p.input_json") + " WHERE p.prediction_id = :i"),
                        {"i": int(prediction_id)}).mappings().first()
    if row is None:
        return None
    out = dict(row)
    out["input_json"] = json.loads(out["input_json"])
    return out


def compare_predictions(ids: list[int], engine=None) -> pd.DataFrame:
    """Side-by-side comparison: one column per prediction, one row per attribute."""
    engine = engine or get_engine()
    ids = [int(i) for i in ids]
    if not ids:
        return pd.DataFrame()
    params = {f"i{n}": i for n, i in enumerate(ids)}
    sql = _HISTORY_SQL + f" WHERE p.prediction_id IN ({', '.join(':' + k for k in params)}) ORDER BY p.prediction_id"
    with engine.connect() as c:
        df = pd.read_sql(text(sql), c, params=params)
    missing = set(ids) - set(df.prediction_id)
    if missing:
        raise KeyError(f"predictions not found: {sorted(missing)}")
    t = df.set_index("prediction_id").T
    t.columns = [f"#{c}" for c in t.columns]
    return t


def delete_predictions_by_source(source: str, engine=None) -> int:
    """Remove predictions created by a given source (used by tests to clean up after themselves)."""
    engine = engine or get_engine()
    with engine.begin() as c:
        return c.execute(text("DELETE FROM prediction WHERE JSON_UNQUOTE(JSON_EXTRACT(input_json, '$.source')) = :s"),
                         {"s": source}).rowcount
