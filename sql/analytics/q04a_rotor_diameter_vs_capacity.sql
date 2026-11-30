-- id: q04
-- part: a
-- title: Rotor diameter vs rated capacity (10 m bins and correlation)
-- question: What is the relationship between rotor diameter and rated capacity?
-- chart: line
-- concepts: CTE, computed GROUP BY bins, aggregate-based Pearson correlation in SQL, CROSS JOIN
-- purpose: Groups turbines into 10 m rotor-diameter bins and reports the capacity statistics of each bin, together with the Pearson correlation coefficient r computed over all turbines that have both values (r = cov(x,y) / (sd(x) * sd(y)), computed with population aggregates).
WITH base AS (
    SELECT rotor_diameter_m AS rd, rated_capacity_kw AS cap
    FROM turbine
    WHERE rotor_diameter_m IS NOT NULL AND rated_capacity_kw IS NOT NULL
),
stats AS (
    SELECT COUNT(*) AS n_pairs,
           (AVG(rd * cap) - AVG(rd) * AVG(cap)) / (STDDEV_POP(rd) * STDDEV_POP(cap)) AS pearson_r
    FROM base
)
SELECT
    FLOOR(b.rd / 10) * 10                 AS rd_bin_start_m,
    FLOOR(b.rd / 10) * 10 + 10            AS rd_bin_end_m,
    COUNT(*)                              AS turbines,
    ROUND(AVG(b.cap), 1)                  AS avg_capacity_kw,
    MIN(b.cap)                            AS min_capacity_kw,
    MAX(b.cap)                            AS max_capacity_kw,
    ROUND(AVG(b.cap) / AVG(b.rd), 2)      AS kw_per_m_diameter,
    s.n_pairs,
    ROUND(s.pearson_r, 4)                 AS pearson_r
FROM base b
CROSS JOIN stats s
GROUP BY rd_bin_start_m, rd_bin_end_m, s.n_pairs, s.pearson_r
ORDER BY rd_bin_start_m
