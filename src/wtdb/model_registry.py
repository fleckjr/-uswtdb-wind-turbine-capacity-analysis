"""Export / import a training session's MySQL records so a trained model can be
used on another machine WITHOUT retraining.

The repository ships the selected model file plus ``registry.json``: the rows of
ml_training_session, ml_split_project, ml_model_run, ml_model_metric and
ml_feature_importance for that session. ``import_session`` writes them into a
freshly loaded database after verifying that

  * the database contains exactly the training data the model was trained on
    (SHA-256 of v_ml_training_set rows == session.training_data_sha256),
  * every split project exists (matched by its derived project_key),
  * the selected model file exists and its SHA-256 matches the record,
  * any other model file that is present also matches (absent ones are allowed:
    only the selected model is distributed).

IDs (session_id, model_run_id) are preserved so the shipped manifest.json stays
consistent. The import is idempotent and runs in one transaction.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import bindparam, text

from .config import PROJECT_ROOT
from .db import get_engine
from .ml import data_sha256, load_training_data

FORMAT = 1
SESSION_COLS = ["session_id", "started_at", "finished_at", "status", "training_view", "training_data_sha256",
                "n_rows", "n_projects", "split_strategy", "test_size", "cv_folds", "random_seed", "n_train_rows",
                "n_test_rows", "n_train_projects", "n_test_projects"]
RUN_COLS = ["model_run_id", "session_id", "model_name", "algorithm", "feature_set", "features", "hyperparameters",
            "param_grid", "random_seed", "fit_seconds", "artifact_path", "artifact_sha256", "library_versions",
            "trained_at", "is_selected"]


def _plain(v):
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, Decimal):
        return float(v)
    return v


def export_session(session_id: int, out_path: Path, engine=None) -> dict:
    engine = engine or get_engine()
    with engine.connect() as c:
        sess = c.execute(text(f"SELECT {', '.join(SESSION_COLS)} FROM ml_training_session WHERE session_id=:s"),
                         {"s": session_id}).mappings().one()
        split = c.execute(text("""SELECT sp.project_id, p.project_key, sp.split, sp.n_turbines
                                  FROM ml_split_project sp JOIN project p USING (project_id)
                                  WHERE sp.session_id=:s ORDER BY sp.project_id"""), {"s": session_id}).mappings().all()
        runs = c.execute(text(f"SELECT {', '.join(RUN_COLS)} FROM ml_model_run WHERE session_id=:s ORDER BY model_run_id"),
                         {"s": session_id}).mappings().all()
        out_runs = []
        for r in runs:
            d = {k: _plain(v) for k, v in r.items()}
            for k in ("features", "hyperparameters", "param_grid", "library_versions"):
                d[k] = json.loads(d[k]) if isinstance(d[k], str) else d[k]
            d["metrics"] = [dict(m) for m in c.execute(text(
                "SELECT split, r2, rmse_kw, mae_kw FROM ml_model_metric WHERE model_run_id=:r ORDER BY split"),
                {"r": r["model_run_id"]}).mappings()]
            d["importances"] = [dict(m) for m in c.execute(text(
                """SELECT feature_name, method, importance, importance_std FROM ml_feature_importance
                   WHERE model_run_id=:r ORDER BY method, feature_name"""), {"r": r["model_run_id"]}).mappings()]
            out_runs.append(d)
    doc = {"format": FORMAT, "exported_at": datetime.now().isoformat(timespec="seconds"),
           "session": {k: _plain(v) for k, v in sess.items()},
           "split_projects": [dict(s) for s in split], "model_runs": out_runs}
    out_path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return doc


def import_session(path: Path, engine=None, log=print) -> dict:
    engine = engine or get_engine()
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("format") != FORMAT:
        raise ValueError(f"unsupported registry format {doc.get('format')}")
    sess, runs = doc["session"], doc["model_runs"]
    sid = sess["session_id"]

    # 1. model files
    selected = [r for r in runs if r["is_selected"]]
    if len(selected) != 1:
        raise ValueError("registry must contain exactly one selected model")
    present = []
    for r in runs:
        f = PROJECT_ROOT / r["artifact_path"]
        if f.exists():
            if hashlib.sha256(f.read_bytes()).hexdigest() != r["artifact_sha256"]:
                raise ValueError(f"SHA-256 mismatch for {r['artifact_path']}")
            present.append(r["artifact_path"])
        elif r["is_selected"]:
            raise FileNotFoundError(f"selected model file missing: {r['artifact_path']}")
    log(f"model files verified (SHA-256): {', '.join(Path(p).name for p in present)}")

    # 2. training data identical to what the model was trained on
    sha = data_sha256(load_training_data(engine))
    if sha != sess["training_data_sha256"]:
        raise ValueError("v_ml_training_set differs from the data this model was trained on "
                         f"({sha[:12]}… != {sess['training_data_sha256'][:12]}…). Load data/raw/uswtdb.csv first.")
    log(f"training data verified: v_ml_training_set SHA-256 {sha[:16]}… matches the session")

    with engine.begin() as c:
        existing = c.execute(text("SELECT training_data_sha256 FROM ml_training_session WHERE session_id=:s"),
                             {"s": sid}).scalar()
        if existing is not None:
            if existing != sess["training_data_sha256"]:
                raise ValueError(f"session {sid} already exists with different data")
            ids = {r[0] for r in c.execute(text("SELECT model_run_id FROM ml_model_run WHERE session_id=:s"), {"s": sid})}
            if ids != {r["model_run_id"] for r in runs}:
                raise ValueError(f"session {sid} already exists with different model runs")
            log(f"session {sid} is already registered: nothing to do")
            return {"session_id": sid, "imported": False}
        clash = c.execute(text("SELECT COUNT(*) FROM ml_model_run WHERE model_run_id IN :ids").bindparams(
            bindparam("ids", expanding=True)), {"ids": [r["model_run_id"] for r in runs]}).scalar()
        if clash:
            raise ValueError("model_run_id values already used by another session in this database")

        # 3. projects (matched by derived key, so the split is attached to the right projects)
        keymap = dict(c.execute(text("SELECT project_key, project_id FROM project")).all())
        missing = [s["project_key"] for s in doc["split_projects"] if s["project_key"] not in keymap]
        if missing:
            raise ValueError(f"{len(missing)} split projects not found in this database")
        remapped = sum(keymap[s["project_key"]] != s["project_id"] for s in doc["split_projects"])

        c.execute(text(f"INSERT INTO ml_training_session ({', '.join(SESSION_COLS)}, ingestion_run_id, error_message) "
                       f"VALUES ({', '.join(':' + k for k in SESSION_COLS)}, NULL, :note)"),
                  {**sess, "note": "registered from models/registry.json (trained elsewhere; no retraining)"})
        c.execute(text("INSERT INTO ml_split_project (session_id, project_id, split, n_turbines) VALUES (:s,:p,:sp,:n)"),
                  [{"s": sid, "p": keymap[s["project_key"]], "sp": s["split"], "n": s["n_turbines"]}
                   for s in doc["split_projects"]])
        c.execute(text("UPDATE ml_model_run SET is_selected = 0 WHERE is_selected = 1"))
        for r in runs:
            row = {k: r[k] for k in RUN_COLS}
            for k in ("features", "hyperparameters", "param_grid", "library_versions"):
                row[k] = None if row[k] is None else json.dumps(row[k])
            c.execute(text(f"INSERT INTO ml_model_run ({', '.join(RUN_COLS)}) VALUES ({', '.join(':' + k for k in RUN_COLS)})"), row)
            c.execute(text("INSERT INTO ml_model_metric (model_run_id, split, r2, rmse_kw, mae_kw) VALUES (:r,:s,:a,:b,:c)"),
                      [{"r": r["model_run_id"], "s": m["split"], "a": m["r2"], "b": m["rmse_kw"], "c": m["mae_kw"]}
                       for m in r["metrics"]])
            if r["importances"]:
                c.execute(text("""INSERT INTO ml_feature_importance (model_run_id, feature_name, method, importance,
                                  importance_std) VALUES (:r,:f,:m,:i,:s)"""),
                          [{"r": r["model_run_id"], "f": i["feature_name"], "m": i["method"], "i": i["importance"],
                            "s": i["importance_std"]} for i in r["importances"]])
    log(f"registered session {sid}: {len(runs)} model runs, {len(doc['split_projects'])} split projects "
        f"({remapped} project ids remapped), selected model run {selected[0]['model_run_id']} "
        f"({selected[0]['model_name']}, {selected[0]['feature_set']})")
    return {"session_id": sid, "imported": True, "runs": len(runs), "files_present": present}
