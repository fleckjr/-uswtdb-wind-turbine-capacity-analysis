# Phase 6: Database and Machine Learning Integration

Status: **complete and tested on live MySQL 8.4.0.** No schema change, no retraining, and every earlier test still passes.

| Test suite | Phase | Result |
|---|---|---|
| `scripts/check_pipeline.py` | 3: ingestion | **21/21** passed (the 2 destructive `--rebuild` checks are opt-in) |
| `scripts/test_analytics.py` | 4: SQL analytics | **66/66** passed |
| `scripts/test_ml.py` | 5: ML pipeline | **82/82** passed |
| `scripts/test_integration.py` | **6: integration** | **57/57** passed. Details: [`integration_tests.md`](integration_tests.md) |

## 1. Architecture and data flow

```mermaid
flowchart LR
    CSV[(data/raw/uswtdb.csv)] -->|ingest.py: verbatim text| STG[stg_uswtdb_raw]
    STG -->|10_transform.sql: clean + upsert| CORE[(Core 3NF tables<br/>turbine, project, model,<br/>manufacturer, county, state)]
    CORE --> V1[v_turbine_detail / v_project_summary<br/>v_capacity_by_year]
    CORE --> V2[v_ml_training_set]
    V1 -->|sql/analytics/*.sql| AN[analytics.py<br/>DataFrames + Plotly]
    V2 -->|ml.py: project-level split, CV| TR[train_models.py]
    TR -->|metrics, importances, split| MLDB[(ml_training_session, ml_split_project,<br/>ml_model_run, ml_model_metric,<br/>ml_feature_importance)]
    TR -->|joblib Pipeline + manifest| ART[models/session_002/]
    MLDB -->|is_selected, SHA-256, features| PS[prediction.py]
    ART --> PS
    USER([user inputs]) --> PS
    CORE -->|validate manufacturer / model / state| PS
    PS -->|INSERT| PRED[(prediction)]
    PRED -->|list / get / compare| PS
    MLDB --> MI[model_info.py]
    ENV[.env] --> DB[db.get_engine<br/>one SQLAlchemy engine]
    DB -.-> AN & TR & PS & MI
```

