-- =====================================================================
-- Staging -> core transformation, executed by src/wtdb/ingest.py.
-- Every "-- @step <name>" block is ONE statement; all steps run inside a
-- single transaction together with the staging load (all-or-nothing).
-- @run_id is set by the caller.
--
-- Idempotency strategy (no AUTO_INCREMENT gaps, no silent rewrites):
--   * dimensions: INSERT ... SELECT ... WHERE NOT EXISTS (insert only new keys)
--   * turbine   : INSERT for new case_ids + UPDATE only rows whose values differ
--   * ORDER BY natural keys so a clean install always assigns the same IDs.
-- =====================================================================

-- @step clean_reset
DELETE FROM stg_turbine_clean;

-- @step clean_build
-- Level v : trim, collapse whitespace, map placeholders (-9999, -9999.0, 'missing', '') to NULL
-- Level n : look up state, cast numerics only when they match a numeric pattern
-- Outer   : range checks (out-of-range -> NULL) and row-level reject reasons
INSERT INTO stg_turbine_clean (
    case_id, state_code, county_fips, county_name, project_name, online_year, turbine_count,
    project_capacity_mw, manufacturer_name, model_name, rated_capacity_kw, hub_height_m,
    rotor_diameter_m, total_height_m, swept_area_src_m2, is_retrofit, retrofit_year, is_offshore,
    attr_confidence, loc_confidence, image_date_utc, image_source, longitude, latitude,
    faa_ors, faa_asn, eia_plant_id, usgs_pr_id, reject_reason)
SELECT
    n.case_id,
    n.state_code,
    CASE WHEN n.fips5 IS NOT NULL AND LEFT(n.fips5, 2) = n.state_fips THEN n.fips5 END,
    CASE WHEN CHAR_LENGTH(n.county_name) <= 60 THEN n.county_name END,
    n.project_name,
    CASE WHEN n.p_year BETWEEN 1975 AND 2035 AND n.p_year = FLOOR(n.p_year) THEN n.p_year END,
    CASE WHEN n.p_tnum BETWEEN 1 AND 65535 AND n.p_tnum = FLOOR(n.p_tnum) THEN n.p_tnum END,
    CASE WHEN n.p_cap >= 0 AND n.p_cap < 100000 THEN ROUND(n.p_cap, 3) END,
    CASE WHEN CHAR_LENGTH(n.manu)  <= 100 THEN n.manu  END,
    CASE WHEN CHAR_LENGTH(n.model) <= 40  THEN n.model END,
    CASE WHEN n.t_cap BETWEEN 1 AND 20000 THEN ROUND(n.t_cap) END,
    CASE WHEN n.t_hh > 0 AND n.t_hh <= 300 THEN ROUND(n.t_hh, 1) END,
    CASE WHEN n.t_rd > 0 AND n.t_rd <= 300 THEN ROUND(n.t_rd, 1) END,
    CASE WHEN n.t_ttlh > 0 AND n.t_ttlh <= 400
          AND (n.t_hh IS NULL OR NOT (n.t_hh > 0 AND n.t_hh <= 300) OR n.t_ttlh >= n.t_hh)
         THEN ROUND(n.t_ttlh, 1) END,
    CASE WHEN n.t_rsa > 0 AND n.t_rsa < 1e7 THEN ROUND(n.t_rsa, 2) END,
    n.retrofit,
    CASE WHEN n.retro_yr BETWEEN 1975 AND 2035 AND n.retro_yr = FLOOR(n.retro_yr) THEN n.retro_yr END,
    n.offshore,
    n.conf_atr,
    n.conf_loc,
    n.img_date_utc,
    n.img_src,
    CASE WHEN n.lon BETWEEN -180 AND 180 THEN ROUND(n.lon, 6) END,
    CASE WHEN n.lat BETWEEN  -90 AND  90 THEN ROUND(n.lat, 6) END,
    CASE WHEN CHAR_LENGTH(n.faa_ors) <= 12 THEN n.faa_ors END,
    CASE WHEN CHAR_LENGTH(n.faa_asn) <= 20 THEN n.faa_asn END,
    CASE WHEN n.eia  BETWEEN 1 AND 4294967295 AND n.eia  = FLOOR(n.eia)  THEN n.eia  END,
    CASE WHEN n.usgs BETWEEN 1 AND 4294967295 AND n.usgs = FLOOR(n.usgs) THEN n.usgs END,
    NULLIF(CONCAT_WS('; ',
        CASE WHEN n.project_name IS NULL THEN 'p_name missing' END,
        CASE WHEN CHAR_LENGTH(n.project_name) > 100 THEN 'p_name longer than 100 characters' END,
        CASE WHEN n.p_tnum IS NULL OR NOT (n.p_tnum BETWEEN 1 AND 65535 AND n.p_tnum = FLOOR(n.p_tnum))
             THEN 'p_tnum missing or invalid' END,
        CASE WHEN n.lon IS NULL OR n.lon NOT BETWEEN -180 AND 180 THEN 'xlong missing or invalid' END,
        CASE WHEN n.lat IS NULL OR n.lat NOT BETWEEN  -90 AND  90 THEN 'ylat missing or invalid' END,
        CASE WHEN n.retrofit IS NULL THEN 't_retrofit not 0/1' END,
        CASE WHEN n.offshore IS NULL THEN 't_offshore not 0/1' END,
        CASE WHEN n.conf_atr IS NULL THEN 't_conf_atr not 1-3' END,
        CASE WHEN n.conf_loc IS NULL THEN 't_conf_loc not 1-3' END,
        CASE WHEN n.img_src IS NULL THEN 't_img_src missing or unknown' END,
        CASE WHEN n.retrofit = 1 AND NOT (n.retro_yr BETWEEN 1975 AND 2035) THEN 'retrofit without valid year' END,
        CASE WHEN n.retrofit = 1 AND n.retro_yr IS NULL THEN 'retrofit without valid year' END,
        CASE WHEN n.retrofit = 0 AND n.retro_yr IS NOT NULL THEN 'retrofit year without retrofit flag' END
    ), '')
