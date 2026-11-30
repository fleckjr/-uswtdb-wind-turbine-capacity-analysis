-- id: q05
-- title: Rated capacity across US states
-- question: How does turbine capacity vary across US states?
-- chart: choropleth
-- concepts: 4-table JOIN (turbine-county-state, turbine-project), GROUP BY, HAVING, conditional aggregation, subquery
-- purpose: Capacity statistics per state (via county -> state, so the state is never duplicated on the turbine row). States with fewer than 10 turbines with known capacity are excluded by HAVING. Offshore turbines in federal waters have no state and are therefore not part of this query.
SELECT
    s.state_code,
    s.state_name,
    s.census_region,
    COUNT(*)                                        AS turbines,
    COUNT(t.rated_capacity_kw)                      AS turbines_with_capacity,
    ROUND(AVG(t.rated_capacity_kw), 1)              AS avg_capacity_kw,
    MAX(t.rated_capacity_kw)                        AS max_capacity_kw,
    ROUND(SUM(t.rated_capacity_kw) / 1000, 1)       AS total_capacity_mw,
    SUM(p.online_year >= 2015)                      AS turbines_since_2015,
    ROUND(AVG(p.online_year), 1)                    AS avg_online_year,
    ROUND(100 * SUM(t.rated_capacity_kw) /
          (SELECT SUM(rated_capacity_kw) FROM turbine), 2) AS pct_of_us_capacity
FROM turbine t
JOIN county  c ON c.county_fips = t.county_fips
JOIN state   s ON s.state_code  = c.state_code
JOIN project p ON p.project_id  = t.project_id
GROUP BY s.state_code, s.state_name, s.census_region
HAVING COUNT(t.rated_capacity_kw) >= 10
ORDER BY avg_capacity_kw DESC
