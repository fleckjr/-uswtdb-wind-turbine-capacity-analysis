# Phase 2 — Relational Schema Design (for review)

Status: **proposal, not implemented yet.** Every figure here was measured on `data/raw/uswtdb.csv` (75,727 rows).

---

## 1. Derived project-grouping key

USWTDB has **no reliable official project identifier**. Phase 1 showed that `p_name` and `eia_id` both fail as keys. Projects are therefore identified by a **derived project-grouping key**:

> **(p_name, p_year, p_tnum, p_cap)** plus a collision disambiguator (§1.3)

This key is a UNIQUE candidate key only. The primary key is a generated surrogate, `project_id`, and `turbine.project_id` is a foreign key to it.

### 1.1 Missing values in the key

| Key column | Rows with NULL | Groups with NULL | Notes |
|---|---|---|---|
| `p_name` | 0 | 0 | Always present (166 names are `unknown …` placeholders) |
| `p_year` | 1,125 | 67 | 1,115 of these rows are `unknown …` projects |
| `p_tnum` | 0 | 0 | |
| `p_cap` | 2,347 | 220 | 2,334 of these rows are `unknown …` projects |

NULLs are kept as NULL, since we don't know the true values and won't invent them. Two NULLs in a key column are treated as **equal** for grouping purposes. A plain `UNIQUE(p_name, p_year, p_tnum, p_cap)` can't enforce this, because MySQL allows any number of rows with NULL in a unique key. Uniqueness is therefore enforced on a **stored generated hash column** that writes NULL as an explicit sentinel (§3, `project.project_key`).

### 1.2 Inconsistencies (flagged, not altered)

| Check | Groups | Handling |
|---|---|---|
| Turbine rows = `p_tnum` | 1,582 | OK |
| Turbine rows < `p_tnum` | 341 | Expected (decommissioned or unmapped turbines). Shown in `v_project_summary` |
| Turbine rows > `p_tnum` | 41 | Source inconsistency. Flagged in `v_project_summary` and logged in `data_quality_log` |
| Same name and year but different `p_tnum`/`p_cap` | 52 name-years | Treated as separate phases. That's the purpose of the 4-column key |
| Name variants differing only in case or whitespace | 0 | Names used as-is |
| Mixed onshore/offshore within a group | 0 | OK |

### 1.3 Collisions (one key covering unrelated turbines)

A group counts as a **collision** if its turbines fall in more than one state **and** the state centroids are more than **50 km** apart. Five groups span two states. The distances fall cleanly into two clusters, so the threshold doesn't depend on fine-tuning:

| Group | States | Max centroid distance | Decision |
|---|---|---|---|
| Stateline Wind Project (83.16 MW) | OR, WA | 1.6 km | Real cross-border project. **Keep as one** |
| Stateline Wind Project (176.88 MW) | OR, WA | 3.0 km | **Keep as one** |
| Klondike I (2001, 16, 24.0) | OR, AK | 2,492 km | Collision. 1 AK turbine is mislabelled, so **split by state** |
| unknown Custer County (NULL, 54, NULL) | MT, OK | 1,370 km | Two different Custer Counties. **Split by state** |
| unknown Grant County (NULL, 78, NULL) | SD, WV | 1,594 km | Two different Grant Counties. **Split by state** |

When a group is split, `project.key_disambiguator` stores the state code. For every other project it holds `''`. Result: **1,964 groups become 1,967 projects.** Each split is recorded in `data_quality_log`, and the ingestion SQL recomputes the rule on every run, so nothing is hand-coded.

---

## 2. ER diagram

```mermaid
erDiagram
    STATE ||--o{ COUNTY : contains
    COUNTY |o--o{ TURBINE : "located in"
    PROJECT ||--|{ TURBINE : contains
    MANUFACTURER |o--o{ TURBINE_MODEL : produces
    TURBINE_MODEL |o--o{ TURBINE : "instance of"
    INGESTION_RUN ||--o{ STG_USWTDB_RAW : "last loaded by"
    INGESTION_RUN ||--o{ DATA_QUALITY_LOG : records
    ML_MODEL_RUN ||--|{ ML_MODEL_METRIC : evaluated_by
    ML_MODEL_RUN ||--o{ ML_FEATURE_IMPORTANCE : explains
    ML_MODEL_RUN ||--o{ PREDICTION : produced
    MANUFACTURER |o--o{ PREDICTION : "input"
    TURBINE_MODEL |o--o{ PREDICTION : "input"
    STATE |o--o{ PREDICTION : "input"

    STATE { char2 state_code PK }
    COUNTY { char5 county_fips PK  char2 state_code FK }
    PROJECT { int project_id PK  char64 project_key UK }
    MANUFACTURER { smallint manufacturer_id PK  varchar name UK }
    TURBINE_MODEL { smallint model_id PK  smallint manufacturer_id FK  varchar model_key UK }
    TURBINE { int case_id PK  int project_id FK  smallint model_id FK  char5 county_fips FK }
    STG_USWTDB_RAW { int case_id PK  int last_run_id FK }
    INGESTION_RUN { int run_id PK }
    DATA_QUALITY_LOG { int log_id PK  int run_id FK }
    ML_MODEL_RUN { int model_run_id PK }
    ML_MODEL_METRIC { int model_run_id PK  enum split PK }
    ML_FEATURE_IMPORTANCE { int model_run_id PK  varchar feature PK  enum method PK }
    PREDICTION { bigint prediction_id PK  int model_run_id FK }
```