FROM (
    SELECT
        v.case_id,
        s.state_code,
        s.state_fips,
        CASE WHEN REGEXP_LIKE(v.t_fips, '^[0-9]{4,5}$') THEN LPAD(v.t_fips, 5, '0') END AS fips5,
        v.t_county AS county_name,
        v.p_name   AS project_name,
        v.t_manu   AS manu,
        v.t_model  AS model,
        v.faa_ors,
        v.faa_asn,
        CASE WHEN REGEXP_LIKE(v.p_year,     '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.p_year     AS DOUBLE) END AS p_year,
        CASE WHEN REGEXP_LIKE(v.p_tnum,     '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.p_tnum     AS DOUBLE) END AS p_tnum,
        CASE WHEN REGEXP_LIKE(v.p_cap,      '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.p_cap      AS DOUBLE) END AS p_cap,
        CASE WHEN REGEXP_LIKE(v.t_cap,      '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_cap      AS DOUBLE) END AS t_cap,
        CASE WHEN REGEXP_LIKE(v.t_hh,       '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_hh       AS DOUBLE) END AS t_hh,
        CASE WHEN REGEXP_LIKE(v.t_rd,       '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_rd       AS DOUBLE) END AS t_rd,
        CASE WHEN REGEXP_LIKE(v.t_ttlh,     '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_ttlh     AS DOUBLE) END AS t_ttlh,
        CASE WHEN REGEXP_LIKE(v.t_rsa,      '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_rsa      AS DOUBLE) END AS t_rsa,
        CASE WHEN REGEXP_LIKE(v.t_retro_yr, '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.t_retro_yr AS DOUBLE) END AS retro_yr,
        CASE WHEN REGEXP_LIKE(v.xlong,      '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.xlong      AS DOUBLE) END AS lon,
        CASE WHEN REGEXP_LIKE(v.ylat,       '^-?[0-9]+([.][0-9]+)?$') THEN CAST(v.ylat       AS DOUBLE) END AS lat,
        CASE WHEN REGEXP_LIKE(v.eia_id,     '^[0-9]+([.]0+)?$')       THEN CAST(v.eia_id     AS DOUBLE) END AS eia,
        CASE WHEN REGEXP_LIKE(v.usgs_pr_id, '^[0-9]+([.]0+)?$')       THEN CAST(v.usgs_pr_id AS DOUBLE) END AS usgs,
        CASE v.t_retrofit WHEN '0' THEN 0 WHEN '1' THEN 1 END AS retrofit,
        CASE v.t_offshore WHEN '0' THEN 0 WHEN '1' THEN 1 END AS offshore,
        CASE WHEN v.t_conf_atr IN ('1','2','3') THEN CAST(v.t_conf_atr AS UNSIGNED) END AS conf_atr,
        CASE WHEN v.t_conf_loc IN ('1','2','3') THEN CAST(v.t_conf_loc AS UNSIGNED) END AS conf_loc,
        CASE WHEN v.t_img_src IN ('Maxar','Bing Maps Aerial','NAIP','Planet','Google Earth') THEN v.t_img_src END AS img_src,
        CASE WHEN REGEXP_LIKE(v.t_img_date, '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}$')
             THEN CONVERT_TZ(STR_TO_DATE(LEFT(v.t_img_date, 19), '%Y-%m-%dT%H:%i:%s'),
                             RIGHT(v.t_img_date, 6), '+00:00') END AS img_date_utc
    FROM (
        SELECT
            r.case_id,
            NULLIF(NULLIF(TRIM(r.t_state), ''), 'missing')                                         AS t_state,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_fips), ''), 'missing'), '-9999')                         AS t_fips,
            NULLIF(NULLIF(REGEXP_REPLACE(TRIM(r.t_county), '[[:space:]]+', ' '), ''), 'missing')   AS t_county,
            NULLIF(NULLIF(REGEXP_REPLACE(TRIM(r.p_name),   '[[:space:]]+', ' '), ''), 'missing')   AS p_name,
            NULLIF(NULLIF(REGEXP_REPLACE(TRIM(r.t_manu),   '[[:space:]]+', ' '), ''), 'missing')   AS t_manu,
            NULLIF(NULLIF(REGEXP_REPLACE(TRIM(r.t_model),  '[[:space:]]+', ' '), ''), 'missing')   AS t_model,
            NULLIF(NULLIF(TRIM(r.faa_ors), ''), 'missing')                                         AS faa_ors,
            NULLIF(NULLIF(TRIM(r.faa_asn), ''), 'missing')                                         AS faa_asn,
            NULLIF(NULLIF(NULLIF(TRIM(r.p_year),     ''), '-9999'), '-9999.0') AS p_year,
            NULLIF(NULLIF(NULLIF(TRIM(r.p_tnum),     ''), '-9999'), '-9999.0') AS p_tnum,
            NULLIF(NULLIF(NULLIF(TRIM(r.p_cap),      ''), '-9999'), '-9999.0') AS p_cap,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_cap),      ''), '-9999'), '-9999.0') AS t_cap,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_hh),       ''), '-9999'), '-9999.0') AS t_hh,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_rd),       ''), '-9999'), '-9999.0') AS t_rd,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_ttlh),     ''), '-9999'), '-9999.0') AS t_ttlh,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_rsa),      ''), '-9999'), '-9999.0') AS t_rsa,
            NULLIF(NULLIF(NULLIF(TRIM(r.t_retro_yr), ''), '-9999'), '-9999.0') AS t_retro_yr,
            NULLIF(NULLIF(NULLIF(TRIM(r.eia_id),     ''), '-9999'), '-9999.0') AS eia_id,
            NULLIF(NULLIF(NULLIF(TRIM(r.usgs_pr_id), ''), '-9999'), '-9999.0') AS usgs_pr_id,
            NULLIF(TRIM(r.xlong), '')      AS xlong,
            NULLIF(TRIM(r.ylat),  '')      AS ylat,
            TRIM(r.t_retrofit)             AS t_retrofit,
            TRIM(r.t_offshore)             AS t_offshore,
            TRIM(r.t_conf_atr)             AS t_conf_atr,
            TRIM(r.t_conf_loc)             AS t_conf_loc,
            NULLIF(TRIM(r.t_img_src),  '') AS t_img_src,
            NULLIF(TRIM(r.t_img_date), '') AS t_img_date
        FROM stg_uswtdb_raw r
    ) v
    LEFT JOIN state s ON s.state_code = v.t_state
) n;

