-- id: q07
-- title: Projects with the largest number of turbines
-- question: Which projects contain the largest number of turbines?
-- chart: bar
-- concepts: VIEW (v_project_summary), JOIN, correlated subqueries, GROUP_CONCAT, filtering, ORDER BY + LIMIT
-- purpose: Top 15 projects by turbine rows present in the database, compared with the turbine count the source reports for the project (p_tnum). Placeholder groups named "unknown ..." are excluded because they are area groupings, not real projects. The dominant turbine model and the states spanned are found with correlated subqueries.
SELECT
    ps.project_id,
    ps.project_name,
    ps.online_year,
    ps.turbine_rows,
    ps.reported_turbine_count,
    ps.row_count_status,
    ps.avg_turbine_capacity_kw,
    ps.project_capacity_mw,
    (SELECT GROUP_CONCAT(DISTINCT c.state_code ORDER BY c.state_code SEPARATOR ', ')
       FROM turbine t JOIN county c ON c.county_fips = t.county_fips
      WHERE t.project_id = ps.project_id)                     AS states,
    (SELECT CONCAT_WS(' ', m.manufacturer_name, tm.model_name)
       FROM turbine t
       JOIN turbine_model tm ON tm.model_id = t.model_id
       LEFT JOIN manufacturer m ON m.manufacturer_id = tm.manufacturer_id
      WHERE t.project_id = ps.project_id
      GROUP BY tm.model_id, m.manufacturer_name, tm.model_name
      ORDER BY COUNT(*) DESC, tm.model_id
      LIMIT 1)                                                AS most_common_model
FROM v_project_summary ps
WHERE ps.is_name_unknown = 0
ORDER BY ps.turbine_rows DESC, ps.project_name
LIMIT 15