`STG_USWTDB_RAW` and `TURBINE` share `case_id` in a 1:1 lineage relationship. It isn't an FK, so staging can hold rows that are later rejected.

---

## 3. Table definitions

Engine: InnoDB, charset `utf8mb4`, MySQL 8.4. NN = NOT NULL, GEN = generated column.

### Reference / location

**`state`**: seeded from a static list of US states and territories (USPS codes, US Census regions).
| Column | Type | Constraints |
|---|---|---|
| state_code | CHAR(2) | **PK** |
| state_name | VARCHAR(40) | NN, UNIQUE |
| census_region | VARCHAR(20) | NN (Northeast/Midwest/South/West/Territory) |

**`county`**: built from distinct (`t_fips`, `t_county`, `t_state`). The FD `fips → county, state` holds with 0 violations.
| Column | Type | Constraints |
|---|---|---|
| county_fips | CHAR(5) | **PK** (left-padded, e.g. `02013`) |
| county_name | VARCHAR(60) | NN |
| state_code | CHAR(2) | NN, **FK → state** |
| | | UNIQUE(state_code, county_name) |

### Technology

**`manufacturer`**: 63 names as reported. Rebrands (GE Wind / GE Vernova) are **not** merged, because the data doesn't describe corporate relationships.
| Column | Type | Constraints |
|---|---|---|
| manufacturer_id | SMALLINT UNSIGNED AUTO_INCREMENT | **PK** |
| manufacturer_name | VARCHAR(100) | NN, UNIQUE |

**`turbine_model`**: 354 rows = 346 full (manufacturer, model) pairs + 7 manufacturer-only + 1 model-only. 11 turbines have a manufacturer but no model, and 10 (`Danwind 23/160`) have a model but no manufacturer. Both are kept, so either column may be NULL, and uniqueness is enforced on a generated key.
| Column | Type | Constraints |
|---|---|---|
| model_id | SMALLINT UNSIGNED AUTO_INCREMENT | **PK** |
| manufacturer_id | SMALLINT UNSIGNED | NULL, **FK → manufacturer** |
| model_name | VARCHAR(40) | NULL |
| model_key | VARCHAR(160) GEN STORED | `CONCAT(IFNULL(manufacturer_id,0),'|',IFNULL(model_name,''))`, **UNIQUE** |
| | | CHECK(manufacturer_id IS NOT NULL OR model_name IS NOT NULL) |

`rated_capacity` and `rotor_diameter` are **not** stored here. `(manu, model) → t_cap` fails for 35 models and `→ t_rd` fails for 10, so these are turbine attributes.

### Projects and turbines

**`project`**
| Column | Type | Constraints |
|---|---|---|
| project_id | INT UNSIGNED AUTO_INCREMENT | **PK** (generated surrogate) |
| project_name | VARCHAR(100) | NN |
| online_year | SMALLINT | NULL, CHECK 1975–2035 |
| turbine_count | SMALLINT UNSIGNED | NN, CHECK > 0 (as reported, `p_tnum`) |
| project_capacity_mw | DECIMAL(8,3) | NULL, CHECK ≥ 0. **Stored for analytics only, never an ML feature** |
| key_disambiguator | CHAR(2) | NN DEFAULT '' (state code only for collision splits) |
| is_name_unknown | BOOLEAN GEN VIRTUAL | `project_name LIKE 'unknown%'` |
| project_key | CHAR(64) GEN STORED | `SHA2(CONCAT_WS('|', project_name, IFNULL(online_year,'<NULL>'), turbine_count, IFNULL(project_capacity_mw,'<NULL>'), key_disambiguator), 256)`, **UNIQUE** |
| | | INDEX(online_year) |

