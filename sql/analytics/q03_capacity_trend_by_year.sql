-- id: q03
-- title: Average rated capacity by installation year
-- question: How has average rated capacity changed over installation years?
-- chart: line
-- concepts: VIEW (v_capacity_by_year), window functions LAG and moving AVG, filtering
-- purpose: Uses the v_capacity_by_year view (turbine JOIN project, grouped by online year) and adds the year-over-year change and a 3-year moving average with window functions. Turbines with an unknown project year (-9999) or unknown capacity are excluded by the view's definition and by AVG ignoring NULLs. Years with fewer than 30 turbines of known capacity are flagged as small_sample.
SELECT
    online_year,
    turbines,
    turbines_with_capacity,
    avg_capacity_kw,
    ROUND(avg_capacity_kw - LAG(avg_capacity_kw) OVER (ORDER BY online_year), 1)          AS change_vs_prev_year_kw,
    ROUND(AVG(avg_capacity_kw) OVER (ORDER BY online_year ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1)
                                                                                           AS moving_avg_3yr_kw,
    avg_rotor_diameter_m,
    avg_hub_height_m,
    CASE WHEN turbines_with_capacity < 30 THEN 1 ELSE 0 END                               AS small_sample
FROM v_capacity_by_year
WHERE turbines_with_capacity > 0
ORDER BY online_year