- **One connection configuration:** every module (`ingest`, `analytics`, `ml`, `prediction`, `model_info`) calls `wtdb.db.get_engine()`. That function builds a single SQLAlchemy engine from the environment variables in `.env` (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`). A test confirms all modules share the same engine object, and another scans `src/` and `scripts/` for hard-coded connection strings or passwords (none found).
- **Analytics path:** SQL files → `analytics.run_query` → MySQL → DataFrame → Plotly. There's no Python-side computation of results. Phase 6 added `run_question(qid)` and `list_questions()` to the existing module for single-question use.
- **Prediction path:** user inputs → validation against MySQL reference tables → one-row frame of *raw* features → the **saved Phase 5 Pipeline** (its own imputers, one-hot encoders and Random Forest) → kW → `INSERT INTO prediction`.
- **Model information path:** `ml_model_run` ⋈ `ml_training_session` ⋈ `ml_model_metric` ⋈ `ml_feature_importance`. All figures are read from MySQL.

## 2. New code (existing modules reused, nothing rebuilt)

| File | Purpose |
|---|---|
| `src/wtdb/prediction.py` | load and verify the selected model; validate inputs; predict; persist; history (list/filter/get/compare) |
| `src/wtdb/model_info.py` | selected model, session, CV/test metrics, feature importances, session leaderboard |
| `src/wtdb/analytics.py` (+2 helpers) | `run_question`, `list_questions` on top of the existing query loader |
| `scripts/predict.py` | command-line front end: `predict`, `history`, `show`, `compare`, `model-info`, `analytics` |
| `scripts/test_integration.py` | 57 integration checks; writes `reports/integration_tests.md` |

## 3. Model loading and integrity checks

`load_selected_model()` loads the model flagged `ml_model_run.is_selected = 1`: **model run 14, Random Forest, `design` features, session 2**, file `models/session_002/random_forest__design.joblib`. It refuses to serve predictions unless all of these hold:

1. exactly one model is selected in MySQL;
2. the file exists and its **SHA-256 matches** `ml_model_run.artifact_sha256`;
3. the feature list inside the file equals `ml_model_run.features`, and none of them is a prohibited leakage feature (Phase 5 guard reused);
4. `manifest.json` names the same `selected_model.model_run_id` and documents every required input.

The training-data ranges (rotor 14–220 m, hub 22.8–137.5 m, years 1984–2025) are read from `v_ml_training_set` and used for extrapolation warnings.

## 4. Input validation

| Input | Rule | On failure |
|---|---|---|
| rotor diameter, hub height, year | required, numeric, finite; 5–300 m, 10–300 m, 1975–2050; year must be a whole number | rejected |
| hub height vs rotor | hub height must exceed the rotor radius (true for every training turbine; minimum clearance 7 m) | rejected |
| turbine count, latitude/longitude | optional; 1–1000, valid degrees; latitude and longitude must be given together | rejected if invalid; if missing, **the pipeline's own median imputer** fills them and a warning is returned |
| manufacturer | must exist in `manufacturer` (FK) | rejected |
| turbine model | must be recorded for that manufacturer in `turbine_model` | rejected |
| state | must exist in `state`; mapped to `census_region` from the `state` table | rejected |
| offshore | 0 or 1 | rejected |
| inside limits but outside the training range | e.g. rotor > 220 m | **predicted with a warning** (trees cannot extrapolate) |

- **All problems are reported together** in one `InputValidationError`, and nothing is written to MySQL.
- **Not re-implemented:** the service never builds an encoder, scaler or imputer (the test checks the source code). Rare or unseen categories go to the encoder's existing "infrequent" bucket.
- **`t_model`:** the turbine model is validated and stored with the prediction but not used by the selected model, since `t_model` was excluded to avoid leakage. A warning says so.

## 5. Prediction persistence and history (existing `prediction` table, no schema change)

| Stored in `prediction` | Source |
|---|---|
| `prediction_id` | AUTO_INCREMENT primary key |
| `model_run_id` | FK to `ml_model_run`: which model produced it |
| `rotor_diameter_m`, `hub_height_m`, `online_year`, `turbine_count`, `is_offshore`, `latitude`, `longitude` | user inputs (validated) |
| `manufacturer_id`, `model_id`, `state_code` | FKs resolved from the user's names |
| `predicted_capacity_kw` | model output (kW) |
| `created_at` | timestamp (DATETIME(3)) |
| `input_json` | exact feature vector sent to the model, the user's raw names, warnings, session and source |

History functions use parameterised SQL joined to `ml_model_run`, `manufacturer` and `turbine_model`:

- `list_predictions(manufacturer=, turbine_model=, date_from=, date_to=, source=, limit=)`: newest first; the end date is inclusive;
- `get_prediction(id)`: one prediction with its parsed `input_json`, or `None`;
- `compare_predictions([ids])`: attributes as rows, one column per prediction; raises `KeyError` for unknown ids.

## 6. Actual demonstration output

Two predictions were stored through the CLI (ids 7 and 8; ids 1–6 were created and deleted by the integration tests). Full transcript: [`phase6_demo_output.txt`](phase6_demo_output.txt).

```
$ python scripts/predict.py predict --rotor 127 --hub 89 --year 2021 --manufacturer "GE Wind" --model GE2.8-127 --state TX --turbines 100 --lat 32.5 --lon -100.4
predicted rated capacity: 2,819.4 kW (model run 14, Random Forest)
stored as prediction #7 at 2026-11-29 18:08:25.037000

$ python scripts/predict.py predict --rotor 77 --hub 80 --year 2008 --manufacturer "GE Wind" --model GE1.5-77 --state IA --turbines 50 --lat 42.0 --lon -94.0
predicted rated capacity: 1,500.0 kW (model run 14, Random Forest)
stored as prediction #8 at 2026-11-29 18:08:26.087000

$ python scripts/predict.py predict --rotor 150 --hub 60 --year 2030 --manufacturer Acme --state ZZ
invalid input:
  - hub_height_m (60) must exceed the rotor radius (75 m), otherwise the blades would reach the ground
  - unknown manufacturer 'Acme' (must exist in the manufacturer table)
  - unknown state code 'ZZ'
```

The two real models used here are rated 2,800 kW (GE2.8-127) and 1,500 kW (GE1.5-77). The model predicted 2,819.4 kW and 1,500.0 kW. The model name itself was not a model input.

`python scripts/predict.py model-info` (all values read from MySQL):

```
selected model : Random Forest (RandomForestRegressor, feature set 'design')
model run / session : 14 / 2
training data  : 57,753 turbines in 1,336 projects; test 14,294 turbines in 335 projects
CV R²          : 0.9506 ± 0.0322  (5-fold grouped)
test R² / RMSE / MAE : 0.9488 / 217.5 kW / 80.9 kW
top permutation importances: rotor_diameter_m 1.055, hub_height_m 0.114, manufacturer_name 0.062
```

## 7. Integration test coverage (57 checks, all passed)

| Area | What is verified |
|---|---|
| Database connectivity (5) | `SELECT 1`; connected schema = `MYSQL_DATABASE`; one shared engine across all modules; no hard-coded credentials; `.env` git-ignored |
| Model loading (6) | loads the `is_selected` run; it's the Random Forest in `models/session_002/`; manifest agrees and documents every input; no prohibited features; full Pipeline (`pre` + `model`); cached once per process |
| Prediction generation (5) | **service predictions equal direct pipeline predictions on 25 real held-out test turbines** (max difference 0.05 kW, from rounding to 0.1 kW); finite non-negative kW; missing optional inputs imputed with warnings; out-of-range inputs warned; rare manufacturer handled |
| Correct preprocessing (3) | the service's raw input passed through the fitted preprocessor gives **the same encoded vector** as the training row; exact column order; no encoder/scaler/imputer constructed in the service |
| Persistence (7) | one row per saved prediction; all characteristics read back exactly; prediction, model run and timestamp correct; FKs resolved; `input_json` = feature vector; joins to `ml_model_run`; `save=False` stores nothing |
| History (7) | newest-first listing; filters by manufacturer, model and date (inclusive end date); comparison table; unknown id → `None`; comparing a missing id → `KeyError` |
| SQL analytics + model info (7) | 8 questions; all 10 query files run on live MySQL; results match live `COUNT(*)`; all charts build; model metrics equal `ml_model_metric`; importances from `ml_feature_importance`; leaderboard has 10 runs |
| Invalid input (16) | 13 invalid cases rejected with the right message (negative, non-numeric, NaN, missing, out of range, fractional year, hub below rotor radius, zero turbines, offshore=2, latitude without longitude, unknown manufacturer, wrong manufacturer's model, unknown state); nothing stored; multiple problems reported together; whitespace/lower-case input normalised |
| Cleanup (1) | test predictions removed; pre-existing history untouched |

## 8. How to run

```bash
python scripts/predict.py model-info
```

```bash
python scripts/predict.py predict --rotor 127 --hub 89 --year 2021 --manufacturer "GE Wind" --state TX --turbines 100 --lat 32.5 --lon -100.4
```

```bash
python scripts/predict.py history --manufacturer "GE Wind" --from 2026-11-01
```

```bash
python scripts/test_integration.py
```

## 9. Notes and limitations

- **One model at a time:** predictions use whichever single model is selected in MySQL. Retraining (`train_models.py`) creates a new session and moves the selection, and every stored prediction keeps the `model_run_id` that produced it.
- **Coordinates are optional:** a user who omits them gets the training median from the pipeline's imputer. That's a neutral default, not a location-specific estimate, and a warning says so.
- **Extrapolation:** predictions above the largest training ratings, e.g. offshore turbines over 220 m, are flagged but will be under-estimated (Phase 5 §7).
- **Model files:** the `.joblib` files are git-ignored. On a fresh clone, run `train_models.py` first, or commit the 4.9 MB selected model in Phase 8. The integrity check fails clearly if the file is missing or different.
