-- id: q08
-- part: a
-- title: Distribution of turbine rated capacities (500 kW bins)
-- question: What is the distribution of turbine capacities?
-- chart: histogram
-- concepts: CTE with computed bins, GROUP BY, window functions SUM() OVER () for percentages and running cumulative share
-- purpose: Histogram of rated capacity in 500 kW bins with the share and cumulative share of turbines. Only turbines with a known capacity are counted (the -9999 placeholders are NULL and filtered out).
WITH bins AS (
    SELECT FLOOR(rated_capacity_kw / 500) * 500 AS bin_start_kw,
           COUNT(*)                             AS turbines
    FROM turbine
    WHERE rated_capacity_kw IS NOT NULL
    GROUP BY bin_start_kw
)
SELECT
    bin_start_kw,
    bin_start_kw + 500                                                    AS bin_end_kw,
    turbines,
    ROUND(100 * turbines / SUM(turbines) OVER (), 2)                      AS pct_turbines,
    ROUND(100 * SUM(turbines) OVER (ORDER BY bin_start_kw) / SUM(turbines) OVER (), 2) AS cumulative_pct
FROM bins
ORDER BY bin_start_kw