-- @step collision_split
-- A 4-column group is a collision when its turbines lie in >1 state whose
-- centroids are more than 50 km apart; such groups are split by state.
UPDATE stg_turbine_clean c
JOIN (
    WITH centroid AS (
        SELECT project_name, online_year, turbine_count, project_capacity_mw, state_code,
               AVG(longitude) AS lon, AVG(latitude) AS lat
        FROM stg_turbine_clean
        WHERE reject_reason IS NULL AND state_code IS NOT NULL
        GROUP BY project_name, online_year, turbine_count, project_capacity_mw, state_code
    )
    SELECT DISTINCT a.project_name, a.online_year, a.turbine_count, a.project_capacity_mw
    FROM centroid a
    JOIN centroid b
      ON  b.project_name         =   a.project_name
      AND b.online_year         <=>  a.online_year
      AND b.turbine_count        =   a.turbine_count
      AND b.project_capacity_mw <=>  a.project_capacity_mw
      AND b.state_code           >   a.state_code
    WHERE ST_Distance_Sphere(POINT(a.lon, a.lat), POINT(b.lon, b.lat)) > 50000
) col
  ON  col.project_name         =   c.project_name
  AND col.online_year         <=>  c.online_year
  AND col.turbine_count        =   c.turbine_count
  AND col.project_capacity_mw <=>  c.project_capacity_mw
