# Phase 3: MySQL Database and Ingestion Pipeline

Status: **implemented and tested against the real dataset** (75,727 rows) on MySQL 8.4.0.
Live evidence is in [`reports/ingestion_report.md`](../reports/ingestion_report.md) and
[`reports/pipeline_checks.md`](../reports/pipeline_checks.md) (23/23 checks passed).

## 1. Final ER diagram

```mermaid
erDiagram
    STATE ||--o{ COUNTY : "contains"
    COUNTY |o--o{ TURBINE : "located in"
    PROJECT ||--|{ TURBINE : "groups"
    MANUFACTURER |o--o{ TURBINE_MODEL : "produces"
    TURBINE_MODEL |o--o{ TURBINE : "instance of"
    INGESTION_RUN ||--o{ STG_USWTDB_RAW : "first / last changed by"
    INGESTION_RUN ||--o{ DATA_QUALITY_LOG : "records"
    STG_USWTDB_RAW ||--|| STG_TURBINE_CLEAN : "case_id (rebuilt each run)"
    STG_TURBINE_CLEAN ||--o| TURBINE : "case_id (valid rows)"
    ML_MODEL_RUN ||--|{ ML_MODEL_METRIC : "evaluated by"
    ML_MODEL_RUN ||--o{ ML_FEATURE_IMPORTANCE : "explained by"
    ML_MODEL_RUN ||--o{ PREDICTION : "produced"
    MANUFACTURER |o--o{ PREDICTION : "input"
    TURBINE_MODEL |o--o{ PREDICTION : "input"
    STATE |o--o{ PREDICTION : "input"

    STATE {
        char2 state_code PK
        char2 state_fips UK
        varchar state_name UK
        enum census_region
    }
    COUNTY {
        char5 county_fips PK
        varchar county_name
        char2 state_code FK
    }
    MANUFACTURER {
        smallint manufacturer_id PK
        varchar manufacturer_name UK
    }
    TURBINE_MODEL {
        smallint model_id PK
        smallint manufacturer_id FK "nullable"
        varchar model_name "nullable"
        varchar model_key UK "generated"
    }
    PROJECT {
        int project_id PK "generated surrogate"
        varchar project_name
        smallint online_year "nullable"
        smallint turbine_count
        decimal project_capacity_mw "nullable, analytics only"
        char2 key_disambiguator
        tinyint is_name_unknown "generated"
        char64 project_key UK "generated SHA-256"
    }
    TURBINE {
        int case_id PK
        int project_id FK
        smallint model_id FK "nullable"
        char5 county_fips FK "nullable"
        smallint rated_capacity_kw "target"
        decimal hub_height_m
        decimal rotor_diameter_m
        decimal total_height_m
        tinyint is_offshore
        decimal latitude
        decimal longitude
    }
    STG_USWTDB_RAW {
        int case_id PK
        varchar t_x "30 raw text columns"
        char64 row_hash
        int first_run_id FK
        int last_changed_run_id FK
        enum validation_status
    }
    STG_TURBINE_CLEAN {
        int case_id PK
        varchar reject_reason
    }
    INGESTION_RUN {
        int run_id PK
        enum status
        char64 source_sha256
    }
    DATA_QUALITY_LOG {
        int log_id PK
        int run_id FK
        varchar issue_code
        int affected_rows
    }
    ML_MODEL_RUN {
        int model_run_id PK
        enum feature_set
    }
    ML_MODEL_METRIC {
        int model_run_id PK
        enum split PK
    }
    ML_FEATURE_IMPORTANCE {
        int model_run_id PK
        varchar feature_name PK
        enum method PK
    }
    PREDICTION {
        bigint prediction_id PK
        int model_run_id FK
    }
```

There are **14 tables, 5 views, 14 foreign keys, 27 CHECK constraints and 24 secondary or unique indexes** (counted from `information_schema`).

> **Phase 5 update:** two ML tables were added, `ml_training_session` and `ml_split_project`, and the split details moved out of `ml_model_run`, giving 16 tables. See `reports/phase5_ml_report.md` §3.