**`turbine`**: one row per source record (`case_id`).
| Column | Type | Constraints |
|---|---|---|
| case_id | INT UNSIGNED | **PK** (official USWTDB ID: stable, unique, used as a natural key) |
| project_id | INT UNSIGNED | NN, **FK → project** |
| model_id | SMALLINT UNSIGNED | NULL, **FK → turbine_model** (3,287 turbines with neither manufacturer nor model) |
| county_fips | CHAR(5) | NULL, **FK → county** (NULL for 74 federal-water offshore and 19 unknown-location rows) |
| rated_capacity_kw | SMALLINT UNSIGNED | NULL, CHECK 1–20000. **Target** |
| hub_height_m | DECIMAL(5,1) | NULL, CHECK (0, 300] |
| rotor_diameter_m | DECIMAL(5,1) | NULL, CHECK (0, 300] |
| total_height_m | DECIMAL(5,1) | NULL, CHECK (0, 400] and ≥ hub_height_m |
| is_retrofit | BOOLEAN | NN |
| retrofit_year | SMALLINT | NULL, CHECK (is_retrofit=1) = (retrofit_year IS NOT NULL) |
| is_offshore | BOOLEAN | NN |
| attr_confidence | TINYINT UNSIGNED | NN, CHECK 1–3 |
| loc_confidence | TINYINT UNSIGNED | NN, CHECK 1–3 |
| image_date_utc | DATETIME | NULL (source is ISO-8601 with offset, converted to UTC) |
| image_source | VARCHAR(20) | NN, CHECK IN (5 known sources) |
| longitude | DECIMAL(10,6) | NN, CHECK −180–180 |
| latitude | DECIMAL(9,6) | NN, CHECK −90–90 |
| faa_ors | VARCHAR(12) | NULL (not unique: 19 duplicates) |
| faa_asn | VARCHAR(20) | NULL |
| eia_plant_id | INT UNSIGNED | NULL (not dependent on project, so kept here) |
| usgs_pr_id | INT UNSIGNED | NULL |
| | | INDEX(rated_capacity_kw), INDEX(rotor_diameter_m), INDEX(project_id) and INDEX(model_id) (auto-created for FKs) |

`t_rsa` is **not stored**, because it's exactly π(d/2)² (a transitive, derived dependency). Views compute it, and the source value stays in staging. `t_ttlh` **is kept**: it's a reported value, and 0.03% of rows don't equal hub + radius.

### Ingestion and lineage

**`stg_uswtdb_raw`**: all 30 source columns stored verbatim as `VARCHAR`/`TEXT`, with the original names, plus the columns below.
| Extra column | Type | Constraints |
|---|---|---|
| case_id | INT UNSIGNED | **PK** |
| row_hash | CHAR(64) | NN (SHA-256 of the raw line, used for change detection) |
| validation_status | ENUM('valid','rejected') | NN |
| reject_reason | VARCHAR(200) | NULL |
| last_run_id | INT UNSIGNED | NN, **FK → ingestion_run** |

**`ingestion_run`**: run_id **PK**, started_at, finished_at, source_file, source_sha256, rows_read, rows_staged_new, rows_staged_changed, rows_rejected, turbines_inserted, turbines_updated, values_cleaned, status ENUM('running','success','failed').

**`data_quality_log`**: log_id **PK**, run_id **FK → ingestion_run**, column_name, issue_code (e.g. `PLACEHOLDER_-9999`, `LITERAL_MISSING`, `STATE_NA_OFFSHORE`, `KEY_COLLISION_SPLIT`, `ROWS_GT_TNUM`, `RSA_MISMATCH`), action ENUM('set_null','mapped','flagged','rejected','split'), affected_rows INT. This holds aggregated counts per run, so cleaning decisions are auditable without storing about 100k per-cell rows.

### Machine learning

**`ml_model_run`**: model_run_id **PK**, model_name, algorithm, feature_set ENUM('design','design_plus_model'), features JSON, hyperparameters JSON, split_strategy ('GroupShuffleSplit by project_id'), random_seed, n_train_rows, n_test_rows, n_train_projects, n_test_projects, training_view, training_data_sha256, artifact_path, library_versions JSON, trained_at, is_selected BOOLEAN.

**`ml_model_metric`**: PK(model_run_id **FK**, split ENUM('train','test','cv_mean','cv_std')), r2, rmse_kw, mae_kw (DOUBLE).

**`ml_feature_importance`**: PK(model_run_id **FK**, feature_name, method ENUM('permutation','impurity','coefficient')), importance, importance_std.

**`prediction`**: prediction_id BIGINT **PK**, model_run_id **FK → ml_model_run** NN, created_at, rotor_diameter_m, hub_height_m, online_year, turbine_count, manufacturer_id **FK** NULL, model_id **FK** NULL, state_code **FK** NULL, is_offshore, latitude, longitude, predicted_capacity_kw DOUBLE NN, input_json JSON (the exact feature vector, for reproducibility). The inputs are typed columns with FKs, so previous predictions can be queried and joined like any other data.

