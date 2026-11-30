# Final Submission Report

**Project:** Analysis and Prediction of Rated Capacity of Wind Turbines in the United States
**Course:** CS 51550 Database Systems · Sudheer Barri, Veda Pranay Medasani
**Report date:** 2026-11-29

This report separates three kinds of evidence:

| Label | Meaning |
|---|---|
| **LOCAL-DEV** | Run in the development checkout against the development database (MySQL 8.4.0, port 3307) |
| **CLEAN-INSTALL** | Run from a fresh copy of exactly the staged repository contents, a new virtual environment installed from `requirements.txt`, and a **new, empty MySQL 8.4.0 server** (port 3308). The development database was **not** used |
| **DOCKER** | **Not run.** Docker is not installed on the development machine. The Docker Compose setup has been reviewed but **has not been executed** |

---

## 1. Repository structure (104 files staged, about 32 MB)

```
.
├── README.md                     full documentation (16 sections, exact commands)
├── requirements.txt              pinned, tested package versions
├── docker-compose.yml            MySQL 8.4 service (reviewed, not executed)
├── .env.example                  configuration template (placeholder passwords only)
├── .gitignore                    excludes .env, .venv, caches, local DB files, non-selected models
├── .streamlit/config.toml        UI theme (no secrets)
├── app/                          Streamlit app: streamlit_app.py, common.py, views/ (6 pages)
├── src/wtdb/                     backend: config, db, ingest, audit, analytics, explorer, ml,
│                                 ml_figures, model_registry, prediction, model_info
├── sql/                          01_schema, 02_seed_reference, 03_views, 10_transform
│   └── analytics/                q01–q08 (10 .sql files)
├── scripts/                      init_db, load_data, register_model, train_models, predict (CLI),
│                                 run_analytics, ml_report, db_report, profile_dataset + 5 test suites
├── data/raw/uswtdb.csv           original USWTDB data (24.5 MB)
├── models/
│   ├── latest_session.json
│   └── session_002/              random_forest__design.joblib (selected, 4.9 MB),
│                                 manifest.json, registry.json
├── docs/                         phase 1–5 design docs, interpretations, screenshots/ (6 PNG),
│                                 reference/ (mid-project slides)
└── reports/                      phase 4–7 reports, test reports, figures/ (17 HTML charts),
                                  clean_install_log.txt, this file
```

**Not included:**
- `.env`, `.venv/`, `__pycache__/`, `.mysql-local/` (the local test server socket), and `.claude/` (local tool configuration).
- The **9 non-selected model files** from training session 2. Their metrics remain in `registry.json` and the reports, and `scripts/train_models.py` recreates them.

## 2. Security review of the staged files (LOCAL-DEV)

| Check | Result |
|---|---|
| `.env` staged? | **No** (git-ignored; `git status` shows only `.env.example`) |
| The real local MySQL password appears in any staged file | **No** (searched all staged files for the value) |
| Password / secret / API-key / token assignments with real values | **None** (only the `change-me-…` placeholders in `.env.example`) |
| Private keys (`BEGIN … PRIVATE KEY`) | **None** |
| Absolute personal paths (`/Users/…`, temp paths) in staged files | **None** (the clean-install log was sanitised to `<clean-clone>` / `<scratch>`) |
| Virtual environment, caches, database files | Not staged |
| Model files | Only `models/session_002/random_forest__design.joblib` |
| Credentials in code | None: all connection settings come from environment variables (`src/wtdb/config.py`). `test_integration.py` scans the code for this |

## 3. Trained model (selected Random Forest)

| Check | Result |
|---|---|
| File | `models/session_002/random_forest__design.joblib`, 5,147,494 bytes |
| SHA-256 | `ml_model_run.artifact_sha256` matches the file (checked by `register_model.py`, `prediction.load_selected_model()`, `test_ml.py` and `test_integration.py`) |
| Database record references the correct file | `ml_model_run` row 14: `artifact_path = models/session_002/random_forest__design.joblib`, `is_selected = 1`, feature list identical to the file's; `manifest.json` names the same model run |
| Works without retraining (CLEAN-INSTALL) | `register_model.py` verified the SHA-256 and that the `v_ml_training_set` SHA-256 equals the training data (`31de419f…`). It registered session 2 (10 runs, 1,671 split projects, **0 project ids remapped**). A second run reported "already registered: nothing to do". A prediction returned **2,819.4 kW**, the same value as in the development database |

## 4. Clean-machine test (CLEAN-INSTALL, full log: [`clean_install_log.txt`](clean_install_log.txt))

