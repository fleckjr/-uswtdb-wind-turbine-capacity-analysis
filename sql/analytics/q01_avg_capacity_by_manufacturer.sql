-- id: q01
-- title: Average rated capacity by manufacturer
-- question: What is the average rated capacity by manufacturer?
-- chart: bar
-- concepts: 3-table JOIN, GROUP BY, COUNT/AVG/MIN/MAX/STDDEV, scalar subquery, NULL handling
-- purpose: One row per manufacturer with turbine counts, capacity statistics and its share of all turbines that have a capacity. Turbines whose capacity is missing (-9999 in the source, NULL in the database) are counted separately and excluded from the averages.
SELECT
    m.manufacturer_name,
    COUNT(*)                                        AS turbines,
    COUNT(t.rated_capacity_kw)                      AS turbines_with_capacity,
    COUNT(*) - COUNT(t.rated_capacity_kw)           AS turbines_missing_capacity,
    ROUND(AVG(t.rated_capacity_kw), 1)              AS avg_capacity_kw,
    MIN(t.rated_capacity_kw)                        AS min_capacity_kw,
    MAX(t.rated_capacity_kw)                        AS max_capacity_kw,
    ROUND(STDDEV_SAMP(t.rated_capacity_kw), 1)      AS sd_capacity_kw,
    ROUND(100 * COUNT(t.rated_capacity_kw) /
          (SELECT COUNT(rated_capacity_kw) FROM turbine), 2) AS pct_of_all_turbines
FROM turbine t
JOIN turbine_model tm ON tm.model_id        = t.model_id
JOIN manufacturer  m  ON m.manufacturer_id  = tm.manufacturer_id
GROUP BY m.manufacturer_id, m.manufacturer_name
ORDER BY turbines DESC, m.manufacturer_name
