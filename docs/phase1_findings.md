# Phase 1 — Dataset Inspection and Proposed Architecture

All numbers below come from `scripts/profile_dataset.py` run on `data/raw/uswtdb.csv`.

## 1. Files

| File | Source | Notes |
|---|---|---|
| `data/raw/uswtdb.csv` | `~/Downloads/united-states-wind-turbine-database.csv` | 24.5 MB, UTF-8 **with BOM**, 75,727 rows × 30 cols |
| `docs/reference/Wind_Turbine_Mid_Project_Progress.pptx` | `~/Downloads` | Mid-project slides (research question, leakage plan, model ladder) |

`~/Downloads/united-states-wind-turbine-database (1).csv` has the same rows in a different order, so it isn't copied. The `.xlsx` is the same data in another format and isn't needed.

## 2. Columns and data quality

Missing-value placeholders: numeric columns use `-9999`, text columns use the literal `missing`, and `t_img_date` is sometimes an empty string.

| Column | Meaning | Type | Missing | Notes |
|---|---|---|---|---|
| `Geo Point`, `Geo Shape` | Portal-added geometry | text/JSON | 0 | Same as `ylat`/`xlong`. Keep in staging only |
| `case_id` | USWTDB turbine ID | int | 0 | **Unique → turbine PK** |
| `faa_ors`, `faa_asn` | FAA obstruction IDs | text | 3,463 / 3,617 | `faa_ors` has 19 duplicates, so it can't be UNIQUE |
| `usgs_pr_id` | Legacy USGS ID | int | 39,469 | Mostly empty |
| `eia_id` | EIA plant ID | int | 3,615 | **Not** a project key (see §3) |
| `t_state` | State | char(2) | 0* | 49 values incl. GU, PR. The 79 offshore rows use the code `NA` and 19 rows have the truncated value `missi` (Atlantic coordinates, no county or capacity) |
| `t_county`, `t_fips` | County / FIPS | text / int | 19 | `t_fips → t_county, t_state` holds with 0 violations |
| `p_name` | Project name | text | 0 | 1,777 names. 166 are `unknown …` placeholders covering 2,470 turbines |
| `p_year` | Online year | int | 1,125 | 1982–2025 |
| `p_tnum` | Turbines in project | int | 0 | 1–664 |
| `p_cap` | Project capacity (MW) | decimal | 2,347 | **Leakage** |
| `t_manu` | Manufacturer | text | 3,297 | 63 values |
| `t_model` | Model | text | 3,298 | 327 values, some numeric-looking (`180`, `120`) |
| **`t_cap`** | **Rated capacity (kW)** | int | **3,282** | 50–13,000, median 2,000. Target |
| `t_hh` | Hub height (m) | decimal | 3,670 | 19–137.5 |
| `t_rd` | Rotor diameter (m) | decimal | 3,527 | 13.4–220 |
| `t_rsa` | Swept area (m²) | decimal | 3,527 | Derived from `t_rd` |
| `t_ttlh` | Tip height (m) | decimal | 3,688 | Derived from `t_hh` and `t_rd` |
| `t_retrofit`, `t_retro_yr` | Retrofit flag / year | bool / int | – / 67,247 | Consistent: year is present exactly when flag = 1 (8,480 rows) |
| `t_offshore` | Offshore flag | bool | 0 | 79 turbines in 5 projects |
| `t_conf_atr`, `t_conf_loc` | Confidence 1–3 | tinyint | 0 | |
| `t_img_date`, `t_img_src` | Imagery metadata | datetime / text | 6,349 | |
| `xlong`, `ylat` | Coordinates | decimal | 0 | One positive longitude (Guam, valid) |

Other checks:
- No numeric dimension is zero or negative once `-9999` is treated as missing.
- No duplicate coordinates.
- No duplicate rows after excluding the ID columns.
- Of the 3,282 rows missing `t_cap`, 3,281 are also missing the manufacturer. These are unidentified turbines, mostly from 1982–2000 (1,469 rows). I'll keep them in the database but leave them out of training, since they have no target value.
- 72,047 rows have `t_cap`, `t_rd`, `t_hh` and `p_year` all present and can be used for modelling.

Note on parsing: if the CSV is read with default settings, pandas and many CSV readers turn the offshore state code `"NA"` into NULL. The ingestion step must read it as text and map it explicitly.

## 3. Keys and functional dependencies

I tested each relationship below on the data instead of assuming it holds.

| Dependency | Groups | Groups that break it | Result |
|---|---|---|---|
| `case_id → everything` | 75,727 | 0 | Turbine PK |
| `t_fips → t_county, t_state` | 713 | 0 | Holds, so county gets its own table |
| `p_name → p_year` | 1,777 | 96 | Broken: names repeat across phases and repowerings |
| `p_name → t_state` | 1,777 | 19 | Broken: some names are used in more than one state |
| `p_name → eia_id` / `eia_id → p_name` | 1,777 / 1,327 | 148 / 128 | Broken in both directions: EIA plant ≠ project |
| `t_model → t_manu` | 326 | 21 | Broken: rebrands (GE Wind/GE Vernova, Siemens/SGRE, Gamesa/SGRE) and shared names (`V82`: Vestas and Vensys) |
| `(t_manu, t_model) → t_cap` | 346 | 35 | Broken: the same model is sold at several ratings (e.g. GE2.0-116 at 2,000/2,075/2,100 kW) |
| `(t_manu, t_model) → t_rd` | 346 | 10 | Broken |