| Step | Command / action | Result |
|---|---|---|
| 1. Clone | `git checkout-index -a` of the staged index into an empty directory (the same files a `git clone` will receive) | 102 files; no `.env`, no venv. Added to the repository afterwards: this report, `clean_install_log.txt`, and a README correction of the FK/CHECK/index counts (documentation only) |
| 2. `.env` | `cp .env.example .env`; port and password set | done |
| 3. MySQL | **Docker not available.** A new MySQL 8.4.0 server was started on an empty data directory; `uswtdb` and `wtdb_app` were created the same way the Docker image does | empty server confirmed (only system schemas) |
| 4. Python | `python3 -m venv .venv`; `pip install -r requirements.txt` | all 9 pinned packages installed from PyPI |
| 5. Initialise | `python scripts/init_db.py` | 16 tables, 5 views created |
| 6. Load | `python scripts/load_data.py` | 75,727 rows read, 0 unparseable, 0 rejected, 151,652 values cleaned, 22.7 s |
| 6b. Load again | `python scripts/load_data.py` | 0 new / 0 changed / 0 inserted / 0 updated (idempotent) |
| 7. Verify records | `python scripts/db_report.py` | counts below; 0 orphans; project-key checks pass |
| 8. SQL analytics | `python scripts/run_analytics.py`; `predict.py analytics q06` | 10 queries / 8 questions; the generated report is **identical** to the committed one (apart from the timestamp line) |
| 9. Load model | `python scripts/register_model.py`; `predict.py model-info` | registered; CV R² 0.9506, test R² 0.9488 read from MySQL |
| 10. Predict | `predict.py predict …` (valid); `predict.py predict --rotor 150 --hub 60 --year 1900 --manufacturer Acme` (invalid) | valid: 2,819.4 kW, stored as #1. Invalid: 3 validation messages, exit code 2, nothing stored |
| 11. History | `predict.py history`; `predict.py show 1` | prediction #1 listed and retrieved |
| 12. Streamlit | `streamlit run app/streamlit_app.py --server.port 8502` | health endpoint `ok`; all **6 pages rendered in headless Chrome with 0 exceptions** |
| 13. Test suites | all five suites | see §5 |

**Database row counts (CLEAN-INSTALL, after all steps and tests):**

| Table | Rows | Table | Rows |
|---|---|---|---|
| stg_uswtdb_raw | 75,727 | ml_training_session | 1 |
| stg_turbine_clean | 75,727 | ml_split_project | 1,671 |
| state | 56 | ml_model_run | 10 |
| county | 712 | ml_model_metric | 40 |
| manufacturer | 62 | ml_feature_importance | 147 |
| turbine_model | 354 | prediction | 1 |
| project | 1,967 | ingestion_run | 6 (2 manual loads + 4 from `check_pipeline.py`) |
| turbine | 75,727 | data_quality_log | 135 |

**Views:** `v_turbine_detail` 75,727 · `v_project_summary` 1,967 · `v_ml_training_set` 72,047 · `v_capacity_by_year` 41 · `v_model_leaderboard` 10.

**Schema objects** (from `information_schema`): 18 foreign keys, 29 CHECK constraints, 28 secondary indexes, 0 orphan rows in any FK relationship.

## 5. Test suite results

| Suite | LOCAL-DEV (development DB, all 10 model files present) | CLEAN-INSTALL (fresh DB, shipped files only) | DOCKER |
|---|---|---|---|
| `check_pipeline.py` (ingestion) | **21/21 passed** | **21/21 passed** | not run |
| `test_analytics.py` (SQL analytics vs independent pandas recomputation) | **66/66 passed** | **66/66 passed** | not run |
| `test_ml.py` (split, leakage, metrics, persistence) | **82/82 passed** | **28/28 passed, 54 skipped**: the 6 file-based checks for each of the 9 non-selected model files, which are intentionally not distributed | not run |
| `test_integration.py` (DB ↔ model ↔ predictions ↔ analytics) | **57/57 passed** | **57/57 passed** | not run |
| `test_ui.py` (6 Streamlit pages, headless) | **46/46 passed** | **46/46 passed** | not run |
| **Total** | **272/272** | **218/218 run, 54 skipped** | |

Earlier, also LOCAL-DEV: `check_pipeline.py --rebuild` (2 additional destructive checks, drop and reload) passed in Phase 3, which brought that suite to 23/23. It was not repeated here because it drops all tables.

## 6. Model performance (training session 2, stored in MySQL)

| Model | `t_model` | CV R² | Test R² | Test RMSE (kW) | Test MAE (kW) |
|---|---|---|---|---|---|
| Mean baseline | no | −0.015 | −0.009 | 966.0 | 623.2 |
| Linear Regression | no | 0.824 | 0.870 | 347.2 | 254.6 |
| Decision Tree | no | 0.939 | 0.941 | 233.4 | 85.5 |
| **Random Forest (selected)** | no | **0.951** | **0.949** | **217.5** | **80.9** |
| Gradient Boosting | no | 0.946 | 0.960 | 191.6 | 99.9 |
| Linear Regression | yes | 0.969 | 0.935 | 246.0 | 40.5 |
| Decision Tree | yes | 0.942 | 0.974 | 155.3 | 30.8 |
| Random Forest | yes | 0.964 | 0.926 | 262.5 | 47.9 |
| Gradient Boosting | yes | 0.967 | 0.967 | 175.8 | 43.6 |