### Views

| View | Purpose |
|---|---|
| `v_turbine_detail` | turbine ⋈ project ⋈ model ⋈ manufacturer ⋈ county ⋈ state, plus computed swept area |
| `v_project_summary` | per project: turbine rows vs `turbine_count`, mismatch flag, average capacity, states spanned |
| `v_ml_training_set` | rows with capacity, rotor, hub and year. **Excludes `p_cap`, swept area and total height**, and exposes `project_id` as the split group |
| `v_capacity_by_year` | yearly average and median capacity, rotor and hub |
| `v_model_leaderboard` | latest test metrics per model run |

---

## 4. Primary and foreign keys

| Table | PK | FKs |
|---|---|---|
| state | state_code (natural) | — |
| county | county_fips (natural) | state_code → state |
| manufacturer | manufacturer_id (surrogate) | — |
| turbine_model | model_id (surrogate) | manufacturer_id → manufacturer |
| project | project_id (**generated surrogate**) | — |
| turbine | case_id (natural, official) | project_id → project, model_id → turbine_model, county_fips → county |
| stg_uswtdb_raw | case_id | last_run_id → ingestion_run |
| ingestion_run | run_id | — |
| data_quality_log | log_id | run_id → ingestion_run |
| ml_model_run | model_run_id | — |
| ml_model_metric | (model_run_id, split) | model_run_id → ml_model_run (ON DELETE CASCADE) |
| ml_feature_importance | (model_run_id, feature_name, method) | model_run_id → ml_model_run (ON DELETE CASCADE) |
| prediction | prediction_id | model_run_id → ml_model_run, manufacturer_id, model_id, state_code |

Core FKs use `ON DELETE RESTRICT`, so a project with turbines can't be deleted.

---

## 5. Normalization decisions

- **1NF**: `Geo Point` (a "lat, lon" string) and `Geo Shape` (GeoJSON) aren't atomic and duplicate `xlong`/`ylat`. They're kept only in staging. Every core column holds a single value.
- **2NF**: every core table has a single-column PK, so partial dependencies can't occur. In the composite-key ML tables, every non-key column depends on the whole key.
- **3NF, transitive dependencies removed**:
  - `fips → county_name, state`: moved to `county` and `state`. The turbine stores only `county_fips`.
  - The project attributes (`p_name`, `p_year`, `p_tnum`, `p_cap`) depend on the project, not the turbine, so they move to `project`.
  - `model → manufacturer`: the turbine references a model, and the model references its manufacturer.
  - `t_rd → t_rsa`: the derived column is dropped and computed in views.
- **BCNF**: in `county`, both `county_fips` and (`state_code`, `county_name`) are candidate keys, and every determinant is a key. In `project`, the only non-trivial determinants are `project_id` and `project_key`.
- **Deliberately not normalized further**, based on the FD checks:
  - `rated_capacity_kw` and `rotor_diameter_m` stay on `turbine`, because the model doesn't determine them.
  - `eia_plant_id` stays on `turbine`, because it isn't determined by the project.
  - `total_height_m` is kept because it's reported independently.
  - Manufacturers aren't merged.
  - `image_source` (5 values) stays a CHECK-constrained column instead of a lookup table, because it has no dependent attributes.

---

## 6. Idempotent, reproducible ingestion (implemented in Phase 3)

1. **Python** streams the CSV as plain text. This keeps `"NA"` as a literal, and with no type guessing, `"missing"` stays a string. It computes the file's SHA-256 and each row's hash, then upserts into `stg_uswtdb_raw` with `INSERT … ON DUPLICATE KEY UPDATE` on `case_id`. Unchanged rows are no-ops.
2. **SQL** (the database does the transformation work) runs `INSERT … SELECT … ON DUPLICATE KEY UPDATE` from staging into:
   - `state` (seed)
   - `county` (keyed on `county_fips`)
   - `manufacturer` (on name)
   - `turbine_model` (on `model_key`)
   - `project` (on `project_key`, after the collision CTE)
   - `turbine` (on `case_id`)

   Placeholders become NULL in this step, and cleaning counts are written to `data_quality_log`.
3. All of this runs in **one transaction per run**. Re-running on the same file gives 0 new and 0 changed rows and no duplicates. A new USWTDB release updates rows in place.
4. Validation rules reject a row only if it breaks a hard constraint: an unparseable number, a value out of range, or a missing `case_id`. The current file is expected to have **0 rejects**. Rows with missing values are kept.