**There is no reliable project identifier in the source.** My proposed natural key is (`p_name`, `p_year`, `p_tnum`, `p_cap`). It produces 1,964 projects. Each one has a consistent year, size and capacity by construction. Some details:
- 1,582 of these projects have exactly `p_tnum` turbine rows. The rest differ, mostly by having fewer rows, which is expected for decommissioned or unmapped turbines.
- 248 projects span more than one county and 5 span more than one state. So county and state belong to the turbine, not the project.
- 65 projects have more than one `eia_id`. So `eia_id` also stays on the turbine.
- The 166 `unknown …` projects are grouped by area. I'll keep them, but mark them with an `is_name_unknown` flag.

## 4. Leakage and redundancy (confirmed)

- **`t_rsa`** equals π·(`t_rd`/2)² in 99.99% of rows. It's a pure function of rotor diameter, so I'll exclude it as a predictor. It could also be a generated column.
- **`t_ttlh`** equals `t_hh` + `t_rd`/2 within 1 m in 99.97% of rows. It's redundant, so I'll exclude it (and can run an optional sensitivity check).
- **`p_cap`** correlates 0.988 with `p_tnum × t_cap / 1000`, and 77% of rows match within 1%. So `p_cap / p_tnum` mostly reproduces the target. I'll exclude it as a predictor, along with any feature derived from it. `p_tnum` alone is fine to use.
- **`t_model`** names usually encode the rating (e.g. `GE2.8-127` contains 2.8 MW). I'll train models with and without it, as you asked.
- Correlation with `t_cap`: `t_rsa` 0.90, `t_rd` 0.87, `t_ttlh` 0.83, `t_hh` 0.70, `p_year` 0.69, `p_tnum` −0.20.

## 5. Proposed schema (detailed in Phase 2)

```mermaid
erDiagram
  manufacturer ||--o{ turbine_model : makes
  turbine_model ||--o{ turbine : "is model of"
  project ||--o{ turbine : contains
  county ||--o{ turbine : "located in"
  state ||--o{ county : contains
  ml_model_run ||--o{ ml_model_metric : has
  ml_model_run ||--o{ ml_feature_importance : has
  ml_model_run ||--o{ prediction : produced
  stg_uswtdb_raw ||..|| turbine : "case_id"
  ingestion_log
```

- **`stg_uswtdb_raw`**: every source column stored as text, exactly as in the file, keyed by `case_id`. This preserves the original data.
- **`state`**: (`state_code` PK, `state_name`). Offshore turbines and the 19 `missi` rows have NULL location in `turbine`, with `is_offshore` recorded.
- **`county`**: (`fips` PK, `county_name`, `state_code` FK).
- **`manufacturer`**: (`manufacturer_id` PK, `name` UNIQUE). I'll keep all 63 names as reported. Rebrands won't be merged, because the data says nothing about corporate relationships.
- **`turbine_model`**: (`model_id` PK, `manufacturer_id` FK, `model_name`, UNIQUE(`manufacturer_id`, `model_name`)). Capacity and rotor size stay on `turbine`, because the FD checks above show the model doesn't determine them.
- **`project`**: (`project_id` surrogate PK, `p_name`, `p_year`, `p_tnum`, `p_cap`, `is_name_unknown`, UNIQUE on the natural key). Because the natural key includes nullable columns, uniqueness will be enforced through a hash or "sentinel" column. I'll settle this in Phase 2.
- **`turbine`**: `case_id` PK and FKs to project, model and county. Holds the design attributes (`t_cap`, `t_hh`, `t_rd`, `t_ttlh`), `t_rsa` as a stored generated column, the retrofit, offshore and confidence fields, imagery metadata, coordinates and the FAA/EIA/USGS IDs. CHECK constraints cover ranges and retrofit consistency.
- **`ingestion_log`**: one row per run with the counts of rows read, inserted, updated, rejected and cleaned.
- **`ml_model_run`**, **`ml_model_metric`**, **`ml_feature_importance`**, **`prediction`**: ML metadata and results, plus a history of user predictions with the inputs they entered.
- **Views**: e.g. `v_turbine_full` (turbine joined to everything), `v_ml_training_set`, `v_capacity_by_year`.
- **Idempotent loads**: re-running the load must not create duplicates. Staging uses `INSERT … ON DUPLICATE KEY UPDATE` on `case_id`, and dimension tables upsert on their UNIQUE natural keys.

## 6. ML plan (confirmed by the data)

- Training data is read from MySQL through `v_ml_training_set`, not from the CSV.
- **Train/test split by project**: `GroupShuffleSplit` and `GroupKFold` with `project_id` as the group, so turbines from the same project never appear in both sets.
- **Feature sets**:
  - (A) design and context: `t_rd`, `t_hh`, `p_year`, `p_tnum`, manufacturer (rare makers grouped), offshore flag, state/region, lat/long.
  - (B) set A plus `t_model`.
  - Never used: `p_cap`, `t_rsa`, `t_ttlh`.
- **Models**: linear regression, decision tree, random forest and gradient boosting, scored on R², RMSE and MAE. Feature importance will use permutation importance on the test set.

## 7. Environment on this machine

- Python 3.13.5, pandas 2.2.3, NumPy 2.1.3, scikit-learn 1.6.1 (Anaconda).
- MySQL 8.4.0 server and client available from Anaconda (`/opt/anaconda3/bin/mysqld`).
- **Docker is not installed.** I'll still write `docker-compose.yml` using the `mysql:8.4` image (MySQL 8 LTS) for the instructor, but I can't test it here unless Docker Desktop is installed. Until then I can test against the local Anaconda `mysqld`.

## 8. Repository and dataset

USWTDB is a US government public-domain dataset. The 24.5 MB CSV is under GitHub's 50 MB warning limit, so I recommend committing it to `data/raw/` so the instructor can run everything offline. The README will also link to the official USWTDB download as a fallback.
