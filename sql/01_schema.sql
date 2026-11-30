-- =====================================================================
-- USWTDB Rated-Capacity Project : relational schema (MySQL 8.4 / 8.0)
-- ---------------------------------------------------------------------
-- Layers
--   1. Lineage / staging : ingestion_run, data_quality_log,
--                          stg_uswtdb_raw (verbatim source),
--                          stg_turbine_clean (typed working table)
--   2. Core (3NF)        : state, county, manufacturer, turbine_model,
--                          project, turbine
--   3. Machine learning  : ml_model_run, ml_model_metric,
--                          ml_feature_importance, prediction
-- Every statement is idempotent (CREATE TABLE IF NOT EXISTS).
-- Natural-key text columns use utf8mb4_bin so that uniqueness, joins and
-- the project_key hash all use the same exact byte-wise comparison.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Lineage and staging
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ingestion_run (
    run_id                   INT UNSIGNED NOT NULL AUTO_INCREMENT,
    started_at               DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    finished_at              DATETIME(3)  NULL,
    status                   ENUM('running','success','failed') NOT NULL DEFAULT 'running',
    error_message            TEXT         NULL,
    source_file              VARCHAR(255) NOT NULL,
    source_sha256            CHAR(64)     NOT NULL,
    rows_read                INT UNSIGNED NULL,
    rows_staged_new          INT UNSIGNED NULL,
    rows_staged_changed      INT UNSIGNED NULL,
    rows_staged_unchanged    INT UNSIGNED NULL,
    rows_unparseable         INT UNSIGNED NULL,  -- could not be staged (no valid case_id / malformed line)
    rows_rejected            INT UNSIGNED NULL,  -- staged but failed validation -> not in core tables
    rows_missing_from_source INT UNSIGNED NULL,  -- in DB but absent from this file (never deleted)
    counties_inserted        INT UNSIGNED NULL,
    manufacturers_inserted   INT UNSIGNED NULL,
    models_inserted          INT UNSIGNED NULL,
    projects_inserted        INT UNSIGNED NULL,
    turbines_inserted        INT UNSIGNED NULL,
    turbines_updated         INT UNSIGNED NULL,
    values_cleaned           INT UNSIGNED NULL,  -- placeholder / invalid cell values converted to NULL or mapped
    CONSTRAINT pk_ingestion_run PRIMARY KEY (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='One row per ingestion attempt, including failed (rolled back) attempts';

CREATE TABLE IF NOT EXISTS data_quality_log (
    log_id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
    run_id         INT UNSIGNED NOT NULL,
    column_name    VARCHAR(40)  NOT NULL,
    issue_code     VARCHAR(40)  NOT NULL,
    action         ENUM('set_null','mapped','flagged','rejected','split') NOT NULL,
    affected_rows  INT UNSIGNED NOT NULL,
    detail         VARCHAR(255) NULL,
    CONSTRAINT pk_data_quality_log PRIMARY KEY (log_id),
    CONSTRAINT uq_dql_run_issue UNIQUE (run_id, column_name, issue_code),
    CONSTRAINT fk_dql_run FOREIGN KEY (run_id) REFERENCES ingestion_run (run_id)
        ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='Aggregated data-quality findings and cleaning actions per ingestion run';

-- Verbatim copy of every source row (all values kept as text, exactly as in the CSV).
CREATE TABLE IF NOT EXISTS stg_uswtdb_raw (
    case_id             INT UNSIGNED NOT NULL,
    geo_point           VARCHAR(255) NULL COMMENT 'source column "Geo Point"',
    geo_shape           VARCHAR(255) NULL COMMENT 'source column "Geo Shape"',
    faa_ors             VARCHAR(255) NULL,
    faa_asn             VARCHAR(255) NULL,
    usgs_pr_id          VARCHAR(255) NULL,
    eia_id              VARCHAR(255) NULL,
    t_state             VARCHAR(255) NULL,
    t_county            VARCHAR(255) NULL,
    t_fips              VARCHAR(255) NULL,
    p_name              VARCHAR(255) NULL,
    p_year              VARCHAR(255) NULL,
    p_tnum              VARCHAR(255) NULL,
    p_cap               VARCHAR(255) NULL,
    t_manu              VARCHAR(255) NULL,
    t_model             VARCHAR(255) NULL,
    t_cap               VARCHAR(255) NULL,
    t_hh                VARCHAR(255) NULL,
    t_rd                VARCHAR(255) NULL,
    t_rsa               VARCHAR(255) NULL,
    t_ttlh              VARCHAR(255) NULL,
    t_retrofit          VARCHAR(255) NULL,
    t_retro_yr          VARCHAR(255) NULL,
    t_offshore          VARCHAR(255) NULL,
    t_conf_atr          VARCHAR(255) NULL,
    t_conf_loc          VARCHAR(255) NULL,
    t_img_date          VARCHAR(255) NULL,
    t_img_src           VARCHAR(255) NULL,
    xlong               VARCHAR(255) NULL,
    ylat                VARCHAR(255) NULL,
    source_line         INT UNSIGNED NOT NULL COMMENT 'line number in the source file (header = 1)',
    row_hash            CHAR(64)     NOT NULL COMMENT 'SHA-256 of the 30 raw values; drives change detection',
    first_run_id        INT UNSIGNED NOT NULL,
    last_changed_run_id INT UNSIGNED NOT NULL,
    validation_status   ENUM('valid','rejected') NOT NULL DEFAULT 'valid',
    reject_reason       VARCHAR(255) NULL,
    CONSTRAINT pk_stg_uswtdb_raw PRIMARY KEY (case_id),
    CONSTRAINT fk_stg_first_run   FOREIGN KEY (first_run_id)        REFERENCES ingestion_run (run_id),
    CONSTRAINT fk_stg_changed_run FOREIGN KEY (last_changed_run_id) REFERENCES ingestion_run (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='Raw USWTDB rows exactly as published (placeholders such as -9999 and "missing" preserved)';

-- Typed, cleaned working table rebuilt from staging inside every ingestion transaction.
-- It holds the result of the SQL cleaning rules so they are inspectable; core tables load from it.
CREATE TABLE IF NOT EXISTS stg_turbine_clean (
    case_id              INT UNSIGNED  NOT NULL,
    state_code           CHAR(2)       NULL,
    county_fips          CHAR(5)       NULL,
    county_name          VARCHAR(60)   NULL,
    project_name         VARCHAR(100)  NULL,
    online_year          SMALLINT      NULL,
    turbine_count        SMALLINT UNSIGNED NULL,
    project_capacity_mw  DECIMAL(8,3)  NULL,
    key_disambiguator    CHAR(2)       NOT NULL DEFAULT '',
    manufacturer_name    VARCHAR(100)  NULL,
    model_name           VARCHAR(40)   NULL,
    rated_capacity_kw    SMALLINT UNSIGNED NULL,
    hub_height_m         DECIMAL(5,1)  NULL,
    rotor_diameter_m     DECIMAL(5,1)  NULL,
    total_height_m       DECIMAL(5,1)  NULL,
    swept_area_src_m2    DECIMAL(9,2)  NULL COMMENT 'source t_rsa, used only for consistency checks',
    is_retrofit          TINYINT(1)    NULL,
    retrofit_year        SMALLINT      NULL,
    is_offshore          TINYINT(1)    NULL,
    attr_confidence      TINYINT UNSIGNED NULL,
    loc_confidence       TINYINT UNSIGNED NULL,
    image_date_utc       DATETIME      NULL,
    image_source         VARCHAR(20)   NULL,
    longitude            DECIMAL(10,6) NULL,
    latitude             DECIMAL(9,6)  NULL,
    faa_ors              VARCHAR(12)   NULL,
    faa_asn              VARCHAR(20)   NULL,
    eia_plant_id         INT UNSIGNED  NULL,
    usgs_pr_id           INT UNSIGNED  NULL,
    reject_reason        VARCHAR(255)  NULL COMMENT 'NULL = valid; otherwise why the row cannot enter core tables',
    project_id           INT UNSIGNED  NULL COMMENT 'resolved surrogate key (filled after project upsert)',
    model_id             SMALLINT UNSIGNED NULL COMMENT 'resolved surrogate key (filled after model upsert)',
    CONSTRAINT pk_stg_turbine_clean PRIMARY KEY (case_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='ETL working table: typed and cleaned values (no constraints; validated before loading core)';

-- ---------------------------------------------------------------------
-- 2. Core relational model
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS state (
    state_code     CHAR(2)     NOT NULL COMMENT 'USPS code',
    state_fips     CHAR(2)     NOT NULL COMMENT 'ANSI/FIPS state code, used to validate county FIPS',
    state_name     VARCHAR(40) NOT NULL,
    census_region  ENUM('Northeast','Midwest','South','West','Territory') NOT NULL,
    CONSTRAINT pk_state PRIMARY KEY (state_code),
    CONSTRAINT uq_state_fips UNIQUE (state_fips),
    CONSTRAINT uq_state_name UNIQUE (state_name),
    CONSTRAINT ck_state_code CHECK (REGEXP_LIKE(state_code, '^[A-Z]{2}$', 'c')),
    CONSTRAINT ck_state_fips CHECK (REGEXP_LIKE(state_fips, '^[0-9]{2}$'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='Reference data: US states, DC and territories';

CREATE TABLE IF NOT EXISTS county (
    county_fips  CHAR(5)     NOT NULL COMMENT '5-digit FIPS = state FIPS (2) + county (3)',
    county_name  VARCHAR(60) NOT NULL,
    state_code   CHAR(2)     NOT NULL,
    CONSTRAINT pk_county PRIMARY KEY (county_fips),
    CONSTRAINT uq_county_state_name UNIQUE (state_code, county_name),
    CONSTRAINT fk_county_state FOREIGN KEY (state_code) REFERENCES state (state_code)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_county_fips CHECK (REGEXP_LIKE(county_fips, '^[0-9]{5}$'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS manufacturer (
    manufacturer_id    SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    manufacturer_name  VARCHAR(100)      NOT NULL,
    CONSTRAINT pk_manufacturer PRIMARY KEY (manufacturer_id),
    CONSTRAINT uq_manufacturer_name UNIQUE (manufacturer_name),
    CONSTRAINT ck_manufacturer_name CHECK (manufacturer_name <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='Manufacturer names as reported; rebrands are not merged';

CREATE TABLE IF NOT EXISTS turbine_model (
    model_id         SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    manufacturer_id  SMALLINT UNSIGNED NULL COMMENT 'NULL = model known, manufacturer not reported',
    model_name       VARCHAR(40)       NULL COMMENT 'NULL = manufacturer known, model not reported',
    model_key        VARCHAR(160) GENERATED ALWAYS AS
                     (CONCAT(IFNULL(manufacturer_id, 0), '|', IFNULL(model_name, ''))) STORED
                     COMMENT 'NULL-safe uniqueness key for (manufacturer_id, model_name)',
    CONSTRAINT pk_turbine_model PRIMARY KEY (model_id),
    CONSTRAINT uq_turbine_model_key UNIQUE (model_key),
    CONSTRAINT fk_model_manufacturer FOREIGN KEY (manufacturer_id) REFERENCES manufacturer (manufacturer_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT ck_model_identified CHECK (manufacturer_id IS NOT NULL OR model_name IS NOT NULL),
    CONSTRAINT ck_model_name CHECK (model_name IS NULL OR model_name <> '')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS project (
    project_id           INT UNSIGNED      NOT NULL AUTO_INCREMENT COMMENT 'generated surrogate key',
    project_name         VARCHAR(100)      NOT NULL,
    online_year          SMALLINT          NULL,
    turbine_count        SMALLINT UNSIGNED NOT NULL COMMENT 'p_tnum as reported',
    project_capacity_mw  DECIMAL(8,3)      NULL COMMENT 'p_cap as reported. ANALYTICS ONLY - never an ML feature (target leakage)',
    key_disambiguator    CHAR(2)           NOT NULL DEFAULT '' COMMENT 'state code when a 4-column group is split as a collision, else empty',
    is_name_unknown      TINYINT(1) GENERATED ALWAYS AS (project_name LIKE 'unknown%') VIRTUAL,
    project_key          CHAR(64) GENERATED ALWAYS AS (SHA2(CONCAT_WS('|',
                             project_name,
                             IFNULL(CAST(online_year AS CHAR), '<NULL>'),
                             CAST(turbine_count AS CHAR),
                             IFNULL(CAST(project_capacity_mw AS CHAR), '<NULL>'),
                             key_disambiguator), 256)) STORED
                         COMMENT 'derived project-grouping key (p_name, p_year, p_tnum, p_cap, disambiguator), NULL-safe',
    CONSTRAINT pk_project PRIMARY KEY (project_id),
    CONSTRAINT uq_project_key UNIQUE (project_key),
    CONSTRAINT ck_project_name CHECK (project_name <> '' AND project_name = TRIM(project_name)),
    CONSTRAINT ck_project_year CHECK (online_year IS NULL OR online_year BETWEEN 1975 AND 2035),
    CONSTRAINT ck_project_tnum CHECK (turbine_count > 0),
    CONSTRAINT ck_project_cap  CHECK (project_capacity_mw IS NULL OR project_capacity_mw >= 0),
    CONSTRAINT ck_project_disamb CHECK (key_disambiguator = '' OR REGEXP_LIKE(key_disambiguator, '^[A-Z]{2}$', 'c')),
    INDEX ix_project_year (online_year),
    INDEX ix_project_name (project_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='Projects identified by a derived grouping key; USWTDB has no official project ID';

CREATE TABLE IF NOT EXISTS turbine (
    case_id            INT UNSIGNED      NOT NULL COMMENT 'official USWTDB turbine ID',
    project_id         INT UNSIGNED      NOT NULL,
    model_id           SMALLINT UNSIGNED NULL,
    county_fips        CHAR(5)           NULL COMMENT 'NULL for federal-water offshore / unknown location',
    rated_capacity_kw  SMALLINT UNSIGNED NULL COMMENT 'TARGET variable (t_cap)',
    hub_height_m       DECIMAL(5,1)      NULL,
    rotor_diameter_m   DECIMAL(5,1)      NULL,
    total_height_m     DECIMAL(5,1)      NULL COMMENT 'reported tip height; not exactly hub + radius in all rows',
    is_retrofit        TINYINT(1)        NOT NULL,
    retrofit_year      SMALLINT          NULL,
    is_offshore        TINYINT(1)        NOT NULL,
    attr_confidence    TINYINT UNSIGNED  NOT NULL,
    loc_confidence     TINYINT UNSIGNED  NOT NULL,
    image_date_utc     DATETIME          NULL,
    image_source       VARCHAR(20)       NOT NULL,
    longitude          DECIMAL(10,6)     NOT NULL,
    latitude           DECIMAL(9,6)      NOT NULL,
    faa_ors            VARCHAR(12)       NULL COMMENT 'not unique in source',
    faa_asn            VARCHAR(20)       NULL,
    eia_plant_id       INT UNSIGNED      NULL COMMENT 'EIA plant; not functionally dependent on project',
    usgs_pr_id         INT UNSIGNED      NULL,
    CONSTRAINT pk_turbine PRIMARY KEY (case_id),
    CONSTRAINT fk_turbine_project FOREIGN KEY (project_id)  REFERENCES project (project_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_turbine_model   FOREIGN KEY (model_id)    REFERENCES turbine_model (model_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_turbine_county  FOREIGN KEY (county_fips) REFERENCES county (county_fips)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_turbine_cap   CHECK (rated_capacity_kw IS NULL OR rated_capacity_kw BETWEEN 1 AND 20000),
    CONSTRAINT ck_turbine_hh    CHECK (hub_height_m     IS NULL OR (hub_height_m     > 0 AND hub_height_m     <= 300)),
    CONSTRAINT ck_turbine_rd    CHECK (rotor_diameter_m IS NULL OR (rotor_diameter_m > 0 AND rotor_diameter_m <= 300)),
    CONSTRAINT ck_turbine_ttlh  CHECK (total_height_m   IS NULL OR (total_height_m   > 0 AND total_height_m   <= 400)),
    CONSTRAINT ck_turbine_ttlh_hh CHECK (total_height_m IS NULL OR hub_height_m IS NULL OR total_height_m >= hub_height_m),
    CONSTRAINT ck_turbine_retro CHECK (is_retrofit IN (0,1) AND (is_retrofit = 1) = (retrofit_year IS NOT NULL)),
    CONSTRAINT ck_turbine_retro_yr CHECK (retrofit_year IS NULL OR retrofit_year BETWEEN 1975 AND 2035),
    CONSTRAINT ck_turbine_offshore CHECK (is_offshore IN (0,1)),
    CONSTRAINT ck_turbine_conf  CHECK (attr_confidence BETWEEN 1 AND 3 AND loc_confidence BETWEEN 1 AND 3),
    CONSTRAINT ck_turbine_imgsrc CHECK (image_source IN ('Maxar','Bing Maps Aerial','NAIP','Planet','Google Earth')),
    CONSTRAINT ck_turbine_lon   CHECK (longitude BETWEEN -180 AND 180),
    CONSTRAINT ck_turbine_lat   CHECK (latitude  BETWEEN  -90 AND  90),
    INDEX ix_turbine_cap (rated_capacity_kw),
    INDEX ix_turbine_rd (rotor_diameter_m),
    INDEX ix_turbine_offshore (is_offshore)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
  COMMENT='One row per turbine. Swept area is derived (view), not stored';

-- ---------------------------------------------------------------------
-- 3. Machine learning metadata, results and predictions (filled in Phase 5/6)
-- ---------------------------------------------------------------------
-- One training session = one data snapshot + one project-level train/test split,
-- shared by every model trained in that session (so all models use the same test set).
CREATE TABLE IF NOT EXISTS ml_training_session (
    session_id            INT UNSIGNED  NOT NULL AUTO_INCREMENT,
    started_at            DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    finished_at           DATETIME(3)   NULL,
    status                ENUM('running','success','failed') NOT NULL DEFAULT 'running',
    ingestion_run_id      INT UNSIGNED  NULL COMMENT 'latest successful ingestion when training started (lineage)',
    training_view         VARCHAR(64)   NOT NULL,
    training_data_sha256  CHAR(64)      NOT NULL COMMENT 'hash of the exact rows fetched from the view',
    n_rows                INT UNSIGNED  NOT NULL,
    n_projects            INT UNSIGNED  NOT NULL,
    split_strategy        VARCHAR(160)  NOT NULL,
    test_size             DECIMAL(4,3)  NOT NULL,
    cv_folds              TINYINT UNSIGNED NOT NULL,
    random_seed           INT           NOT NULL,
    n_train_rows          INT UNSIGNED  NOT NULL,
    n_test_rows           INT UNSIGNED  NOT NULL,
    n_train_projects      INT UNSIGNED  NOT NULL,
    n_test_projects       INT UNSIGNED  NOT NULL,
    error_message         TEXT          NULL,
    CONSTRAINT pk_ml_training_session PRIMARY KEY (session_id),
    CONSTRAINT fk_session_ingestion FOREIGN KEY (ingestion_run_id) REFERENCES ingestion_run (run_id) ON DELETE SET NULL,
    CONSTRAINT ck_session_sizes CHECK (n_train_rows + n_test_rows = n_rows AND n_train_projects + n_test_projects = n_projects),
    CONSTRAINT ck_session_test_size CHECK (test_size > 0 AND test_size < 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Which projects went to train vs test in each session. PK (session, project) makes it
-- impossible for one project to be on both sides of the split.
CREATE TABLE IF NOT EXISTS ml_split_project (
    session_id  INT UNSIGNED NOT NULL,
    project_id  INT UNSIGNED NOT NULL,
    split       ENUM('train','test') NOT NULL,
    n_turbines  INT UNSIGNED NOT NULL,
    CONSTRAINT pk_ml_split_project PRIMARY KEY (session_id, project_id),
    CONSTRAINT fk_split_session FOREIGN KEY (session_id) REFERENCES ml_training_session (session_id) ON DELETE CASCADE,
    CONSTRAINT fk_split_project FOREIGN KEY (project_id) REFERENCES project (project_id) ON DELETE RESTRICT,
    INDEX ix_split_session_split (session_id, split)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ml_model_run (
    model_run_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    session_id            INT UNSIGNED NOT NULL,
    model_name            VARCHAR(60)  NOT NULL,
    algorithm             VARCHAR(60)  NOT NULL,
    feature_set           ENUM('design','design_plus_model') NOT NULL,
    features              JSON         NOT NULL COMMENT 'input columns the model requires',
    hyperparameters       JSON         NOT NULL COMMENT 'final parameters of the fitted estimator',
    param_grid            JSON         NULL     COMMENT 'grid searched with grouped CV (NULL = no tuning)',
    random_seed           INT          NOT NULL,
    fit_seconds           DOUBLE       NULL,
    artifact_path         VARCHAR(255) NULL,
    artifact_sha256       CHAR(64)     NULL,
    library_versions      JSON         NULL,
    trained_at            DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    is_selected           TINYINT(1)   NOT NULL DEFAULT 0 COMMENT 'model chosen (by CV) for the prediction app',
    CONSTRAINT pk_ml_model_run PRIMARY KEY (model_run_id),
    CONSTRAINT uq_model_run_session_name UNIQUE (session_id, model_name, feature_set),
    CONSTRAINT fk_model_run_session FOREIGN KEY (session_id) REFERENCES ml_training_session (session_id) ON DELETE RESTRICT,
    INDEX ix_ml_model_run_name (model_name, trained_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ml_model_metric (
    model_run_id  INT UNSIGNED NOT NULL,
    split         ENUM('train','test','cv_mean','cv_std') NOT NULL,
    r2            DOUBLE NOT NULL,
    rmse_kw       DOUBLE NOT NULL,
    mae_kw        DOUBLE NOT NULL,
    CONSTRAINT pk_ml_model_metric PRIMARY KEY (model_run_id, split),
    CONSTRAINT fk_metric_run FOREIGN KEY (model_run_id) REFERENCES ml_model_run (model_run_id)
        ON DELETE CASCADE,
    CONSTRAINT ck_metric_nonneg CHECK (rmse_kw >= 0 AND mae_kw >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ml_feature_importance (
    model_run_id    INT UNSIGNED NOT NULL,
    feature_name    VARCHAR(80)  NOT NULL,
    method          ENUM('permutation','impurity','coefficient') NOT NULL,
    importance      DOUBLE NOT NULL,
    importance_std  DOUBLE NULL,
    CONSTRAINT pk_ml_feature_importance PRIMARY KEY (model_run_id, feature_name, method),
    CONSTRAINT fk_importance_run FOREIGN KEY (model_run_id) REFERENCES ml_model_run (model_run_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS prediction (
    prediction_id          BIGINT UNSIGNED   NOT NULL AUTO_INCREMENT,
    model_run_id           INT UNSIGNED      NOT NULL,
    created_at             DATETIME(3)       NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    rotor_diameter_m       DECIMAL(5,1)      NOT NULL,
    hub_height_m           DECIMAL(5,1)      NOT NULL,
    online_year            SMALLINT          NOT NULL,
    turbine_count          SMALLINT UNSIGNED NULL,
    manufacturer_id        SMALLINT UNSIGNED NULL,
    model_id               SMALLINT UNSIGNED NULL,
    state_code             CHAR(2)           CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL,
    is_offshore            TINYINT(1)        NOT NULL DEFAULT 0,
    latitude               DECIMAL(9,6)      NULL,
    longitude              DECIMAL(10,6)     NULL,
    predicted_capacity_kw  DOUBLE            NOT NULL,
    input_json             JSON              NOT NULL COMMENT 'exact feature vector sent to the model',
    CONSTRAINT pk_prediction PRIMARY KEY (prediction_id),
    CONSTRAINT fk_prediction_run   FOREIGN KEY (model_run_id)    REFERENCES ml_model_run (model_run_id) ON DELETE RESTRICT,
    CONSTRAINT fk_prediction_manu  FOREIGN KEY (manufacturer_id) REFERENCES manufacturer (manufacturer_id) ON DELETE RESTRICT,
    CONSTRAINT fk_prediction_model FOREIGN KEY (model_id)        REFERENCES turbine_model (model_id) ON DELETE RESTRICT,
    CONSTRAINT fk_prediction_state FOREIGN KEY (state_code)      REFERENCES state (state_code) ON DELETE RESTRICT,
    CONSTRAINT ck_prediction_dims CHECK (rotor_diameter_m > 0 AND hub_height_m > 0),
    CONSTRAINT ck_prediction_year CHECK (online_year BETWEEN 1975 AND 2050),
    CONSTRAINT ck_prediction_out  CHECK (predicted_capacity_kw >= 0),
    INDEX ix_prediction_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
