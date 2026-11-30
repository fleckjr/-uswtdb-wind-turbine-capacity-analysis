-- =====================================================================
-- Five analytical / integration views (CREATE OR REPLACE = idempotent)
-- =====================================================================

-- 1. Fully joined turbine record. Swept area is computed here (pi*r^2)
--    instead of being stored, because it is a pure function of rotor diameter.
CREATE OR REPLACE VIEW v_turbine_detail AS
SELECT
    t.case_id,
    t.project_id,
    p.project_name,
    p.online_year,
    p.turbine_count            AS project_turbine_count,
    p.project_capacity_mw,
    p.is_name_unknown          AS project_name_unknown,
    m.manufacturer_id,
    m.manufacturer_name,
    tm.model_id,
    tm.model_name,
    t.rated_capacity_kw,
    t.hub_height_m,
    t.rotor_diameter_m,
    t.total_height_m,
    ROUND(PI() * POW(t.rotor_diameter_m / 2, 2), 2) AS rotor_swept_area_m2,
    t.is_offshore,
    t.is_retrofit,
    t.retrofit_year,
    t.county_fips,
    c.county_name,
    s.state_code,
    s.state_name,
    s.census_region,
    t.latitude,
    t.longitude,
    t.attr_confidence,
    t.loc_confidence,
    t.image_source,
    t.image_date_utc,
    t.eia_plant_id,
    t.faa_ors
FROM turbine t
JOIN      project       p  ON p.project_id       = t.project_id
LEFT JOIN turbine_model tm ON tm.model_id        = t.model_id
LEFT JOIN manufacturer  m  ON m.manufacturer_id  = tm.manufacturer_id
LEFT JOIN county        c  ON c.county_fips      = t.county_fips
LEFT JOIN state         s  ON s.state_code       = c.state_code;

-- 2. Per-project summary, including the consistency check between the
--    reported turbine count (p_tnum) and the turbine rows actually present.
CREATE OR REPLACE VIEW v_project_summary AS
SELECT
    p.project_id,
    p.project_name,
    p.online_year,
    p.turbine_count                               AS reported_turbine_count,
    COUNT(t.case_id)                              AS turbine_rows,
    CAST(COUNT(t.case_id) AS SIGNED) - CAST(p.turbine_count AS SIGNED) AS row_count_difference,
    CASE WHEN COUNT(t.case_id) = p.turbine_count THEN 'match'
         WHEN COUNT(t.case_id) < p.turbine_count THEN 'fewer_rows'
         ELSE 'more_rows' END                     AS row_count_status,
    p.project_capacity_mw,
    ROUND(SUM(t.rated_capacity_kw) / 1000, 3)     AS sum_turbine_capacity_mw,
    ROUND(AVG(t.rated_capacity_kw), 1)            AS avg_turbine_capacity_kw,
    COUNT(DISTINCT c.state_code)                  AS states_spanned,
    COUNT(DISTINCT t.county_fips)                 AS counties_spanned,
    MAX(t.is_offshore)                            AS is_offshore,
    p.is_name_unknown,
    p.key_disambiguator
FROM project p
LEFT JOIN turbine t ON t.project_id  = p.project_id
LEFT JOIN county  c ON c.county_fips = t.county_fips
GROUP BY p.project_id;

-- 3. Machine-learning training set (read by the Phase 5 pipeline).
--    Deliberately EXCLUDES project_capacity_mw (target leakage), swept area
--    (derived from rotor diameter) and total height (hub + radius).
--    project_id is exposed only as the grouping column for project-level splits.
CREATE OR REPLACE VIEW v_ml_training_set AS
SELECT
    t.case_id,
    t.project_id                AS split_group,
    t.rated_capacity_kw         AS target_capacity_kw,
    t.rotor_diameter_m,
    t.hub_height_m,
    p.online_year,
    p.turbine_count             AS project_turbine_count,
    t.is_offshore,
    m.manufacturer_name,
    tm.model_name,
    s.state_code,
    s.census_region,
    t.latitude,
    t.longitude
FROM turbine t
JOIN      project       p  ON p.project_id      = t.project_id
LEFT JOIN turbine_model tm ON tm.model_id       = t.model_id
LEFT JOIN manufacturer  m  ON m.manufacturer_id = tm.manufacturer_id
LEFT JOIN county        c  ON c.county_fips     = t.county_fips
LEFT JOIN state         s  ON s.state_code      = c.state_code
WHERE t.rated_capacity_kw IS NOT NULL
  AND t.rotor_diameter_m  IS NOT NULL
  AND t.hub_height_m      IS NOT NULL
  AND p.online_year       IS NOT NULL;

-- 4. Technology trend by installation year.
CREATE OR REPLACE VIEW v_capacity_by_year AS
SELECT
    p.online_year,
    COUNT(*)                              AS turbines,
    COUNT(t.rated_capacity_kw)            AS turbines_with_capacity,
    ROUND(AVG(t.rated_capacity_kw), 1)    AS avg_capacity_kw,
    MIN(t.rated_capacity_kw)              AS min_capacity_kw,
    MAX(t.rated_capacity_kw)              AS max_capacity_kw,
    ROUND(STDDEV_SAMP(t.rated_capacity_kw), 1) AS sd_capacity_kw,
    ROUND(AVG(t.rotor_diameter_m), 1)     AS avg_rotor_diameter_m,
    ROUND(AVG(t.hub_height_m), 1)         AS avg_hub_height_m
FROM turbine t
JOIN project p ON p.project_id = t.project_id
WHERE p.online_year IS NOT NULL
GROUP BY p.online_year;

-- 5. Model comparison: train / CV / test metrics for every model run, with its session's split sizes.
CREATE OR REPLACE VIEW v_model_leaderboard AS
SELECT
    r.session_id,
    r.model_run_id,
    r.model_name,
    r.algorithm,
    r.feature_set,
    r.trained_at,
    r.is_selected,
    s.n_train_rows,
    s.n_test_rows,
    s.n_test_projects,
    te.r2       AS test_r2,
    te.rmse_kw  AS test_rmse_kw,
    te.mae_kw   AS test_mae_kw,
    tr.r2       AS train_r2,
    cv.r2       AS cv_mean_r2,
    cv.rmse_kw  AS cv_mean_rmse_kw
FROM ml_model_run r
JOIN      ml_training_session s ON s.session_id = r.session_id
JOIN      ml_model_metric te ON te.model_run_id = r.model_run_id AND te.split = 'test'
LEFT JOIN ml_model_metric tr ON tr.model_run_id = r.model_run_id AND tr.split = 'train'
LEFT JOIN ml_model_metric cv ON cv.model_run_id = r.model_run_id AND cv.split = 'cv_mean';
