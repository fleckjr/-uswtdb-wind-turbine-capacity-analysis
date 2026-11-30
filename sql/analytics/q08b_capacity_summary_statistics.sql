-- id: q08
-- part: b
-- title: Summary statistics of rated capacity
-- question: What is the distribution of turbine capacities?
-- chart: none
-- concepts: CTE, ROW_NUMBER() and COUNT() OVER () for exact quartiles, conditional aggregation, scalar subqueries
-- purpose: Exact quartiles (nearest-rank method) computed in SQL, plus mean, standard deviation, the most common capacity and how many turbines have no capacity in the source.
WITH ordered AS (
    SELECT rated_capacity_kw AS cap,
           ROW_NUMBER() OVER (ORDER BY rated_capacity_kw) AS rn,
           COUNT(*)     OVER ()                           AS n
    FROM turbine
    WHERE rated_capacity_kw IS NOT NULL
)
SELECT
    (SELECT COUNT(*) FROM turbine)                                        AS turbines_total,
    MAX(n)                                                                AS turbines_with_capacity,
    (SELECT COUNT(*) FROM turbine WHERE rated_capacity_kw IS NULL)        AS turbines_missing_capacity,
    MIN(cap)                                                              AS min_kw,
    MAX(CASE WHEN rn = CEIL(0.25 * n) THEN cap END)                       AS q1_kw,
    MAX(CASE WHEN rn = CEIL(0.50 * n) THEN cap END)                       AS median_kw,
    MAX(CASE WHEN rn = CEIL(0.75 * n) THEN cap END)                       AS q3_kw,
    MAX(cap)                                                              AS max_kw,
    ROUND(AVG(cap), 1)                                                    AS mean_kw,
    ROUND(STDDEV_SAMP(cap), 1)                                            AS sd_kw,
    (SELECT rated_capacity_kw FROM turbine WHERE rated_capacity_kw IS NOT NULL
      GROUP BY rated_capacity_kw ORDER BY COUNT(*) DESC, rated_capacity_kw LIMIT 1) AS mode_kw,
    (SELECT COUNT(*) FROM turbine WHERE rated_capacity_kw =
        (SELECT rated_capacity_kw FROM turbine WHERE rated_capacity_kw IS NOT NULL
          GROUP BY rated_capacity_kw ORDER BY COUNT(*) DESC, rated_capacity_kw LIMIT 1)) AS mode_turbines,
    (SELECT COUNT(DISTINCT rated_capacity_kw) FROM turbine)               AS distinct_capacity_values
FROM ordered
