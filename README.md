# Analysis and Prediction of Rated Capacity of Wind Turbines in the United States

**CS 51550 Database Systems: database-driven analysis and prediction system**
Sudheer Barri · Veda Pranay Medasani

A MySQL-centred system built on the **United States Wind Turbine Database (USWTDB)**:

- A normalised relational database.
- A reproducible, idempotent ingestion pipeline.
- SQL analytical queries.
- A machine-learning model that predicts turbine rated capacity, with its results stored back in MySQL.
- A Streamlit web application that ties these together.

---

## Contents
1. [Project overview](#1-project-overview)
2. [Research question](#2-research-question)
3. [Architecture](#3-architecture)
4. [Technologies](#4-technologies)
5. [Database design and ER diagram](#5-database-design-and-er-diagram)
6. [Dataset](#6-dataset)
7. [SQL analytical capabilities](#7-sql-analytical-capabilities)
8. [Machine-learning methodology](#8-machine-learning-methodology)
9. [Model performance](#9-model-performance)
10. [Application screenshots](#10-application-screenshots)
11. [Installation](#11-installation)
12. [Database initialisation](#12-database-initialisation)
13. [Data loading](#13-data-loading)
14. [Application launch](#14-application-launch)
15. [Testing](#15-testing)
16. [Troubleshooting](#16-troubleshooting)

Additional documentation is in `docs/` (design decisions per phase) and `reports/` (generated results and test reports). The final verification report is [`reports/final_submission_report.md`](reports/final_submission_report.md).

---

## 1. Project overview

| Component | What it does | Where |
|---|---|---|
| Relational database | 16 tables (staging, 3NF core, ML results), 5 views, 18 foreign keys, 29 CHECK constraints, 28 secondary indexes | `sql/01_schema.sql`, `sql/03_views.sql` |
| Ingestion pipeline | CSV → verbatim staging → SQL cleaning → core tables. One transaction per run, idempotent, data-quality log | `src/wtdb/ingest.py`, `sql/10_transform.sql` |
| SQL analytics | 8 analytical questions as plain `.sql` files, executed live, with Plotly charts | `sql/analytics/`, `src/wtdb/analytics.py` |
| Machine learning | Project-level split; 4 regression models (plus a baseline), each trained with and without `t_model`; results stored in MySQL | `src/wtdb/ml.py`, `scripts/train_models.py` |
| Prediction service | Validates inputs against MySQL, uses the saved model pipeline, stores every prediction | `src/wtdb/prediction.py` |
| Web application | Six pages: Dashboard, Database Explorer, SQL Analytics, Model Performance, Capacity Prediction, Prediction History | `app/` |
| Tests | 5 automated suites (272 checks) | `scripts/check_pipeline.py`, `scripts/test_*.py` |

## 2. Research question

> **What turbine design and project characteristics are associated with the rated capacity of wind turbines in the United States?**

The target variable is `t_cap`, the turbine's rated capacity in kW. The data is observational, so results describe *associations*, not causes.

## 3. Architecture

```mermaid
flowchart LR
    CSV[(data/raw/uswtdb.csv)] -->|ingest.py: verbatim text| STG[stg_uswtdb_raw]
    STG -->|10_transform.sql: clean, validate, upsert| CORE[(3NF core tables)]
    CORE --> VIEWS[5 views]
    VIEWS -->|sql/analytics/*.sql| AN[analytics.py + Plotly]
    VIEWS -->|v_ml_training_set| ML[ml.py: project-level split, grouped CV]
    ML -->|metrics, importances, split| MLDB[(ML tables)]
    ML -->|joblib pipeline + manifest| MODEL[models/session_002/]
    MODEL --> PRED[prediction.py]
    MLDB --> PRED
    CORE -->|validate manufacturer / model / state| PRED
    PRED -->|INSERT| PT[(prediction)]
    AN & PRED & MLDB & CORE --> UI[Streamlit app]
    ENV[.env] --> ENG[db.get_engine: one SQLAlchemy engine]
```

- **One connection configuration:** every component uses the same SQLAlchemy engine, configured only from environment variables (`.env`).
- **SQL first:** the database does the cleaning, joining, grouping and analytics.
- **Python's role:** it orchestrates these steps, trains the model, and renders results.

## 4. Technologies

| Area | Technology (tested version) |
|---|---|
| Database | MySQL 8.4 LTS (Docker image `mysql:8.4`; tested locally with MySQL 8.4.0) |
| Language | Python 3.13.5 (3.12 or newer required: the pinned NumPy 2.5.5 needs Python ≥ 3.12) |
| DB access | SQLAlchemy 2.0.58 + MySQL Connector/Python 26.10.0 |
| Data / ML | pandas 3.1.1, NumPy 2.5.5, scikit-learn 1.9.1, joblib 1.6.0 |
| Charts / UI | Plotly 7.2.0, Streamlit 1.67.0 |
| Reproducibility | `requirements.txt` with exact versions, Docker Compose, `.env` |

## 5. Database design and ER diagram

```mermaid
erDiagram
    STATE ||--o{ COUNTY : contains
    COUNTY |o--o{ TURBINE : "located in"
    PROJECT ||--|{ TURBINE : groups
    MANUFACTURER |o--o{ TURBINE_MODEL : produces
    TURBINE_MODEL |o--o{ TURBINE : "instance of"
    INGESTION_RUN ||--o{ STG_USWTDB_RAW : loads
    INGESTION_RUN ||--o{ DATA_QUALITY_LOG : records
    ML_TRAINING_SESSION ||--|{ ML_SPLIT_PROJECT : "train/test per project"
    PROJECT ||--o{ ML_SPLIT_PROJECT : assigned
    ML_TRAINING_SESSION ||--|{ ML_MODEL_RUN : trains
    ML_MODEL_RUN ||--|{ ML_MODEL_METRIC : "evaluated by"
    ML_MODEL_RUN ||--o{ ML_FEATURE_IMPORTANCE : "explained by"
    ML_MODEL_RUN ||--o{ PREDICTION : produced
    MANUFACTURER |o--o{ PREDICTION : input
    TURBINE_MODEL |o--o{ PREDICTION : input
    STATE |o--o{ PREDICTION : input

    STATE { char2 state_code PK }
    COUNTY { char5 county_fips PK }
    PROJECT { int project_id PK  char64 project_key UK }
    MANUFACTURER { smallint manufacturer_id PK }
    TURBINE_MODEL { smallint model_id PK  varchar model_key UK }
    TURBINE { int case_id PK  int project_id FK  smallint model_id FK  char5 county_fips FK }
    ML_MODEL_RUN { int model_run_id PK  int session_id FK }
    PREDICTION { bigint prediction_id PK  int model_run_id FK }
```

**Key design decisions** (details in [`docs/phase2_schema_design.md`](docs/phase2_schema_design.md) and [`docs/phase3_implementation.md`](docs/phase3_implementation.md)):

- **Projects.** USWTDB has **no official project identifier**.
  - A project is a *derived grouping key* (`p_name`, `p_year`, `p_tnum`, `p_cap`), stored as a NULL-safe SHA-256 `project_key` (UNIQUE).
  - The primary key is a generated surrogate, `project_id`.
  - 3 cross-state collisions (state centroids more than 50 km apart) are split by state, giving 1,967 projects.
- **Normalisation, decided by checking functional dependencies on the data:**
  - `county_fips → county, state`, so county and state get their own tables.
  - A model determines its manufacturer, so `turbine_model` references `manufacturer`.
  - Swept area is derived (π r²), so it isn't stored; views compute it.
  - Rated capacity is **not** determined by the model name (35 models are sold at several ratings), so it stays on `turbine`.
- **Constraints:** primary keys, foreign keys (`RESTRICT`), UNIQUE natural keys, CHECK constraints (ranges, retrofit consistency, FIPS format) and secondary indexes.
- **Views:**
  - `v_turbine_detail`: the fully joined record.
  - `v_project_summary`: reported vs present turbine counts.
  - `v_ml_training_set`: excludes leakage columns.
  - `v_capacity_by_year`.
  - `v_model_leaderboard`.

## 6. Dataset

| | |
|---|---|
| Source | U.S. Wind Turbine Database (USWTDB), ORNL Open Energy Data Portal; Hoen et al. (2020), *Scientific Data* 7, 31. Public-domain U.S. government data |
| File | `data/raw/uswtdb.csv`, included in the repository (24.5 MB, SHA-256 `e500025cc519…`) |
| Size | 75,727 turbines × 30 columns, one row per turbine |
| Target | `t_cap`, rated capacity in kW (50–13,000 kW; 3,282 turbines have none) |
| Missing values | `-9999` (numeric), `"missing"` (text) and empty strings are stored as NULL. Each cleaning action is counted in `data_quality_log` (151,652 values per load) |
| Leakage | `p_cap` ≈ `p_tnum` × `t_cap`; `t_rsa` = π(`t_rd`/2)²; `t_ttlh` = `t_hh` + `t_rd`/2. None of them is used as a predictor |

The raw file is never modified, and every row is also kept verbatim in `stg_uswtdb_raw`. To use a newer USWTDB release, download the CSV from <https://energy.usgs.gov/uswtdb/data/> and run `python scripts/load_data.py --csv <file>`.

## 7. SQL analytical capabilities

Each question is one `.sql` file in `sql/analytics/`, executed live, with an interactive chart. The full results and interpretations are in [`reports/phase4_analytics_report.md`](reports/phase4_analytics_report.md).

| # | Question | SQL concepts |
|---|---|---|
| Q1 | Average rated capacity by manufacturer | 3-table JOIN, GROUP BY, aggregates, scalar subquery |
| Q2 | Manufacturers with the highest average capacity | CTE, HAVING (≥ 100 turbines), `RANK()` window |
| Q3 | Capacity trend by installation year | view, `LAG()`, 3-year moving average |
| Q4 | Rotor diameter vs capacity | computed bins, Pearson r computed in SQL |
| Q5 | Capacity across states | 4-table JOIN, HAVING, conditional aggregation |
| Q6 | Offshore vs onshore | derived-label GROUP BY, `COUNT(DISTINCT)` |
| Q7 | Largest projects | view, correlated subqueries, `GROUP_CONCAT` |
| Q8 | Distribution of capacities | window running totals, exact quartiles with `ROW_NUMBER()` |

```bash
python scripts/run_analytics.py
```

This writes `reports/phase4_analytics_report.md` and `.html`, plus the charts in `reports/figures/`.

## 8. Machine-learning methodology

- **Data:** read **only from MySQL** (`v_ml_training_set`): 72,047 turbines in 1,671 projects.
- **Project-level split:**
  - `GroupShuffleSplit` by project: 80% train (57,753 turbines, 1,336 projects) and 20% test (14,294 turbines, 335 projects).
  - No project appears on both sides. This is enforced by the primary key of `ml_split_project` and checked by tests.
- **Model selection:** 5-fold `GroupKFold` cross-validation inside the training projects. The selection rule (best CV R² among models without `t_model`) never looks at the test set.
- **Models:** Linear Regression, Decision Tree, Random Forest and Gradient Boosting, plus a mean baseline. Each is trained on two feature sets:
  - `design`: rotor diameter, hub height, year, project turbine count, offshore flag, latitude/longitude, manufacturer, census region.
  - `design_plus_model`: the same, plus `t_model`.
- **Preprocessing** happens inside the saved scikit-learn pipeline: median imputation, one-hot encoding with an "infrequent" category for rare values, and scaling for the linear model.
- **Saved in MySQL:** sessions, the split, model runs, metrics (train / CV mean / CV sd / test) and feature importances (permutation, impurity, coefficients). Every user prediction is stored in `prediction`.
- **Shipped model:** only the **selected model** is distributed, `models/session_002/random_forest__design.joblib` (4.9 MB). It comes with `manifest.json` (required inputs, library versions) and `registry.json` (its MySQL records). `scripts/register_model.py` loads it into a fresh database **without retraining**, after verifying both the file's SHA-256 and that the loaded data is identical to the training data.

## 9. Model performance

All scores are on the same held-out test projects. Source: `ml_model_metric`, training session 2; full report: [`reports/phase5_ml_report.md`](reports/phase5_ml_report.md).

| Model | `t_model` | CV R² | Test R² | Test RMSE (kW) | Test MAE (kW) |
|---|---|---|---|---|---|
| Mean baseline | no | −0.015 | −0.009 | 966.0 | 623.2 |
| Linear Regression | no | 0.824 | 0.870 | 347.2 | 254.6 |
| Decision Tree | no | 0.939 | 0.941 | 233.4 | 85.5 |
| **Random Forest (selected)** | no | **0.951** | **0.949** | **217.5** | **80.9** |
| Gradient Boosting | no | 0.946 | 0.960 | 191.6 | 99.9 |
| Gradient Boosting | yes | 0.967 | 0.967 | 175.8 | 43.6 |

- **Accuracy:** 77% of test turbines are predicted within ±100 kW, and 93% within ±250 kW.
- **Offshore effect:** on onshore test turbines only, the selected model reaches R² 0.972 and RMSE 134 kW. 34 offshore 13 MW turbines in the test projects lie beyond the training range, and tree models can't extrapolate.
- **Feature importance:** rotor diameter dominates by far, followed by hub height, manufacturer, region and installation year.
- **`t_model`:** it improves accuracy for known turbine models because 89% of models have a single rating, so the name effectively identifies the target. It's worse for rare or unseen models, which is why the selected model excludes it.

## 10. Application screenshots

| | |
|---|---|
| **Dashboard** ![Dashboard](docs/screenshots/dashboard.png) | **Database Explorer** ![Explorer](docs/screenshots/explorer.png) |
| **SQL Analytics** ![SQL Analytics](docs/screenshots/sql_analytics.png) | **Model Performance** ![Model Performance](docs/screenshots/model_performance.png) |
| **Capacity Prediction** ![Prediction](docs/screenshots/prediction.png) | **Prediction History** ![History](docs/screenshots/history.png) |

---

## 11. Installation

**Prerequisites:** Git, **Python 3.12+** (tested with 3.13.5; `pip install` fails on 3.11 because NumPy 2.5.5 requires 3.12), and either **Docker Desktop** or your own **MySQL 8.0/8.4** server. If any of these are missing, **step 0** below installs them from the command line. From step 1 on, all commands run from the repository root.

Each step below has a **macOS / Linux** version (Terminal: zsh or bash) and a **Windows** version for **Command Prompt** (`cmd.exe`). Where only one block is shown, the command is the same on every platform, including Command Prompt.

**0. Install the tools.** This step is for a computer that has none of them yet; skip anything you already have. You need:
- Python 3.12 or newer;
- Git;
- a MySQL server, from one of two routes:
  - **Route A: Docker.** Docker runs MySQL for you. This is used in step 6, Option A.
  - **Route B: MySQL installed directly.** This is used in step 6, Option B.

Open the section for your system.

<details>
<summary><b>Windows: install everything from Command Prompt</b></summary>

Open **Command Prompt**: press Start, type `cmd` and press Enter. Every Windows command in this README is written for Command Prompt; PowerShell is not needed. The tools are installed with **winget**, which is built into Windows 11 and up-to-date Windows 10. Check that it is there:

```bat
winget --version
```

If you get `'winget' is not recognized`, install **App Installer** from the Microsoft Store, then open a new Command Prompt.

Install Python and Git:

```bat
winget install -e --id Python.Python.3.13
```

```bat
winget install -e --id Git.Git
```

**Route A: Docker.** Docker Desktop needs WSL 2. Open Command Prompt **as administrator** (right-click Command Prompt → *Run as administrator*) and run:

```bat
wsl --install
```

Restart the computer, then install Docker Desktop:

```bat
winget install -e --id Docker.DockerDesktop
```

Start **Docker Desktop** from the Start menu and wait until it says *Engine running*.

**Route B: MySQL installed directly.** The `--interactive` flag opens the installer window, so you can make the choices below:

```bat
winget install -e --id Oracle.MySQL --interactive
```

When **MySQL Configurator** opens:
- keep port **3306**;
- set a **root password** and note it down;
- keep *"Configure MySQL Server as a Windows Service"* with the service name **MySQL84**.

**Check the installation.** Close Command Prompt and open a new one, so it picks up the new programs. Then run:

```bat
py -3.13 --version
```

```bat
git --version
```

```bat
docker --version
```

The `docker` check applies to Route A only.

</details>

<details>
<summary><b>macOS: install everything from Terminal</b></summary>

Open **Terminal** (press Cmd+Space, type `Terminal`, press Enter). Install [Homebrew](https://brew.sh), the macOS package manager:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

When it finishes, run the two commands it prints under **"Next steps"**. They add `brew` to your PATH on Apple-silicon Macs. Then install Python and Git:

```bash
brew install python@3.13 git
```

**Route A: Docker.**

```bash
brew install --cask docker-desktop
```

```bash
open -a Docker
```

Wait until Docker Desktop shows *Engine running*.

**Route B: MySQL installed directly.**

```bash
brew install mysql@8.4
```

```bash
brew services start mysql@8.4
```

The [MySQL Community Server `.dmg`](https://dev.mysql.com/downloads/mysql/) is an alternative. It is what the development machine uses.

**Check the installation:**

```bash
python3.13 --version
```

```bash
git --version
```

```bash
docker --version
```

The `docker` check applies to Route A only.

</details>

<details>
<summary><b>Linux (Ubuntu 24.04 or newer): install everything from Terminal</b></summary>

```bash
sudo apt update
```

```bash
sudo apt install -y python3 python3-venv python3-pip git
```

**Route A: Docker.**

```bash
sudo apt install -y docker.io docker-compose-v2
```

```bash
sudo usermod -aG docker $USER
```

Log out and back in, so `docker` works without `sudo`.

**Route B: MySQL installed directly.**

```bash
sudo apt install -y mysql-server
```

**Check the installation.** `python3 --version` must report **3.12 or newer**:

```bash
python3 --version
```

```bash
git --version
```

Older releases have Python that is too old for this project: Ubuntu 22.04 has 3.10, and Debian 12 has 3.11. On Ubuntu 22.04, install 3.12 from the deadsnakes PPA:

```bash
sudo add-apt-repository ppa:deadsnakes/ppa
```

```bash
sudo apt install -y python3.12 python3.12-venv
```

Then use `python3.12` in place of `python3` in step 2.

</details>

**1. Clone the repository** (all platforms):

```bash
git clone https://github.com/fleckjr/-uswtdb-wind-turbine-capacity-analysis.git uswtdb-capacity
```

```bash
cd uswtdb-capacity
```

**2. Create the virtual environment.**

macOS / Linux:

```bash
python3 -m venv .venv
```

If `python3 --version` reports a version below 3.12, name the version explicitly instead: `python3.13 -m venv .venv` on macOS with Homebrew, or `python3.12 -m venv .venv` on Linux with the deadsnakes PPA.

Windows (Command Prompt). The `py` launcher selects the Python version; use `py -3.12` if you have 3.12 instead of 3.13:

```bat
py -3.13 -m venv .venv
```

**3. Activate it.** Do this in every new terminal before running the project.

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows (Command Prompt):

```bat
.venv\Scripts\activate.bat
```

Once the environment is active, the prompt starts with `(.venv)` and the command `python` points to the project's Python on every platform. All later steps therefore use `python`.

**4. Install the exact tested packages** (all platforms):

```bash
python -m pip install -r requirements.txt
```

**5. Create your local configuration.** `.env` is git-ignored and never committed.

macOS / Linux:

```bash
cp .env.example .env
```

Windows (Command Prompt):

```bat
copy .env.example .env
```

Edit `.env` and choose your own values for `MYSQL_PASSWORD` and `MYSQL_ROOT_PASSWORD`:
- **macOS:** `open -e .env`
- **Linux:** `nano .env`
- **Windows:** `notepad .env`

**6. Start MySQL**, using Option A or Option B.

**Option A: MySQL in Docker** (all platforms; Docker Desktop must be running on Windows and macOS):

```bash
docker compose up -d
```

```bash
docker compose ps
```

Wait until the `uswtdb-mysql` container shows `healthy`. The container creates the database `uswtdb` and the user from `.env`, with privileges on that database only. It's bound to `127.0.0.1:${MYSQL_PORT}`, and its data persists in the `uswtdb_mysql_data` volume.

**Option B: an existing MySQL 8 server.**

| | macOS | Linux | Windows |
|---|---|---|---|
| Install | Step 0, Route B: `brew install mysql@8.4`, or the [`.dmg`](https://dev.mysql.com/downloads/mysql/), which installs to `/usr/local/mysql` | Step 0, Route B: `sudo apt install -y mysql-server` | Step 0, Route B: `winget install -e --id Oracle.MySQL --interactive` |
| Start | Homebrew: `brew services start mysql@8.4`<br>`.dmg`: System Settings → MySQL → Start | `sudo systemctl start mysql` | Runs as the Windows service `MySQL84`, which starts automatically. Otherwise open Command Prompt **as administrator** and run `net start MySQL84` |
| Open the client | Homebrew: `$(brew --prefix mysql@8.4)/bin/mysql -u root` (root has no password at first)<br>`.dmg`: `/usr/local/mysql/bin/mysql -u root -p` | `sudo mysql` or `mysql -u root -p` | `"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" -u root -p` |

In the client, as a MySQL administrator, create an empty database and a user:

```sql
CREATE DATABASE uswtdb CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'wtdb_app'@'%' IDENTIFIED BY 'your-password';
GRANT ALL PRIVILEGES ON uswtdb.* TO 'wtdb_app'@'%';
```

Then set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER` and `MYSQL_PASSWORD` in `.env` to match. Use `MYSQL_HOST=127.0.0.1`.

> **Verification status:**
> - Docker isn't installed on the development machine, so **Option A has been reviewed but not executed**.
> - Steps 12–15 were verified end to end on **macOS**, from a fresh copy of the repository with a separate, empty MySQL 8.4 server (Option B). See `reports/final_submission_report.md`.
> - The **Windows** commands are standard equivalents and **have not been executed on a Windows machine**. The step 0 install commands (winget, Homebrew, apt) have not been run either; the package names were checked against the winget, Homebrew and Ubuntu package indexes. Every pinned package publishes Windows (win_amd64) wheels for Python 3.12 and 3.13, and the code reads and writes its files as UTF-8 with platform-independent paths.

## 12. Database initialisation

> **All platforms from here on.** With the virtual environment active, the commands in sections 12–15 are identical on macOS, Linux and Windows. On Windows, run them in Command Prompt exactly as written: the forward slashes in `scripts/…` and `app/…` are read by Python, which accepts them.

This creates all 16 tables, keys, constraints, indexes, reference data and the 5 views. It's safe to re-run; no table has to be created by hand.

```bash
python scripts/init_db.py
```

## 13. Data loading

Load the CSV. The load is idempotent: a second run changes nothing. It takes about 20 seconds.

```bash
python scripts/load_data.py
```

Register the shipped trained model in this database. This needs no retraining; it verifies the SHA-256 checksums and that the training data matches.

```bash
python scripts/register_model.py
```

Optionally, check the result. These print row counts, data quality, key and FIPS checks, the selected model's metrics, and a test prediction:

```bash
python scripts/db_report.py
```

```bash
python scripts/predict.py model-info
```

```bash
python scripts/predict.py predict --rotor 127 --hub 89 --year 2021 --manufacturer "GE Wind" --state TX --turbines 100 --lat 32.5 --lon -100.4
```

```bash
python scripts/predict.py history
```

Expected counts after loading: 75,727 turbines · 1,967 projects · 62 manufacturers · 354 turbine models · 712 counties · 72,047 rows in `v_ml_training_set`.

**Optional: retrain all models.** This takes about 10 minutes and creates a new training session, which becomes the selected one. Use `--quick` for a short smoke test.

```bash
python scripts/train_models.py
```

## 14. Application launch

```bash
streamlit run app/streamlit_app.py
```

Open <http://localhost:8501>. Add `--server.port 8502` if port 8501 is busy. The app uses the same `.env` file. Stop it with **Ctrl+C**.

By default Streamlit listens on all network interfaces. If Windows Defender Firewall or macOS asks whether to allow incoming connections, you can decline. To keep the app on your own machine only, start it like this:

```bash
streamlit run app/streamlit_app.py --server.address localhost
```

A command-line interface is also available: `python scripts/predict.py --help`.

## 15. Testing

Run each suite after steps 12–13. Every suite prints a summary and writes a Markdown report to `reports/`.

```bash
python scripts/check_pipeline.py
```

Ingestion: raw data preserved, deterministic `project_key`, FIPS validation, idempotency, rollback. Writes `pipeline_checks.md`.

```bash
python scripts/test_analytics.py
```

SQL analytics: every query re-computed independently from the CSV with pandas. Writes `analytics_tests.md`.

```bash
python scripts/test_ml.py
```

ML: no project overlap, no leakage features, metrics reproduced from the model file, persistence. Writes `ml_tests.md`.

```bash
python scripts/test_integration.py
```

Integration: database ↔ model ↔ prediction storage ↔ history ↔ analytics, and invalid inputs. Writes `integration_tests.md`.

```bash
python scripts/test_ui.py
```

All six Streamlit pages, run headlessly against MySQL. Writes `ui_tests.md`.

| Suite | Checks | Notes |
|---|---|---|
| `check_pipeline.py` | 21 | `--rebuild` adds 2 checks that **drop all tables** and reload (re-run `register_model.py` afterwards) |
| `test_analytics.py` | 66 | |
| `test_ml.py` | 82 | in a fresh clone only the selected model file exists, so the 6 file-based checks of each of the 9 other models are reported as **SKIPPED** until you run `train_models.py` |
| `test_integration.py` | 57 | creates and then deletes its own predictions |
| `test_ui.py` | 46 | creates and then deletes its own predictions |

## 16. Troubleshooting

| Symptom | Fix |
|---|---|
| `Environment variable MYSQL_USER is not set` | Create `.env`: run `cp .env.example .env` on macOS/Linux, or `copy .env.example .env` on Windows. Fill it in, and run the scripts from the repository root |
| `Can't connect to MySQL server` / `OperationalError 2003` | Check that MySQL is running and that `MYSQL_HOST` / `MYSQL_PORT` in `.env` match:<br>• Docker: `docker compose ps` should show `healthy`.<br>• Windows service: `sc query MySQL84` should show `RUNNING`.<br>• macOS: check System Settings → MySQL |
| Port 3306 already in use (`docker compose up` fails) | Find what is using it:<br>• macOS/Linux: `lsof -i :3306`<br>• Windows: `netstat -ano \| findstr :3306`<br>Then set `MYSQL_PORT=3307` (or another free port) in `.env` and run `docker compose up -d` again |
| `Access denied for user` | The container creates the user only on the **first** start of an empty volume. If you changed the password later, run `docker compose down -v` (**deletes the database volume**), then `docker compose up -d` and redo steps 12–13 |
| `Access denied; you need SYSTEM_USER` when re-creating views | The views were created by a MySQL admin account. Drop them as that admin, or recreate the database, then run `init_db.py` as the app user |
| `expected exactly one selected model, found 0` | Run `python scripts/register_model.py` (or `train_models.py`) after loading the data |
| `v_ml_training_set differs from the data this model was trained on` | The database holds different data from the shipped CSV. Reload `data/raw/uswtdb.csv`, or retrain with `train_models.py` |
| `SHA-256 … does not match` | The model file is corrupted or modified. Restore it with `git checkout -- models/` |
| scikit-learn `InconsistentVersionWarning` or unpickling errors | Install the exact versions: `pip install -r requirements.txt` (the model was trained with scikit-learn 1.9.1) |
| `ml_report.py` says model files are missing | Expected in a fresh clone. The committed report already holds the results; run `train_models.py` to regenerate everything |
| `python: command not found` / `ModuleNotFoundError` / packages missing | Activate the virtual environment:<br>• macOS/Linux: `source .venv/bin/activate`<br>• Windows: `.venv\Scripts\activate.bat` |
| Windows: `python` opens the Microsoft Store, or `'python' is not recognized` | Install Python with `winget install -e --id Python.Python.3.13`, then open a **new** Command Prompt. This README uses the `py -3.13` launcher, so `python` only has to work after the virtual environment is activated. You can also turn off the `python.exe` App execution alias in Settings → Apps → Advanced app settings |
| Windows: `pip install` tries to compile NumPy or scikit-learn | You are on 32-bit Python or Python older than 3.12. Install 64-bit Python 3.12+, delete `.venv`, and recreate it |
| Windows: `'mysql' is not recognized as an internal or external command` | The MySQL client is not on `PATH`. Call it with its full path: `"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" -u root -p` |
| Streamlit page shows "Could not …" | The message names the cause. Usually MySQL isn't running or steps 12–13 haven't been done |

## Repository layout

```
app/                Streamlit application (streamlit_app.py + views/ for the six pages)
src/wtdb/           backend package: config, db, ingest, audit, analytics, explorer, ml, ml_figures,
                    model_registry, prediction, model_info
sql/                01_schema.sql, 02_seed_reference.sql, 03_views.sql, 10_transform.sql
sql/analytics/      one .sql file per analytical question (q01–q08)
scripts/            init_db, load_data, register_model, train_models, predict (CLI), reports, test suites
data/raw/           original USWTDB CSV
models/session_002/ selected Random Forest (joblib), manifest.json, registry.json
docs/               phase design documents, interpretations, screenshots, mid-project slides
reports/            generated analytics / ML / integration / UI reports and test results
docker-compose.yml  MySQL 8.4 service · .env.example  configuration template · requirements.txt  pinned packages
```