**One change from the Phase 2 design:** I added **`stg_turbine_clean`**, a typed working table between raw staging and the core tables. All cleaning happens in SQL, and the results are stored in this table so each rule's outcome can be inspected. A plain temporary table couldn't be used for this: MySQL doesn't allow a TEMPORARY table to be referenced twice in one query, and the collision check needs a self-join. Adding the table doesn't change the normalized core schema.

## 2. Files

| File | Purpose |
|---|---|
| `sql/01_schema.sql` | All tables, PKs, FKs, UNIQUE, CHECK constraints and indexes (`CREATE TABLE IF NOT EXISTS`) |
| `sql/02_seed_reference.sql` | 56 states and territories with FIPS codes and Census regions (upsert) |
| `sql/03_views.sql` | The 5 views (`CREATE OR REPLACE`) |
| `sql/10_transform.sql` | 27 named SQL steps: cleaning, collision split, dimension and fact upserts, data-quality findings |
| `src/wtdb/config.py` | Reads connection settings from `.env` (no credentials in code) |
| `src/wtdb/db.py` | SQLAlchemy engine; SQL script and step parser |
| `src/wtdb/ingest.py` | Ingestion pipeline: CSV → staging → transform, in one transaction |
| `src/wtdb/audit.py` | Table fingerprints, row counts, an independent re-implementation of `project_key` |
| `scripts/init_db.py` | Creates or upgrades the schema (`--reset` to drop and recreate) |
| `scripts/load_data.py` | Loads the CSV (`--simulate-failure STEP` for the rollback demo) |
| `scripts/db_report.py` | Writes `reports/ingestion_report.md` |
| `scripts/check_pipeline.py` | Runs 23 end-to-end checks and writes `reports/pipeline_checks.md` |
| `docker-compose.yml`, `.env.example`, `.gitignore`, `requirements.txt` | Reproducible environment |

## 3. The five pre-implementation checks

### 3.1 Deterministic `project_key`
- **Definition:** `project_key = SHA2(CONCAT_WS('|', project_name, IFNULL(year,'<NULL>'), turbine_count, IFNULL(capacity,'<NULL>'), key_disambiguator), 256)`. It's a STORED generated column with a UNIQUE constraint.
- **Missing values:** a NULL becomes the explicit text `<NULL>`. `CONCAT_WS` normally skips NULLs, which would make `(year NULL, cap 5)` and `(year 5, cap NULL)` look the same; the explicit marker prevents that. A plain `UNIQUE(name, year, count, cap)` would accept duplicate rows when any column is NULL. `project_key` rejects them, and a test confirms this.
- **Data types:** the hash is computed over the stored typed values, not the raw text. `DECIMAL(8,3)` always renders with three decimals, so `24`, `24.0` and `24.000` all hash as `24.000`. Years and turbine counts are integers.
- **Text normalization:** values are trimmed, runs of internal whitespace are collapsed to one space, and placeholders become NULL. Key text uses `utf8mb4_bin`, so the UNIQUE index, the joins and the hash all compare bytes in exactly the same way. Case is preserved; the data has 0 names that differ only in case or spacing.
- **Evidence:**
  - A separate Python implementation (`audit.python_project_key`) reproduces all 1,967 MySQL keys with 0 differences.
  - Dropping and reloading the database assigns identical `project_id`, `model_id` and `manufacturer_id` values, because inserts are `ORDER BY` the natural key.

### 3.2 County FIPS validation without losing turbines
- **Validation:** a FIPS code must be 4–5 digits. It's left-padded to 5, and its first 2 digits must equal the row's `state.state_fips`.
- **Failures:** if any of these fail, or the county has no name and doesn't already exist, **only the county link is set to NULL. The turbine is kept.** Row rejection is reserved for values the core table needs to be valid (`p_name`, `p_tnum`, coordinates, flags, confidence values, imagery source, retrofit consistency).
- **Real data:** 712 counties, 0 prefix mismatches. 93 turbines have no county: 74 federal-water offshore and 19 with the unrecognized state `missi`. All 75,727 turbines were loaded.
- **Test:** inside a rolled-back transaction I injected a mismatched FIPS, a non-numeric FIPS, a `-9999` placeholder, and an unknown FIPS with no county name. All 4 turbines stayed valid with county set to NULL.