SET c.key_disambiguator = IFNULL(c.state_code, '')
WHERE c.reject_reason IS NULL;

-- @step county_insert
-- FD county_fips -> (county_name, state_code). FIPS already validated against
-- the state's FIPS prefix. If a FIPS ever had conflicting names, the
-- alphabetically first is used and the conflict is logged (county_conflict step).
INSERT INTO county (county_fips, county_name, state_code)
SELECT c.county_fips, MIN(c.county_name), MIN(c.state_code)
FROM stg_turbine_clean c
WHERE c.reject_reason IS NULL AND c.county_fips IS NOT NULL AND c.county_name IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM county k WHERE k.county_fips = c.county_fips)
GROUP BY c.county_fips
ORDER BY c.county_fips;

-- @step county_update
UPDATE county k
JOIN (SELECT county_fips, MIN(county_name) AS county_name
      FROM stg_turbine_clean
      WHERE reject_reason IS NULL AND county_fips IS NOT NULL AND county_name IS NOT NULL
      GROUP BY county_fips) c ON c.county_fips = k.county_fips
SET k.county_name = c.county_name
WHERE k.county_name <> c.county_name;

-- @step county_unresolved
-- A valid-looking FIPS with no county name and no existing county row
-- cannot satisfy the FK: keep the turbine, drop only the location link.
UPDATE stg_turbine_clean c
LEFT JOIN county k ON k.county_fips = c.county_fips
SET c.county_fips = NULL
WHERE c.county_fips IS NOT NULL AND k.county_fips IS NULL;

-- @step manufacturer_insert
INSERT INTO manufacturer (manufacturer_name)
SELECT DISTINCT c.manufacturer_name
FROM stg_turbine_clean c
WHERE c.reject_reason IS NULL AND c.manufacturer_name IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM manufacturer m WHERE m.manufacturer_name = c.manufacturer_name)
ORDER BY c.manufacturer_name;

-- @step model_insert
INSERT INTO turbine_model (manufacturer_id, model_name)
SELECT DISTINCT m.manufacturer_id, c.model_name
FROM stg_turbine_clean c
LEFT JOIN manufacturer m ON m.manufacturer_name = c.manufacturer_name
WHERE c.reject_reason IS NULL
  AND (c.manufacturer_name IS NOT NULL OR c.model_name IS NOT NULL)
  AND NOT EXISTS (SELECT 1 FROM turbine_model tm
                  WHERE tm.manufacturer_id <=> m.manufacturer_id AND tm.model_name <=> c.model_name)
