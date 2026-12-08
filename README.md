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
11. [Installation on Windows (fresh computer, no Docker)](#11-installation-on-windows-fresh-computer-no-docker)
12. [Database initialisation](#12-database-initialisation)
13. [Data loading, model registration and a first prediction](#13-data-loading-model-registration-and-a-first-prediction)
14. [Run the Streamlit application](#14-run-the-streamlit-application)
15. [Testing](#15-testing)
16. [Installation on macOS and Linux](#16-installation-on-macos-and-linux)
17. [Optional: MySQL in Docker](#17-optional-mysql-in-docker)
18. [Troubleshooting](#18-troubleshooting)
19. [Verification status](#19-verification-status)
20. [Repository layout](#20-repository-layout)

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

## 11. Installation on Windows (fresh computer, no Docker)

This section takes a Windows 10 or Windows 11 computer with **nothing installed** to a working project. That means no Python, Git, MySQL, database or configuration. Docker is **not** needed.

At the end of section 11 you'll have the software installed, the project downloaded, and an empty database with its own user. Then continue with sections 12–15, which are the same on every operating system:
- **12:** create the tables.
- **13:** load the data and register the model.
- **14:** start the app.
- **15:** run the tests.

On macOS or Linux, go to [section 16](#16-installation-on-macos-and-linux) instead. To run MySQL in Docker, see [section 17](#17-optional-mysql-in-docker).

> **Verification status.** The Windows instructions were checked against the source code, the official download pages and the package indexes, but **they haven't been executed on a Windows machine**. The project itself was verified end to end on macOS. [Section 19](#19-verification-status) lists exactly what has and hasn't been verified.

### How to read the commands

| Block label | Where you type it |
|---|---|
| **CMD** | **Command Prompt.** Press the Windows key, type `cmd`, and press Enter. |
| **CMD (administrator)** | Command Prompt opened with **Run as administrator**: press the Windows key, type `cmd`, then right-click *Command Prompt* and choose *Run as administrator*. You'll only need this to start or stop the MySQL service. |
| **SQL** | **The MySQL prompt** (`mysql>`), which you open from CMD with `mysql -u root -p`. SQL commands end with `;`. They don't work in CMD, and CMD commands don't work at `mysql>`. |
| **Expected output** | What you should see. Version numbers and timings may differ slightly. |

### 11.1 What you'll install

| Software | Why the project needs it | Version | Required? | Official download |
|---|---|---|---|---|
| Git for Windows | downloads (clones) the repository | latest (2.56 at the time of writing) | yes, or download the ZIP instead | <https://git-scm.com/install/windows> |
| Python | runs the pipeline, model and web app | **3.13** (tested with 3.13.5) | yes | <https://www.python.org/downloads/windows/> |
| MySQL Community Server | stores the data, results and predictions | **8.4 LTS** (tested with 8.4.13) | yes | <https://dev.mysql.com/downloads/mysql/> |
| MySQL Workbench | graphical client for browsing the database | latest | **optional** | <https://dev.mysql.com/downloads/workbench/> |
| Python packages | pandas, scikit-learn, Streamlit and others, at the exact versions in `requirements.txt` | pinned | yes; installed by `pip` in step 11.6 | (PyPI, automatic) |

You do **not** need VS Code, Docker, Anaconda or a separate `pip` download.

**About the Python version.** `requirements.txt` pins NumPy 2.5.5, which needs Python **3.12 or newer**, so `pip install` fails on 3.11 and older. Every pinned package publishes ready-made Windows wheels for Python 3.13. Python 3.12 also works, but the MySQL driver then runs in pure-Python mode, without its C extension. Python 3.14 has not been tested. **Install Python 3.13.**

### 11.2 Install Git

**What it is.** Git is version-control software. You use it here to download the repository.

1. Open <https://git-scm.com/install/windows> and download **Git for Windows/x64 Setup**.
2. Run the installer. The defaults are correct, but check these pages:
   - **Select Components:** keep the defaults.
   - **Choosing the default editor used by Git:** pick **Notepad** if you don't know Vim.
   - **Adjusting your PATH environment:** keep **"Git from the command line and also from 3rd-party software"** (Recommended). This makes `git` available in Command Prompt.
   - **Configuring the line ending conversions:** keep the default, **"Checkout Windows-style, commit Unix-style line endings"**. The project works with Windows line endings.
3. Click **Install**, then **Finish**.

**Verify.** Open a **new** Command Prompt window; windows opened before the installation don't see the new PATH.

CMD:
```bat
git --version
```

Expected output:
```text
git version 2.56.1.windows.1
```

The exact numbers may differ; any `2.x` version is fine. If you see `'git' is not recognized`, see [Troubleshooting](#18-troubleshooting).

> **Command-line alternative:** `winget install -e --id Git.Git`. winget is built into Windows 11 and up-to-date Windows 10.

### 11.3 Install Python 3.13

**What it is.** Python is the language the project is written in. `pip`, Python's package installer, is included with it.

1. Open <https://www.python.org/downloads/windows/>. Under the newest **Python 3.13.x** release (3.13.17 at the time of writing), click **Windows installer (64-bit)**.

   python.org also offers a new *Python install manager*. This guide uses the classic installer, which is still published for 3.13.

2. Run the downloaded `python-3.13.x-amd64.exe`. On the **first** screen:
   - tick **"Use admin privileges when installing py.exe"**;
   - tick **"Add python.exe to PATH"**. This box is at the bottom and **unticked by default**.

   Then click **Install Now**.
3. On the last screen, click **"Disable path length limit"** if it is offered, then **Close**.

**Verify.** Open a **new** Command Prompt and run each command below.

CMD:
```bat
python --version
```

```bat
py --version
```

```bat
python -m pip --version
```

Expected output:
```text
Python 3.13.x
Python 3.13.x
pip 2x.x from C:\Users\<you>\AppData\Local\Programs\Python\Python313\Lib\site-packages\pip (python 3.13)
```

The pip version number may differ.

**If more than one Python is installed,** list them with the `py` launcher:

CMD:
```bat
py -0p
```

This prints every installed version and its path. The project only cares which Python creates the virtual environment in step 11.6. The command there is `py -3.13 -m venv .venv`, which always picks 3.13, whatever `python` points to.

If typing `python` opens the Microsoft Store, see [Troubleshooting](#18-troubleshooting).

> **Command-line alternative:** `winget install -e --id Python.Python.3.13`

### 11.4 Install MySQL Community Server 8.4 (without Docker)

**What it is.** MySQL is the relational database server. It holds all 16 tables and 5 views of this project, the trained model's metadata and every prediction.

The old all-in-one *MySQL Installer* stops at MySQL 8.0. MySQL 8.4 LTS is installed from its own **MSI** package, which then runs **MySQL Configurator** to set the server up.

**Step 1: download.**
1. Open <https://dev.mysql.com/downloads/mysql/>.
2. Under **Select Version**, choose **8.4.x LTS**. Under **Select Operating System**, choose **Microsoft Windows**.
3. Next to **Windows (x86, 64-bit), MSI Installer**, click **Download**. The file is `mysql-8.4.13.1-winx64.msi` at the time of writing.
4. On the next page, click **"No thanks, just start my download."** You don't need an Oracle account.

**Step 2: install.**
1. Run the `.msi` file and accept the licence.
2. Choose **Typical** and click **Install**. Approve the Windows administrator prompt.
3. On the last page, leave **"Run MySQL Configurator"** ticked and click **Finish**.

**Step 3: configure.** MySQL Configurator opens. Click **Next** through the pages and set the following:

| Configurator page | Setting |
|---|---|
| **Type and Networking** | **Config Type:** *Development Computer*.<br>**TCP/IP:** ticked.<br>**Port:** **3306**.<br>**Open Windows Firewall port for network access:** **untick it.** The project connects only from your own computer, so no other machine needs to reach the database. |
| **Accounts and Roles** | Enter a **root password** twice and **write it down**. You need it in step 11.7. Don't add other users here; the project's user is created with SQL in step 11.7. |
| **Windows Service** | Keep **"Configure MySQL Server as a Windows Service"** ticked.<br>**Windows Service Name:** keep the default, **`MySQL84`**.<br>**"Start the MySQL Server at System Startup":** keep ticked, so MySQL starts automatically with Windows.<br>**Run Windows Service as:** keep *Standard System Account*. |
| **Server File Permissions** | Keep the default. |
| **Sample Databases** | Not needed; leave both unticked. |
| **Apply Configuration** | Click **Execute**. Every step should turn green. Then click **Next** and **Finish**. |

If you have an older MySQL installed, Configurator first asks whether to upgrade it or add a separate installation. Choose **Add a Separate MySQL Server Installation** only if you know you need both; otherwise use a different port for one of them.

**Step 4: find the service name and check that it is running.** The service name is `MySQL84` if you kept the default, but check rather than assume:

CMD:
```bat
sc query type= service state= all | findstr /I mysql
```

Expected output:
```text
SERVICE_NAME: MySQL84
DISPLAY_NAME: MySQL84
```

The space after `type=` and `state=` is required. Use the name from `SERVICE_NAME` in every command below. A MySQL 8.0 installation, for example, is usually called `MySQL80`.

CMD:
```bat
sc query MySQL84
```

Expected output, among other lines:
```text
        STATE              : 4  RUNNING
```

**Starting and stopping MySQL.** MySQL starts automatically with Windows. To start or stop it by hand, use Command Prompt opened **as administrator**:

CMD (administrator):
```bat
net start MySQL84
```

```bat
net stop MySQL84
```

You can also use the Services app: press Windows+R, type `services.msc`, and find **MySQL84**.

**Step 5: make the `mysql` command available.** The MSI does **not** add MySQL's `bin` folder to PATH, so in a new Command Prompt the command `mysql --version` usually gives `'mysql' is not recognized`. First, find the folder:

CMD:
```bat
dir "C:\Program Files\MySQL"
```

The output lists a folder such as `MySQL Server 8.4`, so the client is in `C:\Program Files\MySQL\MySQL Server 8.4\bin`. If you're not sure, `sc qc MySQL84` shows the full path of the server under `BINARY_PATH_NAME`.

Add that folder to your **user** PATH permanently:
1. Press Windows+R, type `sysdm.cpl`, and press Enter.
2. Open **Advanced**, then **Environment Variables…**.
3. Under *User variables*, select **Path** and click **Edit…**.
4. Click **New** and paste `C:\Program Files\MySQL\MySQL Server 8.4\bin`.
5. Click **OK** three times.
6. Close and reopen Command Prompt.

Don't use `setx PATH …` for this. It can truncate a long PATH.

To add it **for the current window only**, for example while testing, run:

CMD:
```bat
set "PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.4\bin"
```

**Step 6: verify the client and the root login.**

CMD:
```bat
mysql --version
```

Expected output (similar to):
```text
mysql  Ver 8.4.13 for Win64 on x86_64 (MySQL Community Server - GPL)
```

CMD:
```bat
mysql -u root -p
```

Type the root password from step 3 and press Enter. The password isn't shown while you type. The prompt changes to `mysql>`. Check the server version:

SQL:
```sql
SELECT VERSION();
```

Expected output: a one-row table showing `8.4.13`. Leave the prompt with:

SQL:
```sql
exit
```

### 11.5 Install MySQL Workbench (optional)

Workbench is a graphical tool for browsing the database and running queries. **The project doesn't need it.** Everything in this README works with Command Prompt and the `mysql` client.

1. Open <https://dev.mysql.com/downloads/workbench/>, choose **Microsoft Windows**, and download the **MSI Installer**.
2. Run it and keep the defaults. If it says the **Microsoft Visual C++ Redistributable** is missing, install the x64 package from <https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist>, then run the Workbench installer again.
3. Create a connection to your local server:
   1. Start Workbench. Next to **MySQL Connections**, click the **⊕** icon.
   2. **Connection Name:** `USWTDB local`. **Connection Method:** *Standard (TCP/IP)*.
   3. **Hostname:** `localhost`. **Port:** `3306`. **Username:** `root`.
   4. Click **Store in Vault…** and enter the root password.
   5. Click **Test Connection**. It should report *Successfully made the MySQL connection*. Click **OK**.
4. Double-click the new connection to open it. After section 13, the `uswtdb` schema appears under **Schemas**.

### 11.6 Download the project and install the Python packages

**1. Choose a folder and clone the repository.** This example uses `C:\Users\<you>\Projects`. A folder outside OneDrive avoids file-locking and sync problems.

CMD:
```bat
cd /d %USERPROFILE%
```

```bat
mkdir Projects
```

```bat
cd Projects
```

```bat
git clone https://github.com/fleckjr/-uswtdb-wind-turbine-capacity-analysis.git uswtdb-capacity
```

```bat
cd uswtdb-capacity
```

The repository's name begins with a hyphen, and many command-line tools read a leading hyphen as an option. The last argument of `git clone` therefore names the folder `uswtdb-capacity`. Without it, the folder would be called `-uswtdb-wind-turbine-capacity-analysis`.

**Every command from here on runs inside this folder.** It's the folder that contains `README.md`. If you open a new Command Prompt later or cloned somewhere else, go back to it first, for example `cd /d C:\Users\<you>\Projects\uswtdb-capacity`. Check that you're in the right place:

CMD:
```bat
dir /b
```

Expected output includes:
```text
app
data
models
requirements.txt
scripts
sql
src
```

*Without Git:* on the GitHub page, click **Code → Download ZIP**, extract it, and `cd` into the extracted folder. That folder is named `-uswtdb-wind-turbine-capacity-analysis-main`.

**2. Create the virtual environment.** A virtual environment is a private Python installation for this project. It keeps the pinned package versions separate from anything else on the computer. It's created in the folder `.venv`, which is git-ignored.

CMD:
```bat
py -3.13 -m venv .venv
```

This produces no output on success. `python -m venv .venv` works too, as long as `python --version` reports 3.13.

**3. Activate it.** Do this in **every new Command Prompt window** before running the project.

CMD:
```bat
.venv\Scripts\activate.bat
```

When the environment is active, the prompt starts with `(.venv)`:

```text
(.venv) C:\Users\<you>\Projects\uswtdb-capacity>
```

To double-check, run `where python`. The **first** line must end in `uswtdb-capacity\.venv\Scripts\python.exe`. Run `deactivate` to leave the environment.

**4. Install the packages.**

CMD:
```bat
python -m pip install --upgrade pip
```

```bat
python -m pip install -r requirements.txt
```

`requirements.txt` lists the **exact** versions of the nine packages the project was tested with. The most important pin is **scikit-learn 1.9.1**, the version that trained the shipped model. Another version may fail to load the model, or warn while loading it. Don't upgrade or add packages one by one; install only from `requirements.txt`. The download is a few hundred MB and takes a few minutes. It ends with `Successfully installed …`.

Verify the key versions:

CMD:
```bat
python -c "import sklearn, pandas, numpy, streamlit; print(sklearn.__version__, pandas.__version__, numpy.__version__, streamlit.__version__)"
```

Expected output:
```text
1.9.1 3.1.1 2.5.5 1.67.0
```

### 11.7 Create the project database and its MySQL user

The code connects as an ordinary MySQL user, not as root. The defaults in `.env.example` are database **`uswtdb`** and user **`wtdb_app`**. This step creates both. The user gets privileges on `uswtdb` **only**.

**1. Open the MySQL prompt as root.**

CMD:
```bat
mysql -u root -p
```

**2. At the `mysql>` prompt, run the following SQL.** First choose a password for the application user and put it where the second line says `your-app-password`. Use letters, digits and `-` `_` `.` only, with no spaces, quotes, `#` or `\`, so the same text works unchanged in SQL and in `.env`.

SQL:
```sql
CREATE DATABASE uswtdb CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'wtdb_app'@'%' IDENTIFIED BY 'your-app-password';
GRANT ALL PRIVILEGES ON uswtdb.* TO 'wtdb_app'@'%';
```

Each command should answer `Query OK`.

The host `'%'` means "from any host". It matches the local TCP connection the project makes, however MySQL resolves `127.0.0.1`. With the firewall port left closed in step 11.4, no other computer can reach the server. The privileges cover only the `uswtdb` database.

**3. Verify the database, the user and the privileges.**

SQL:
```sql
SHOW DATABASES LIKE 'uswtdb';
SELECT user, host FROM mysql.user WHERE user = 'wtdb_app';
SHOW GRANTS FOR 'wtdb_app'@'%';
exit
```

Expected output:
- the first query shows one row, `uswtdb`;
- the second shows `wtdb_app | %`;
- the third shows ``GRANT ALL PRIVILEGES ON `uswtdb`.* TO `wtdb_app`@`%` ``, plus a `GRANT USAGE` line.

**4. Test the new login** the same way the project will connect, over TCP to 127.0.0.1:

CMD:
```bat
mysql -u wtdb_app -p -h 127.0.0.1 uswtdb
```

Enter the application password. Then:

SQL:
```sql
SELECT DATABASE(), CURRENT_USER();
exit
```

Expected output: `uswtdb | wtdb_app@%`.

### 11.8 Configure the database connection (`.env`)

The code reads its connection settings from environment variables, in `src/wtdb/config.py`. It loads them automatically from a file named **`.env`** in the project folder. Create that file from the template:

CMD:
```bat
copy .env.example .env
```

Expected output:
```text
        1 file(s) copied.
```

CMD:
```bat
notepad .env
```

Notepad opens the file. Replace `change-me-app-password` with the application password from step 11.7. Leave the other lines unchanged, then save with Ctrl+S and close Notepad. The file should look like this, with your own password:

```text
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=uswtdb
MYSQL_USER=wtdb_app
MYSQL_PASSWORD=your-app-password
MYSQL_ROOT_PASSWORD=change-me-root-password
```

| Variable | Read by | Required | Default if missing | Meaning |
|---|---|---|---|---|
| `MYSQL_HOST` | Python | no | `127.0.0.1` | MySQL server address |
| `MYSQL_PORT` | Python | no | `3306` | MySQL port |
| `MYSQL_DATABASE` | Python | no | `uswtdb` | database name |
| `MYSQL_USER` | Python | **yes** | none | application user (`wtdb_app`) |
| `MYSQL_PASSWORD` | Python | **yes** | none | application user's password |
| `MYSQL_ROOT_PASSWORD` | Docker only ([section 17](#17-optional-mysql-in-docker)) | no | none | root password for the Docker container. Python never reads it, so leave the placeholder; **don't** put your real root password here |

Notes:
- **Variables already set in the window win.** A variable set in the Command Prompt window, for example with `set MYSQL_PASSWORD=…`, takes precedence over `.env`.
- **Check the file name.** Run `dir /a .env`. It must list `.env`, **not** `.env.txt`.
- **`.env` is never committed.** It holds your password and is listed in `.gitignore`. `git check-ignore .env` prints `.env` to confirm. Don't share the file or paste its contents.

**Windows setup is complete. Continue with [section 12](#12-database-initialisation).**

---

## 12. Database initialisation

> **All operating systems from here on.** Run every command in the project folder with the virtual environment **active**, so the prompt starts with `(.venv)`. On Windows, use Command Prompt and type the commands exactly as written: Python accepts the forward slashes in `scripts/…` and `app/…`.

This step creates every table, key, constraint, index, the reference data and the views:
- `sql/01_schema.sql`: the 16 tables.
- `sql/02_seed_reference.sql`: the 56 US states and territories.
- `sql/03_views.sql`: the 5 views.

It is safe to run again. Nothing has to be created by hand.

```bash
python scripts/init_db.py
```

Expected output (verified):
```text
applied sql/01_schema.sql (16 statements)
applied sql/02_seed_reference.sql (1 statements)
applied sql/03_views.sql (5 statements)
schema objects: {'BASE TABLE': 16, 'VIEW': 5}
```

`python scripts/init_db.py --reset` drops all project tables and views first. It asks you to type `yes` before doing so.

## 13. Data loading, model registration and a first prediction

### 13.1 Load the dataset

```bash
python scripts/load_data.py
```

This reads `data/raw/uswtdb.csv` (75,727 turbines, 23 MB) and loads it in a single transaction. If any step fails, everything is rolled back. The load works in four stages:
1. It stores the raw rows in `stg_uswtdb_raw`.
2. It cleans them with `sql/10_transform.sql`: trimming, mapping the `-9999` and `missing` placeholders to NULL, and range checks. Each cleaning action is logged in `data_quality_log`, with the number of affected rows per column.
3. It fills the normalised tables `county`, `manufacturer`, `turbine_model`, `project` and `turbine`. The `state` table was already seeded by `init_db.py`.
4. It records the run in `ingestion_run`.

It takes about 20 seconds. Expected output on an **empty** database (verified; the run number and timings may differ):
```text
[run 1] read 75,727 data rows (0 unparseable)
[run 1] staged: 75,727 new, 0 changed, 0 unchanged
[run 1] transform steps done: 75,727 turbines inserted, 0 updated
[run 1] COMMIT ok
{ ... "rows_read": 75727, "rows_rejected": 0, "values_cleaned": 151652,
  "counties_inserted": 712, "manufacturers_inserted": 62, "models_inserted": 354,
  "projects_inserted": 1967, "turbines_inserted": 75727 ... }
```

**The load is idempotent.** Running the same command again changes nothing. The second run reports `staged: 0 new, 0 changed, 75,727 unchanged` and `0 turbines inserted, 0 updated`.

### 13.2 Register the trained model (no retraining)

The selected model, a Random Forest, is **included in the repository**:

| File | Contents |
|---|---|
| `models/session_002/random_forest__design.joblib` | the trained scikit-learn pipeline (5 MB) |
| `models/session_002/manifest.json` | its features and library versions |
| `models/session_002/registry.json` | its metrics, train/test split and feature importances, ready to import into MySQL |

The other nine models from the comparison are described in the registry, but their files aren't distributed. **You don't need to retrain anything.** Import the model into your database:

```bash
python scripts/register_model.py
```

This checks the model file's SHA-256 checksum, checks that `v_ml_training_set` contains exactly the data the model was trained on, and then fills `ml_training_session`, `ml_split_project`, `ml_model_run`, `ml_model_metric` and `ml_feature_importance`. Expected output in a fresh clone:
```text
model files verified (SHA-256): random_forest__design.joblib
training data verified: v_ml_training_set SHA-256 31de419ffed2631c… matches the session
registered session 2: 10 model runs, 1671 split projects (<n> project ids remapped), selected model run 14 (Random Forest, design)
```

Running it again prints `session 2 is already registered: nothing to do`.

### 13.3 Verify the database with SQL

Open the MySQL prompt as the application user:
- Windows (CMD): `mysql -u wtdb_app -p -h 127.0.0.1 uswtdb`
- macOS/Linux: the same command, or use the client path from section 16.

SQL:
```sql
SELECT table_type, COUNT(*) FROM information_schema.tables
 WHERE table_schema = 'uswtdb' GROUP BY table_type;
SELECT COUNT(*) FROM turbine;
SELECT (SELECT COUNT(*) FROM project) AS projects, (SELECT COUNT(*) FROM manufacturer) AS manufacturers,
       (SELECT COUNT(*) FROM turbine_model) AS models, (SELECT COUNT(*) FROM county) AS counties,
       (SELECT COUNT(*) FROM state) AS states;
SELECT COUNT(*) FROM v_ml_training_set;
SELECT run_id, status, rows_read, rows_rejected, turbines_inserted FROM ingestion_run ORDER BY run_id;
SELECT model_run_id, model_name, feature_set FROM ml_model_run WHERE is_selected = 1;
exit
```

Expected results (verified):

| Query | Result |
|---|---|
| tables / views | `BASE TABLE 16`, `VIEW 5` |
| turbines | `75727` |
| projects, manufacturers, models, counties, states | `1967, 62, 354, 712, 56` |
| rows in `v_ml_training_set` | `72047` |
| first ingestion run | `success, 75727 read, 0 rejected, 75727 inserted` (a second run: `0 inserted`) |
| selected model | `14, Random Forest, design` |

`python scripts/db_report.py` prints a fuller report with row counts, data quality, key and FIPS checks. It also rewrites `reports/ingestion_report.md`.

### 13.4 Make a prediction from the command line

Show the selected model and its stored metrics:

```bash
python scripts/predict.py model-info
```

Expected output, first lines (verified):
```text
selected model : Random Forest (RandomForestRegressor, feature set 'design')
model run / session : 14 / 2 (trained 2026-11-29 17:51:42.912000)
training data  : 57,753 turbines in 1,336 projects; test 14,294 turbines in 335 projects
CV R²          : 0.9506 ± 0.0322  (5-fold grouped)
test R² / RMSE / MAE : 0.9488 / 217.5 kW / 80.9 kW
```

Predict a turbine's rated capacity. The prediction is stored in MySQL:

```bash
python scripts/predict.py predict --rotor 127 --hub 89 --year 2021 --manufacturer "GE Wind" --state TX --turbines 100 --lat 32.5 --lon -100.4
```

Expected output (verified):
```text
predicted rated capacity: 2,819.4 kW (model run 14, Random Forest)
stored as prediction #<n> at <date and time>
```

Add `--no-save` to predict without storing. Before predicting, the service validates the inputs against MySQL (manufacturer, state, value ranges, and hub height greater than half the rotor diameter). It also checks the model file's checksum.

**Prediction history** is stored in the `prediction` table, with every input, the result, the time, the full input as JSON (`input_json`), and a foreign key to the model run. List it:

```bash
python scripts/predict.py history
```

`python scripts/predict.py --help` lists the other commands: `show`, `compare` and `analytics`.

**Optional: retrain all models.** This isn't needed to run the project. It takes about 10 minutes and creates a new training session, which becomes the selected one. `--quick` runs a short smoke test.

```bash
python scripts/train_models.py
```

## 14. Run the Streamlit application

The entry point is `app/streamlit_app.py`:

```bash
streamlit run app/streamlit_app.py
```

Expected output:
```text
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://<your-ip>:8501
```

- **Open the app.** `.streamlit/config.toml` sets `headless = true`, so **no browser opens automatically**. Open <http://localhost:8501> yourself. The sidebar should show **"MySQL 8.4.x connected"**.
- **Stop the app.** Press **Ctrl+C** in the Command Prompt window. Closing the window also stops it.
- **Firewall prompt.** Streamlit listens on all network interfaces. If Windows Defender Firewall asks whether to allow access, you can click **Cancel**: the app still works on your own computer. To listen only on your computer, start it with `streamlit run app/streamlit_app.py --server.address localhost`.
- **Port 8501 busy.** Use another port: `streamlit run app/streamlit_app.py --server.port 8502`, then open <http://localhost:8502>.
- **`'streamlit' is not recognized`.** The virtual environment isn't active; run `.venv\Scripts\activate.bat`. You can also run `python -m streamlit run app/streamlit_app.py`.
- **"Database not reachable" in the sidebar.** MySQL isn't running, or `.env` is wrong. See [Troubleshooting](#18-troubleshooting).

**The six pages:**

| Page | Purpose |
|---|---|
| **Dashboard** | Project overview: dataset statistics from MySQL, the capacity trend by year, and the selected model's key metrics. |
| **Database Explorer** | Browse turbine records with filters: manufacturer, state, online year, rated capacity, project name, and onshore or offshore. Paging is done in MySQL; each page can be downloaded as CSV. |
| **SQL Analytics** | Runs the eight analytical questions (`sql/analytics/q01`–`q08`) live against MySQL, with the SQL text, the result table, a chart and an interpretation. |
| **Model Performance** | Compares all ten trained models. Shows the feature importances and the residual analysis of the selected Random Forest, read from MySQL and the saved model. |
| **Capacity Prediction** | Enter turbine characteristics. The inputs are validated against MySQL, the Random Forest predicts the rated capacity in kW, and the result is stored in `prediction`. |
| **Prediction History** | Every stored prediction, read directly from MySQL. You can filter by manufacturer, turbine model and date range, view one prediction's details, or compare several side by side. |

## 15. Testing

Run the suites after sections 12–13, with the virtual environment active. Each suite prints one line per check and a summary, writes a Markdown report to `reports/`, and exits with code 0 when every check passes.

| What is tested | Command | Checks |
|---|---|---|
| Ingestion pipeline: raw data preserved, deterministic `project_key`, FIPS validation, idempotency, rollback | `python scripts/check_pipeline.py` | 21 |
| SQL analytics: every query recomputed independently from the CSV with pandas | `python scripts/test_analytics.py` | 66 |
| Machine learning: no project overlap, no leakage features, metrics reproduced from the model file, persistence | `python scripts/test_ml.py` | 82 (28 in a fresh clone; see below) |
| Integration: database ↔ model ↔ prediction storage ↔ history ↔ analytics, plus invalid inputs | `python scripts/test_integration.py` | 57 |
| User interface: all six Streamlit pages, run headlessly against MySQL | `python scripts/test_ui.py` | 46 |

```bash
python scripts/check_pipeline.py
```

```bash
python scripts/test_analytics.py
```

```bash
python scripts/test_ml.py
```

```bash
python scripts/test_integration.py
```

```bash
python scripts/test_ui.py
```

**Reading the results.** Each suite ends with a summary line such as `66/66 checks passed`. A failing check is printed as `[FAIL]`, followed by the reason.

**Skipped checks in a fresh clone.** Only the selected model's file is distributed. `test_ml.py` therefore skips the 6 file-based checks for each of the other 9 models and ends with:
```text
28/28 checks passed, 9 model files not present (their 6 checks each skipped)
```

This is expected and isn't a failure. The skipped checks run after `python scripts/train_models.py`.

**Side effects:**
- `test_integration.py` and `test_ui.py` create their own predictions and delete them again.
- `check_pipeline.py --rebuild` adds 2 checks that **drop all tables** and reload the data. Run `register_model.py` again afterwards.
- The suites rewrite the committed files in `reports/`, so `git status` shows them as modified. To discard those changes, run `git checkout -- reports/`.

**Verified results.** On macOS with Python 3.13.5 and MySQL 8.4.13, all **272 checks pass**: 21 + 66 + 82 + 57 + 46. In a fresh clone the total is **218 passed and 54 skipped**. These suites **have not been run on Windows**; see [section 19](#19-verification-status).

## 16. Installation on macOS and Linux

The steps match the Windows guide; only the commands differ. After this section, continue with sections 12–15.

**1. Install the tools.**

| | macOS (Terminal) | Linux: Ubuntu 24.04 or newer (Terminal) |
|---|---|---|
| Package manager | [Homebrew](https://brew.sh): `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`, then run the two "Next steps" commands it prints | `sudo apt update` |
| Python 3.13 + Git | `brew install python@3.13 git` | `sudo apt install -y python3 python3-venv python3-pip git` (Ubuntu 24.04 ships Python 3.12, which works) |
| MySQL 8.4 | `brew install mysql@8.4`, then `brew services start mysql@8.4`. The [`.dmg`](https://dev.mysql.com/downloads/mysql/) is an alternative and installs to `/usr/local/mysql` | `sudo apt install -y mysql-server` (MySQL 8.0, which works), then `sudo systemctl start mysql` |
| Open the MySQL client as root | Homebrew: `$(brew --prefix mysql@8.4)/bin/mysql -u root` (no password at first)<br>`.dmg`: `/usr/local/mysql/bin/mysql -u root -p` | `sudo mysql` |

Older releases ship a Python that is too old: Ubuntu 22.04 has 3.10, and Debian 12 has 3.11. On them, install Python 3.12 from the deadsnakes PPA with `sudo add-apt-repository ppa:deadsnakes/ppa`, then `sudo apt install -y python3.12 python3.12-venv`. Then use `python3.12` in place of `python3` below.

**2. Clone the repository:**

```bash
git clone https://github.com/fleckjr/-uswtdb-wind-turbine-capacity-analysis.git uswtdb-capacity
```

```bash
cd uswtdb-capacity
```

**3. Create and activate the virtual environment.** Use `python3.13` instead of `python3` with Homebrew.

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

**4. Install the packages:**

```bash
python -m pip install -r requirements.txt
```

**5. Create the database and user.** Open the MySQL client as root (see the table above) and run the three SQL commands from [step 11.7](#117-create-the-project-database-and-its-mysql-user).

**6. Create `.env`.** Copy the template:

```bash
cp .env.example .env
```

Then edit it: run `open -e .env` on macOS or `nano .env` on Linux, and set `MYSQL_PASSWORD` as in [step 11.8](#118-configure-the-database-connection-env).

Continue with [section 12](#12-database-initialisation).

## 17. Optional: MySQL in Docker

Docker is **optional**. It replaces the MySQL installation (step 11.4 or 16.1) with a container. Python, the virtual environment and sections 12–15 stay exactly the same.

**Install Docker Desktop.**
- **Windows:** <https://www.docker.com/products/docker-desktop/>. It needs WSL 2. In CMD (administrator), run `wsl --install`, restart, then install Docker Desktop, or run `winget install -e --id Docker.DockerDesktop`. Start Docker Desktop and wait for *Engine running*.
- **macOS:** `brew install --cask docker-desktop`, then `open -a Docker`.
- **Linux:** `sudo apt install -y docker.io docker-compose-v2`, then `sudo usermod -aG docker $USER`, and log out and back in.

**Configure.** Create `.env` as in step 11.8 or 16.6. With Docker, set **both** passwords to values of your choice:
- `MYSQL_PASSWORD`: the application user's password;
- `MYSQL_ROOT_PASSWORD`: the container's root password.

You don't need step 11.7. On its first start, the container creates the `uswtdb` database and the `MYSQL_USER` account, with privileges on that database only.

**Start the container** from the project folder:

```bash
docker compose up -d
```

```bash
docker compose ps
```

Wait until `uswtdb-mysql` shows `healthy`. The container listens on `127.0.0.1:3306` only, and its data persists in the Docker volume `uswtdb_mysql_data`. If MySQL is already installed locally and using port 3306, set `MYSQL_PORT=3307` in `.env` first.

Continue with [section 12](#12-database-initialisation).

To stop the container, run `docker compose down`. To delete the database volume as well, run `docker compose down -v`.

> **Not verified:** Docker isn't installed on the development machine, so `docker-compose.yml` has been reviewed but **not executed**.

## 18. Troubleshooting

### Windows: commands and PATH

| Problem | Likely cause | Solution |
|---|---|---|
| `'python' is not recognized…`, or `python` opens the Microsoft Store | Python isn't installed, "Add python.exe to PATH" was left unticked, or the Store alias is intercepting `python` | Open a **new** Command Prompt first. Try `py -3.13 --version`; if that works, use `py -3.13 -m venv .venv`, since inside the virtual environment `python` always works. Otherwise reinstall Python (step 11.3) with **Add python.exe to PATH** ticked. You can also turn off the *python.exe* and *python3.exe* aliases in Settings → Apps → Advanced app settings → App execution aliases |
| `'pip' is not recognized` | pip's Scripts folder isn't on PATH | Use `python -m pip …`, as this README does, with the virtual environment active. Never download pip separately |
| `'git' is not recognized` | Git isn't installed, or Command Prompt was opened before the installation | Open a new Command Prompt. If it still fails, reinstall Git (step 11.2) and keep *"Git from the command line and also from 3rd-party software"* |
| `'mysql' is not recognized` | MySQL's `bin` folder isn't on PATH, which the MSI doesn't add | Add `C:\Program Files\MySQL\MySQL Server 8.4\bin` to PATH (step 11.4, step 5), or call the client by its full path: `"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" -u root -p` |
| `'streamlit' is not recognized` | The virtual environment isn't active | Run `.venv\Scripts\activate.bat`, or use `python -m streamlit run app/streamlit_app.py` |
| A program is installed but its command still isn't found | Windows reads PATH when a window opens | Close every Command Prompt and open a new one. Check PATH with `echo %PATH%`, and find a program with `where python`, `where git` or `where mysql` |
| `.venv\Scripts\Activate.ps1 cannot be loaded… running scripts is disabled` | You are in **PowerShell**, not Command Prompt | Use Command Prompt and `.venv\Scripts\activate.bat`. In PowerShell you could instead run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, but it isn't needed with CMD |
| `The system cannot find the path specified` when activating | You aren't in the project folder, or `.venv` wasn't created | `cd /d` into the folder that contains `README.md`, then run `py -3.13 -m venv .venv` |

### Python packages

| Problem | Likely cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'sqlalchemy'` (or `pandas`, `streamlit`, …) | The virtual environment isn't active, or the packages weren't installed into it | Activate it (the prompt shows `(.venv)`), then run `python -m pip install -r requirements.txt` |
| `ModuleNotFoundError: No module named 'wtdb'` | The script was started from another folder or in another way | Run the scripts as `python scripts\<name>.py` from the project folder. They add `src` to the import path themselves |
| `pip` fails with `Could not find a version that satisfies the requirement numpy==2.5.5`, or tries to compile NumPy or scikit-learn | Python older than 3.12, or a 32-bit Python | Install **64-bit Python 3.13** (step 11.3). Delete the old environment with `rmdir /s /q .venv` and recreate it with `py -3.13 -m venv .venv` |
| `InconsistentVersionWarning`, or an error while loading the model | The installed scikit-learn isn't 1.9.1 | Run `python -m pip install -r requirements.txt` in the virtual environment. Don't upgrade packages individually |
| `Permission denied` / `Access is denied` during `pip install` | Installing outside the virtual environment, or antivirus or OneDrive locking files | Activate `.venv` first and never use `--user` or an administrator prompt for pip. Keep the project outside OneDrive-synced folders, for example in `C:\Users\<you>\Projects` |
| Long-path errors during `pip install` | Windows' 260-character path limit | Click "Disable path length limit" in the Python installer, or keep the project in a short path such as `C:\Projects\uswtdb-capacity` |

### MySQL

| Problem | Likely cause | Solution |
|---|---|---|
| `Can't connect to MySQL server on '127.0.0.1:3306'` / `OperationalError 2003`, or "Database not reachable" in the app | The MySQL service isn't running, or the port in `.env` is wrong | Find the service name with `sc query type= service state= all \| findstr /I mysql`. Check it with `sc query MySQL84`, and start it from CMD (administrator) with `net start MySQL84`. Make sure `MYSQL_PORT` in `.env` matches the port chosen in Configurator |
| `net start MySQL84` says `System error 5 has occurred. Access is denied.` | Command Prompt isn't running as administrator | Open CMD with *Run as administrator* |
| `The service name is invalid` | The service has another name | Look it up with the `sc query … \| findstr /I mysql` command above |
| `Access denied for user 'wtdb_app'@'localhost' (using password: YES)` | The password in `.env` doesn't match, or the user wasn't created | Test it with `mysql -u wtdb_app -p -h 127.0.0.1 uswtdb`. To reset it, run `ALTER USER 'wtdb_app'@'%' IDENTIFIED BY 'new-password';` as root and update `.env`. Also check that no `MYSQL_PASSWORD` is set in the window (`echo %MYSQL_PASSWORD%`) |
| `Access denied for user 'root'@'localhost'` | Wrong root password | Use the password you set in MySQL Configurator. If you've lost it, rerun MySQL Configurator from the Start menu, or reset it with the [official procedure](https://dev.mysql.com/doc/refman/8.4/en/resetting-permissions.html) |
| `Unknown database 'uswtdb'` | Step 11.7 wasn't done, or `MYSQL_DATABASE` is misspelled | Run the `CREATE DATABASE` and `GRANT` commands from step 11.7 |
| `ERROR 1396 … Operation CREATE USER failed` | The user already exists | Use `ALTER USER 'wtdb_app'@'%' IDENTIFIED BY '…';`, then run the `GRANT` command |
| Port 3306 already in use (Configurator shows an error icon, or Docker fails) | Another MySQL or other program is using the port | Find it with `netstat -ano \| findstr :3306`, then `tasklist /FI "PID eq <pid>"`. Either stop that program, or use another port (for example 3307) in Configurator **and** set `MYSQL_PORT=3307` in `.env` |
| `Environment variable MYSQL_USER is not set` | `.env` is missing, empty or named `.env.txt` | Run `copy .env.example .env` in the project folder and fill it in (step 11.8). Check with `dir /a .env` |
| `Access denied; you need SYSTEM_USER` when re-creating views | The views were created by a MySQL admin account | Drop them as that admin, or recreate the database, then run `init_db.py` as the application user |

### Data, model and app

| Problem | Likely cause | Solution |
|---|---|---|
| `FileNotFoundError` for `data\raw\uswtdb.csv` | Incomplete download, or a command run from the wrong folder | Run from the project folder. `dir data\raw` must list `uswtdb.csv` (23 MB). If it doesn't, clone the repository again |
| `selected model file missing: models/session_002/random_forest__design.joblib` | Incomplete download, or the file was deleted | Restore it with `git checkout -- models/`, or clone again. Check with `dir models\session_002` |
| `SHA-256 … does not match` | The model file was modified or corrupted | `git checkout -- models/` |
| `expected exactly one selected model, found 0` | The model hasn't been registered in this database | `python scripts/register_model.py` (section 13.2) |
| `v_ml_training_set differs from the data this model was trained on` | The database holds different data from `data/raw/uswtdb.csv` | Load the shipped CSV with `python scripts/load_data.py`, or retrain with `train_models.py` |
| `ml_report.py` says model files are missing | Expected in a fresh clone | The committed report already holds the results. `train_models.py` regenerates everything |
| A Streamlit page shows "Could not …" | The message names the cause | Usually MySQL isn't running, or sections 12–13 haven't been done |
| Port 8501 already in use | Another Streamlit instance is still running | Stop it with Ctrl+C in its window, or start this one with `--server.port 8502` |
| `UnicodeEncodeError` when redirecting output to a file (`> log.txt`) | The Windows console encoding isn't UTF-8 | Run `set PYTHONUTF8=1` in that window first |

## 19. Verification status

| Step | Status |
|---|---|
| Full pipeline on **macOS** with Python 3.13.5 and MySQL 8.4.13: `init_db`, `load_data`, `register_model`, prediction, Streamlit, all 272 test checks | **Verified** (December 2026) |
| Fresh clone from GitHub on macOS, in a new virtual environment, following this README | **Verified**: 218 checks pass, 54 skipped as expected |
| Expected outputs quoted in sections 12–15 | **Verified** on macOS against MySQL 8.4.13 |
| Windows instructions (section 11), and sections 12–15 on Windows | **Not executed on Windows.** Checked against the source code, the official download pages (python.org, git-scm.com, dev.mysql.com, MySQL Configurator documentation) and PyPI. Every pinned package publishes Windows (`win_amd64`) wheels for Python 3.13. The code uses UTF-8 file I/O and platform-independent paths. The one Windows-specific defect found, the training-data checksum depending on the operating system's line ending, has been fixed and tested by simulating Windows line endings |
| Linux commands (section 16) | **Not executed.** Package names checked against the Ubuntu 24.04 archive |
| Docker (section 17) | **Not executed**; the file has been reviewed only |
| Model retraining (`train_models.py`) on Windows | **Not executed** |

Steps that still need a first run on a real Windows 10 or 11 machine:
- the MySQL MSI and Configurator pages, whose labels can change between MySQL releases;
- `pip install` of the pinned packages;
- the five test suites;
- the Streamlit app.

If anything differs, please open an issue on the repository.

## 20. Repository layout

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