- **Split and selection:** the test set is 14,294 turbines in 335 held-out projects, with no project shared between train and test. The model was selected by grouped CV, never by the test set.
- **Selected model:** on onshore test turbines only, it reaches R² 0.972, RMSE 134.1 kW and MAE 72.7 kW.
- **Details:** [`phase5_ml_report.md`](phase5_ml_report.md).

## 7. Docker Compose review (DOCKER: reviewed, **not executed**)

| Item | Configuration | Assessment |
|---|---|---|
| Image | `mysql:8.4` (LTS) | same major/minor as the tested MySQL 8.4.0 |
| Initialisation | `MYSQL_ROOT_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` from `.env` (compose fails fast if they're missing); `utf8mb4` / `utf8mb4_0900_ai_ci` server defaults; `TZ=UTC` | The image creates the database and a user with ALL privileges on it only. That's the same privilege set used in CLEAN-INSTALL, where `init_db.py`, views and ingestion all worked without admin rights |
| Persistence | named volume `uswtdb_mysql_data:/var/lib/mysql` | survives `docker compose down`; `down -v` deletes it (documented) |
| Health check | `mysqladmin ping` every 5 s, 30 retries, 30 s start period | the README tells users to wait for `healthy` |
| Ports | `127.0.0.1:${MYSQL_PORT:-3306}:3306` | localhost only; port configurable through `.env`; port conflicts covered in Troubleshooting |
| Schema creation | done by `scripts/init_db.py` (not by `docker-entrypoint-initdb.d`) | the same path as the verified CLEAN-INSTALL |

Remaining risk: nothing Docker-specific has been observed running. Container start, the health check and the volume behaviour are **unverified**. The application-level steps that follow container start are verified (CLEAN-INSTALL).

## 8. Limitations

1. **Docker unverified.** Docker Compose has not been run on any machine. The instructor's Docker path follows the same application steps as the verified CLEAN-INSTALL, but the container itself is untested.
2. **Platform coverage.** Only macOS (arm64) with Python 3.13.5 and MySQL 8.4.0 was tested. Windows and Linux, and MySQL 8.0, weren't tested. Python 3.11+ is required by the pinned pandas/NumPy versions.
3. **Exact package versions needed.** The shipped model is a scikit-learn 1.9.1 pickle, so other scikit-learn versions may refuse to load it; `requirements.txt` pins the exact version.
4. **Only the selected model is shipped.** In a fresh clone, `ml_report.py` and 54 checks of `test_ml.py` need `scripts/train_models.py` (about 10 minutes) to recreate the other 9 model files. The committed reports already contain their results.
5. **Model limitations** (Phase 5):
   - one random project-level split, not a time-ordered one;
   - tree models can't extrapolate beyond the largest training turbines (offshore turbines above 11 MW are under-predicted);
   - rare manufacturers and models fall into an "infrequent" category.
6. **Interpretation text is static.** The written interpretations (Phases 4–5) describe the current dataset and training session. Tables, metrics and charts are always computed live.
7. **Network needed to view charts.** The HTML reports and charts load plotly.js from a CDN.

## 9. GitHub submission instructions

The repository has been initialised (`git init -b main`) and all files are staged. **No commit has been made yet**; it waits for your review of the staged file list.

1. Review and commit (run from the project folder):

   ```bash
   git status
   ```

   ```bash
   git commit -F- <<'EOF'
   <commit message from the review>
   EOF
   ```

2. Create an **empty** repository on GitHub (no README, .gitignore or licence, so the first push doesn't conflict). Private is recommended until grading, with the instructor added as a collaborator.
3. Connect and push:

   ```bash
   git remote add origin https://github.com/<your-account>/<repository-name>.git
   ```

   ```bash
   git push -u origin main
   ```

4. **Sizes:** the largest file is the 24.5 MB CSV, under GitHub's 50 MB warning and 100 MB limit, so no Git LFS is needed. The total size is about 32 MB.
5. **Verify on GitHub:**
   - the README renders, including the Mermaid diagrams and screenshots;
   - `data/raw/uswtdb.csv` and `models/session_002/random_forest__design.joblib` are present;
   - `.env` is **absent**.
6. **Share the instructions:** the instructor follows README §11–§15:

   ```text
   clone → venv + pip install -r requirements.txt → cp .env.example .env → docker compose up -d
   → init_db.py → load_data.py → register_model.py → streamlit run app/streamlit_app.py
   ```