ORDER BY m.manufacturer_id, c.model_name;

-- @step project_insert
-- New derived project groups only. project_key (generated, UNIQUE) guarantees
-- that no two rows share (name, year, count, capacity, disambiguator), NULL-safe.
INSERT INTO project (project_name, online_year, turbine_count, project_capacity_mw, key_disambiguator)
SELECT DISTINCT c.project_name, c.online_year, c.turbine_count, c.project_capacity_mw, c.key_disambiguator
FROM stg_turbine_clean c
WHERE c.reject_reason IS NULL
  AND NOT EXISTS (SELECT 1 FROM project p
                  WHERE p.project_name         =   c.project_name
                    AND p.online_year         <=>  c.online_year
                    AND p.turbine_count        =   c.turbine_count
                    AND p.project_capacity_mw <=>  c.project_capacity_mw
                    AND p.key_disambiguator    =   c.key_disambiguator)
ORDER BY c.project_name, c.online_year, c.turbine_count, c.project_capacity_mw, c.key_disambiguator;

-- @step resolve_project_id
UPDATE stg_turbine_clean c
JOIN project p
  ON  p.project_name         =   c.project_name
  AND p.online_year         <=>  c.online_year
  AND p.turbine_count        =   c.turbine_count
  AND p.project_capacity_mw <=>  c.project_capacity_mw
  AND p.key_disambiguator    =   c.key_disambiguator
SET c.project_id = p.project_id
WHERE c.reject_reason IS NULL;

-- @step resolve_model_id
UPDATE stg_turbine_clean c
LEFT JOIN manufacturer m ON m.manufacturer_name = c.manufacturer_name
JOIN turbine_model tm ON tm.manufacturer_id <=> m.manufacturer_id AND tm.model_name <=> c.model_name
SET c.model_id = tm.model_id
WHERE c.reject_reason IS NULL;

-- @step turbine_insert
INSERT INTO turbine (
    case_id, project_id, model_id, county_fips, rated_capacity_kw, hub_height_m, rotor_diameter_m,
    total_height_m, is_retrofit, retrofit_year, is_offshore, attr_confidence, loc_confidence,
    image_date_utc, image_source, longitude, latitude, faa_ors, faa_asn, eia_plant_id, usgs_pr_id)
SELECT
    c.case_id, c.project_id, c.model_id, c.county_fips, c.rated_capacity_kw, c.hub_height_m, c.rotor_diameter_m,
    c.total_height_m, c.is_retrofit, c.retrofit_year, c.is_offshore, c.attr_confidence, c.loc_confidence,
    c.image_date_utc, c.image_source, c.longitude, c.latitude, c.faa_ors, c.faa_asn, c.eia_plant_id, c.usgs_pr_id
FROM stg_turbine_clean c
WHERE c.reject_reason IS NULL
  AND NOT EXISTS (SELECT 1 FROM turbine t WHERE t.case_id = c.case_id)
ORDER BY c.case_id;

-- @step turbine_update
-- Only rows whose values actually differ are touched (NULL-safe comparison),
-- so re-loading an unchanged file updates 0 rows.
UPDATE turbine t
JOIN stg_turbine_clean c ON c.case_id = t.case_id
SET t.project_id = c.project_id, t.model_id = c.model_id, t.county_fips = c.county_fips,
    t.rated_capacity_kw = c.rated_capacity_kw, t.hub_height_m = c.hub_height_m,
    t.rotor_diameter_m = c.rotor_diameter_m, t.total_height_m = c.total_height_m,
    t.is_retrofit = c.is_retrofit, t.retrofit_year = c.retrofit_year, t.is_offshore = c.is_offshore,
    t.attr_confidence = c.attr_confidence, t.loc_confidence = c.loc_confidence,
    t.image_date_utc = c.image_date_utc, t.image_source = c.image_source,
    t.longitude = c.longitude, t.latitude = c.latitude, t.faa_ors = c.faa_ors, t.faa_asn = c.faa_asn,
    t.eia_plant_id = c.eia_plant_id, t.usgs_pr_id = c.usgs_pr_id
