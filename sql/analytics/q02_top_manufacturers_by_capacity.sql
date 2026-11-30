-- id: q02
-- title: Manufacturers with the highest average turbine capacity
-- question: Which manufacturers have the highest average turbine capacity?
-- chart: bar
-- concepts: CTE, JOIN, GROUP BY + HAVING (minimum sample size), RANK() window, scalar subquery for the national average
-- purpose: Ranks manufacturers by mean rated capacity, keeping only manufacturers with at least 100 turbines that have a known capacity so that averages are not driven by a handful of turbines. Also shows each manufacturer's installation-year range, because newer fleets are expected to be larger.
WITH per_manufacturer AS (
    SELECT
        m.manufacturer_name,
        COUNT(t.rated_capacity_kw)            AS turbines_with_capacity,
        AVG(t.rated_capacity_kw)              AS avg_capacity_kw,
        MIN(p.online_year)                    AS first_year,
        MAX(p.online_year)                    AS last_year,
        COUNT(DISTINCT t.project_id)          AS projects
    FROM turbine t
    JOIN turbine_model tm ON tm.model_id       = t.model_id
    JOIN manufacturer  m  ON m.manufacturer_id = tm.manufacturer_id
    JOIN project       p  ON p.project_id      = t.project_id
    WHERE t.rated_capacity_kw IS NOT NULL
    GROUP BY m.manufacturer_id, m.manufacturer_name
    HAVING COUNT(t.rated_capacity_kw) >= 100
)
SELECT
    RANK() OVER (ORDER BY avg_capacity_kw DESC)                   AS capacity_rank,
    manufacturer_name,
    turbines_with_capacity,
    projects,
    ROUND(avg_capacity_kw, 1)                                     AS avg_capacity_kw,
    ROUND(avg_capacity_kw - (SELECT AVG(rated_capacity_kw) FROM turbine), 1) AS diff_from_national_avg_kw,
    first_year,
    last_year
FROM per_manufacturer
ORDER BY capacity_rank, manufacturer_name
