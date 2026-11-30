-- id: q04
-- part: b
-- title: Distinct (rotor diameter, rated capacity) combinations
-- question: What is the relationship between rotor diameter and rated capacity?
-- chart: scatter
-- concepts: GROUP BY two columns, COUNT, filtering NULLs
-- purpose: Collapses the turbines into the distinct rotor-diameter / capacity combinations with how many turbines share each one, used for the bubble scatter plot (exact values, no sampling).
SELECT
    rotor_diameter_m,
    rated_capacity_kw,
    COUNT(*) AS turbines
FROM turbine
WHERE rotor_diameter_m IS NOT NULL AND rated_capacity_kw IS NOT NULL
GROUP BY rotor_diameter_m, rated_capacity_kw
ORDER BY rotor_diameter_m, rated_capacity_kw