WHERE c.reject_reason IS NULL
  AND NOT (    t.project_id        <=> c.project_id        AND t.model_id         <=> c.model_id
           AND t.county_fips       <=> c.county_fips       AND t.rated_capacity_kw <=> c.rated_capacity_kw
           AND t.hub_height_m      <=> c.hub_height_m      AND t.rotor_diameter_m  <=> c.rotor_diameter_m
           AND t.total_height_m    <=> c.total_height_m    AND t.is_retrofit       <=> c.is_retrofit
           AND t.retrofit_year     <=> c.retrofit_year     AND t.is_offshore       <=> c.is_offshore
           AND t.attr_confidence   <=> c.attr_confidence   AND t.loc_confidence    <=> c.loc_confidence
           AND t.image_date_utc    <=> c.image_date_utc    AND t.image_source      <=> c.image_source
           AND t.longitude         <=> c.longitude         AND t.latitude          <=> c.latitude
           AND t.faa_ors           <=> c.faa_ors           AND t.faa_asn           <=> c.faa_asn
           AND t.eia_plant_id      <=> c.eia_plant_id      AND t.usgs_pr_id        <=> c.usgs_pr_id);

-- @step staging_validation_status
UPDATE stg_uswtdb_raw r
JOIN stg_turbine_clean c ON c.case_id = r.case_id
SET r.validation_status = IF(c.reject_reason IS NULL, 'valid', 'rejected'),
    r.reject_reason     = c.reject_reason
WHERE NOT (r.validation_status = IF(c.reject_reason IS NULL, 'valid', 'rejected')
           AND r.reject_reason <=> c.reject_reason);

-- ---------------------------------------------------------------------
-- Data-quality findings (aggregated per run). Placeholder and generic
-- invalid-value counts per column are generated by ingest.py.
-- ---------------------------------------------------------------------

-- @step dq_state_offshore
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_state', 'STATE_NA_OFFSHORE', 'mapped', COUNT(*),
       'state "NA" = federal offshore waters; state/county stored as NULL, is_offshore kept'
FROM stg_uswtdb_raw WHERE t_state = 'NA' HAVING COUNT(*) > 0;

-- @step dq_state_unrecognized
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_state', 'STATE_UNRECOGNIZED', 'set_null', COUNT(*),
       CONCAT('values not in state reference table: ', GROUP_CONCAT(DISTINCT r.t_state ORDER BY r.t_state SEPARATOR ', '))
FROM stg_uswtdb_raw r LEFT JOIN state s ON s.state_code = TRIM(r.t_state)
WHERE s.state_code IS NULL AND r.t_state <> 'NA' HAVING COUNT(*) > 0;

-- @step dq_fips_unusable
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_fips', 'FIPS_NOT_LINKED', 'set_null', COUNT(*),
       CONCAT('turbine kept without county link; raw values: ',
              LEFT(GROUP_CONCAT(DISTINCT r.t_fips ORDER BY r.t_fips SEPARATOR ', '), 150))
FROM stg_uswtdb_raw r JOIN stg_turbine_clean c ON c.case_id = r.case_id
WHERE c.reject_reason IS NULL AND c.county_fips IS NULL HAVING COUNT(*) > 0;

-- @step dq_fips_state_mismatch
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_fips', 'FIPS_STATE_PREFIX_MISMATCH', 'set_null', COUNT(*),
       'FIPS is numeric but its first two digits do not match the state FIPS code'
FROM stg_uswtdb_raw r JOIN state s ON s.state_code = TRIM(r.t_state)
WHERE REGEXP_LIKE(TRIM(r.t_fips), '^[0-9]{4,5}$') AND LEFT(LPAD(TRIM(r.t_fips), 5, '0'), 2) <> s.state_fips
HAVING COUNT(*) > 0;

-- @step dq_county_conflict
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_county', 'COUNTY_NAME_CONFLICT', 'flagged', COUNT(*),
       'FIPS codes reported with more than one county name (first name kept)'
