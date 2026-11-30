-- id: q06
-- title: Offshore vs onshore turbines
-- question: What is the average capacity of offshore versus onshore turbines?
-- chart: bar
-- concepts: JOIN, GROUP BY on a derived label, COUNT DISTINCT, multiple aggregates
-- purpose: Compares the two groups on capacity, rotor diameter, hub height, installation year and number of projects. Missing capacities are excluded from averages and counted separately.
SELECT
    CASE t.is_offshore WHEN 1 THEN 'Offshore' ELSE 'Onshore' END AS location_type,
    COUNT(*)                                     AS turbines,
    COUNT(t.rated_capacity_kw)                   AS turbines_with_capacity,
    COUNT(DISTINCT t.project_id)                 AS projects,
    ROUND(AVG(t.rated_capacity_kw), 1)           AS avg_capacity_kw,
    MIN(t.rated_capacity_kw)                     AS min_capacity_kw,
    MAX(t.rated_capacity_kw)                     AS max_capacity_kw,
    ROUND(AVG(t.rotor_diameter_m), 1)            AS avg_rotor_diameter_m,
    ROUND(AVG(t.hub_height_m), 1)                AS avg_hub_height_m,
    MIN(p.online_year)                           AS first_year,
    MAX(p.online_year)                           AS last_year
FROM turbine t
JOIN project p ON p.project_id = t.project_id
GROUP BY location_type
ORDER BY location_type