### 3.3 Transactions and rollback
- **Run registration:** the `ingestion_run` row is committed first, in its own short transaction, so even failed attempts are recorded.
- **One transaction for everything else:** staging, all 27 transform steps, the data-quality log and the final run totals. On any exception the pipeline runs `ROLLBACK` and marks the run `failed` with the error message.
- **No implicit commits:** the pipeline contains no DDL, TRUNCATE or other statement that would commit part-way through.
- **One load at a time:** `GET_LOCK('uswtdb_ingest')` prevents two loads from running at once.
- **Test:** a run with 3 changed rows was made to fail after `turbine_update`. Afterwards, the core and staging content fingerprints matched the pre-run state exactly, and the run was recorded as failed with no data-quality rows.

### 3.4 Idempotency
- **Staging:** rows are compared by SHA-256 hash. New `case_id`s are inserted, changed rows are updated, and unchanged rows are never written.
- **Dimension tables:** `INSERT … SELECT … WHERE NOT EXISTS` on each natural key. This avoids the AUTO_INCREMENT gaps that `ON DUPLICATE KEY` causes.
- **Turbines:** new turbines are inserted, and an `UPDATE` touches only rows where at least one column differs (NULL-safe `<=>` comparison).
- **Evidence:**
  - The second load of the same file reported 0 new, changed, inserted or updated rows.
  - Row counts and full-content SHA-256 fingerprints of all 8 core and staging tables were identical before and after.
  - A file with 3 changed hub heights updated exactly 3 turbines. Reloading the original reverted exactly those 3.
- **What grows on every run:** `ingestion_run` and `data_quality_log`. They're an audit trail, one entry per run, not data records.

### 3.5 Four vs five views
The Phase 2 table correctly listed **five** views. The word "four" in my Phase 2 summary was an error. All five are implemented and each has a use:

| View | Rows | Justification |
|---|---|---|
| `v_turbine_detail` | 75,727 | The fully joined record behind most analytical queries. Swept area is computed here instead of stored (3NF) |
| `v_project_summary` | 1,967 | Checks project consistency (turbine rows vs reported `p_tnum`) and gives per-project aggregates |
| `v_ml_training_set` | 72,047 | The only source the ML pipeline reads. It enforces the exclusion of `p_cap`, swept area and total height |
| `v_capacity_by_year` | 41 | Capacity, rotor and hub trends by installation year |
| `v_model_leaderboard` | 0 now | Model comparison. It fills in Phase 5 from `ml_model_run` and `ml_model_metric` |

## 4. Results on the real dataset

| Table | Rows |
|---|---|
| stg_uswtdb_raw | 75,727 |
| stg_turbine_clean | 75,727 |
| state | 56 |
| county | 712 |
| manufacturer | 62 |
| turbine_model | 354 (346 full pairs, 7 manufacturer-only, 1 model-only) |
| project | 1,967 (1,964 groups, plus 3 split by collision) |
| turbine | 75,727 (0 rejected, 0 unparseable) |

- **Values cleaned per run:** 151,652. These are placeholder cells, plus the offshore and unrecognized state codes.
- **Load times:** first load about 22 s, re-load about 11 s.
- **Phase 1 corrections from the actual load:**
  - There are 62 manufacturers, not 63: the earlier count included the literal `missing`.
  - There are 712 counties, not 713: the earlier count included the literal `NA`.

## 5. How to run

See the README "Quick start". In short:

```bash
cp .env.example .env            # set your own passwords
docker compose up -d            # MySQL 8.4 (wait until healthy)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py       # tables, constraints, indexes, seed data, views
python scripts/load_data.py     # ingest data/raw/uswtdb.csv
python scripts/db_report.py     # reports/ingestion_report.md
python scripts/check_pipeline.py   # 21 checks; --rebuild adds 2 more (drops ALL tables and reloads)
```

**Testing note:** Docker isn't installed on the development machine, so these results come from a local Anaconda `mysqld` 8.4.0 running with the same settings: an app user with privileges only on `uswtdb`, `STRICT_TRANS_TABLES`, and binary logging enabled. `docker-compose.yml` uses the official `mysql:8.4` image but hasn't been run here yet.