FROM (SELECT county_fips FROM stg_turbine_clean WHERE county_fips IS NOT NULL
      GROUP BY county_fips HAVING COUNT(DISTINCT county_name) > 1) x
HAVING COUNT(*) > 0;

-- @step dq_collision
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 'p_name', 'KEY_COLLISION_SPLIT', 'split', COUNT(*),
       LEFT(CONCAT('4-column groups split by state (>50 km apart): ',
            GROUP_CONCAT(DISTINCT project_name ORDER BY project_name SEPARATOR ', ')), 255)
FROM stg_turbine_clean WHERE key_disambiguator <> '' HAVING COUNT(*) > 0;

-- @step dq_rows_gt_tnum
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 'p_tnum', 'PROJECT_ROWS_GT_TNUM', 'flagged', COUNT(*),
       'projects with more turbine rows than reported p_tnum (count = projects); see v_project_summary'
FROM (SELECT project_id FROM stg_turbine_clean WHERE project_id IS NOT NULL
      GROUP BY project_id HAVING COUNT(*) > MAX(turbine_count)) x
HAVING COUNT(*) > 0;

-- @step dq_rows_lt_tnum
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 'p_tnum', 'PROJECT_ROWS_LT_TNUM', 'flagged', COUNT(*),
       'projects with fewer turbine rows than reported p_tnum (count = projects); expected for decommissioned/unmapped turbines'
FROM (SELECT project_id FROM stg_turbine_clean WHERE project_id IS NOT NULL
      GROUP BY project_id HAVING COUNT(*) < MAX(turbine_count)) x
HAVING COUNT(*) > 0;

-- @step dq_rsa_derived
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_rsa', 'RSA_DERIVED_NOT_STORED', 'flagged', COUNT(*),
       CONCAT(SUM(ABS(swept_area_src_m2 - PI() * POW(rotor_diameter_m / 2, 2)) >= 0.1),
              ' rows differ from pi*(t_rd/2)^2 by >= 0.1 m2; swept area computed in views, kept raw in staging')
FROM stg_turbine_clean WHERE swept_area_src_m2 IS NOT NULL AND rotor_diameter_m IS NOT NULL HAVING COUNT(*) > 0;

-- @step dq_ttlh_mismatch
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_ttlh', 'TTLH_NE_HH_PLUS_RADIUS', 'flagged', COUNT(*),
       'reported tip height differs from hub height + rotor radius by >= 1 m (value kept as reported)'
FROM stg_turbine_clean
WHERE total_height_m IS NOT NULL AND hub_height_m IS NOT NULL AND rotor_diameter_m IS NOT NULL
  AND ABS(total_height_m - (hub_height_m + rotor_diameter_m / 2)) >= 1
HAVING COUNT(*) > 0;

-- @step dq_target_missing
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_cap', 'TARGET_MISSING', 'flagged', COUNT(*),
       'turbines kept in database but excluded from v_ml_training_set (no rated capacity)'
FROM stg_turbine_clean WHERE reject_reason IS NULL AND rated_capacity_kw IS NULL HAVING COUNT(*) > 0;

-- @step dq_partial_model
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, 't_model', 'MODEL_OR_MANUFACTURER_ONLY', 'flagged', COUNT(*),
       CONCAT(SUM(model_name IS NULL), ' with manufacturer but no model; ',
              SUM(manufacturer_name IS NULL), ' with model but no manufacturer')
FROM stg_turbine_clean
WHERE reject_reason IS NULL AND (manufacturer_name IS NULL) <> (model_name IS NULL)
HAVING COUNT(*) > 0;

-- @step dq_rejected
INSERT INTO data_quality_log (run_id, column_name, issue_code, action, affected_rows, detail)
SELECT @run_id, '*', 'ROW_REJECTED', 'rejected', COUNT(*),
       LEFT(CONCAT('reasons: ', GROUP_CONCAT(DISTINCT reject_reason SEPARATOR ' | ')), 255)
FROM stg_turbine_clean WHERE reject_reason IS NOT NULL HAVING COUNT(*) > 0;
