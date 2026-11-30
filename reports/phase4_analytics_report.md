# Phase 4: SQL Analytical Queries (report)

_Generated 2026-11-29 18:19 by `scripts/run_analytics.py`. Every table below is the live result of the SQL shown, executed on MySQL 8.4.0. Source data: `data/raw/uswtdb.csv` (SHA-256 `e500025cc51916e6…`). Interactive charts: `reports/phase4_analytics_report.html` and `reports/figures/`._

**Missing values.** The database stores the source placeholders (`-9999`, `"missing"`, empty) as SQL NULL (Phase 3). AVG, MIN, MAX and STDDEV ignore NULLs. Every query also filters or counts missing rated capacities explicitly (`rated_capacity_kw IS NOT NULL`, `COUNT(*) - COUNT(col)`), so no placeholder can enter a result. `scripts/test_analytics.py` verifies this and recomputes every result independently from the raw CSV.

**Note on the question count.** The project plan lists 8 example questions, all answered here. Questions 1 and 2 overlap: q02 is a filtered, ranked version of q01.

## Contents

- [Q01: What is the average rated capacity by manufacturer?](#q01)
- [Q02: Which manufacturers have the highest average turbine capacity?](#q02)
- [Q03: How has average rated capacity changed over installation years?](#q03)
- [Q04: What is the relationship between rotor diameter and rated capacity?](#q04)
- [Q05: How does turbine capacity vary across US states?](#q05)
- [Q06: What is the average capacity of offshore versus onshore turbines?](#q06)
- [Q07: Which projects contain the largest number of turbines?](#q07)
- [Q08: What is the distribution of turbine capacities?](#q08)

<a id='q01'></a>
## Q01. What is the average rated capacity by manufacturer?

**What the query does.** One row per manufacturer with turbine counts, capacity statistics and its share of all turbines that have a capacity. Turbines whose capacity is missing (-9999 in the source, NULL in the database) are counted separately and excluded from the averages.

**SQL concepts:** 3-table JOIN, GROUP BY, COUNT/AVG/MIN/MAX/STDDEV, scalar subquery, NULL handling

File: [`sql/analytics/q01_avg_capacity_by_manufacturer.sql`](../sql/analytics/q01_avg_capacity_by_manufacturer.sql)

```sql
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
```

**Result** (62 rows):

| manufacturer_name | turbines | turbines_with_capacity | turbines_missing_capacity | avg_capacity_kw | min_capacity_kw | max_capacity_kw | sd_capacity_kw | pct_of_all_turbines |
|---|---|---|---|---|---|---|---|---|
| GE Wind | 34,477 | 34,477 | 0 | 2,060 | 1500 | 13,000 | 664.6 | 47.59 |
| Vestas | 18,082 | 18,082 | 0 | 2,379.7 | 65 | 6000 | 1,014.3 | 24.96 |
| Siemens | 4675 | 4675 | 0 | 2,343.9 | 2300 | 3200 | 151.9 | 6.45 |
| Gamesa | 2967 | 2967 | 0 | 1,852.2 | 660 | 2100 | 448 | 4.1 |
| Siemens Gamesa Renewable Energy | 2790 | 2790 | 0 | 2,978.2 | 676 | 11,000 | 1,428.1 | 3.85 |
| Mitsubishi | 2200 | 2200 | 0 | 1,356.8 | 600 | 2400 | 636.2 | 3.04 |
| Nordex | 1984 | 1984 | 0 | 3,547.4 | 600 | 4800 | 875.7 | 2.74 |
| Suzlon | 1137 | 1137 | 0 | 2,001.5 | 950 | 2100 | 279.1 | 1.57 |
| Acciona | 758 | 758 | 0 | 1,810.7 | 1500 | 3000 | 608.3 | 1.05 |
| REpower | 559 | 559 | 0 | 2,033.6 | 2000 | 2050 | 23.5 | 0.77 |
| GE Vernova | 521 | 521 | 0 | 3,403.5 | 750 | 6100 | 1,323.1 | 0.72 |
| NEG Micon | 437 | 437 | 0 | 992.2 | 100 | 1650 | 356.9 | 0.6 |
| Enron | 394 | 394 | 0 | 750 | 750 | 750 | 0 | 0.54 |
| Clipper | 198 | 198 | 0 | 2,500 | 2500 | 2500 | 0 | 0.27 |
| Goldwind | 194 | 194 | 0 | 1,887 | 1500 | 3570 | 499.9 | 0.27 |
| Micon | 189 | 189 | 0 | 125.6 | 60 | 595 | 92.4 | 0.26 |
| Bonus | 174 | 174 | 0 | 773.1 | 65 | 1300 | 593.9 | 0.24 |
| Nordtank | 164 | 164 | 0 | 81.4 | 65 | 500 | 82.1 | 0.23 |
| Northern Power Systems | 98 | 97 | 1 | 122.7 | 100 | 2300 | 223.4 | 0.13 |
| Zond | 65 | 65 | 0 | 716.2 | 550 | 750 | 75.6 | 0.09 |
| Goldwind Americas | 48 | 48 | 0 | 4,200 | 4200 | 4200 | 0 | 0.07 |
| DeWind | 34 | 34 | 0 | 2,000 | 2000 | 2000 | 0 | 0.05 |
| Vensys | 32 | 32 | 0 | 1,828.1 | 1500 | 3000 | 630 | 0.04 |
| Alstom | 24 | 24 | 0 | 1,670 | 1670 | 1670 | 0 | 0.03 |
| Sany | 21 | 21 | 0 | 1,895.2 | 1800 | 2000 | 102.4 | 0.03 |
| Fuhrlander | 19 | 19 | 0 | 1,202.6 | 100 | 2500 | 593.6 | 0.03 |
| China Creative Wind Energy | 17 | 17 | 0 | 3,600 | 3600 | 3600 | 0 | 0.02 |
| Entegrity | 17 | 17 | 0 | 50 | 50 | 50 | 0 | 0.02 |
| HZ Windpower | 16 | 16 | 0 | 2,000 | 2000 | 2000 | 0 | 0.02 |
| EWT | 13 | 13 | 0 | 888.5 | 750 | 900 | 41.6 | 0.02 |
| NedWind | 13 | 13 | 0 | 500 | 500 | 500 | 0 | 0.02 |
| AOC | 12 | 12 | 0 | 55 | 50 | 65 | 7.4 | 0.02 |
| Seaforth | 12 | 12 | 0 | 64.6 | 60 | 65 | 1.4 | 0.02 |
| Vergnet | 9 | 9 | 0 | 275 | 275 | 275 | 0 | 0.01 |
| PowerWind | 8 | 8 | 0 | 900 | 900 | 900 | 0 | 0.01 |
| RRB | 8 | 8 | 0 | 600 | 600 | 600 | 0 | 0.01 |
| Guodian | 6 | 6 | 0 | 1,500 | 1500 | 1500 | 0 | 0.01 |
| Windmatic | 6 | 6 | 0 | 90 | 65 | 95 | 12.2 | 0.01 |
| Aeronautica | 5 | 5 | 0 | 750 | 750 | 750 | 0 | 0.01 |
| Endurance | 4 | 4 | 0 | 50 | 50 | 50 | 0 | 0.01 |
| Hyundai | 4 | 4 | 0 | 1,825 | 1650 | 2000 | 202.1 | 0.01 |
| Sinovel | 4 | 4 | 0 | 1,500 | 1500 | 1500 | 0 | 0.01 |
| AAER | 3 | 3 | 0 | 1,500 | 1500 | 1500 | 0 | 0 |
| Nordic | 3 | 3 | 0 | 1,000 | 1000 | 1000 | 0 | 0 |
| Samsung | 3 | 3 | 0 | 2,500 | 2500 | 2500 | 0 | 0 |
| Turbowinds | 3 | 3 | 0 | 533.3 | 400 | 600 | 115.5 | 0 |
| AWE | 2 | 2 | 0 | 900 | 900 | 900 | 0 | 0 |
| Bora | 2 | 2 | 0 | 100 | 100 | 100 | 0 | 0 |
| Elecon | 2 | 2 | 0 | 600 | 600 | 600 | 0 | 0 |
| Kenersys | 2 | 2 | 0 | 2,500 | 2500 | 2500 | 0 | 0 |
| Lolland | 2 | 2 | 0 | 75 | 75 | 75 | 0 | 0 |
| Siva | 2 | 2 | 0 | 250 | 250 | 250 | 0 | 0 |
| Westinghouse | 2 | 2 | 0 | 600 | 600 | 600 | 0 | 0 |
| Bergey Energy | 1 | 1 | 0 | 50 | 50 | 50 | NULL | 0 |
| Changzhou Railcar Propulsion Engineering Research and Development Center | 1 | 1 | 0 | 1,500 | 1500 | 1500 | NULL | 0 |
| DWT | 1 | 1 | 0 | 350 | 350 | 350 | NULL | 0 |
| Leitner Poma | 1 | 1 | 0 | 1,500 | 1500 | 1500 | NULL | 0 |
| Norwin | 1 | 1 | 0 | 225 | 225 | 225 | NULL | 0 |
| Renewtech LLC | 1 | 1 | 0 | 99 | 99 | 99 | NULL | 0 |
| Unison | 1 | 1 | 0 | 750 | 750 | 750 | NULL | 0 |
| Wind Energy Solutions | 1 | 1 | 0 | 80 | 80 | 80 | NULL | 0 |
| Wind World | 1 | 1 | 0 | 250 | 250 | 250 | NULL | 0 |

**Chart:** [`reports/figures/q01.html`](figures/q01.html) (interactive Plotly)

### Interpretation

- **Fleet concentration.** 62 manufacturers appear in the data. **GE Wind** (34,477 turbines, 47.6% of turbines with a known capacity) and **Vestas** (18,082, 25.0%) account for almost three quarters of the fleet. Siemens, Gamesa and Siemens Gamesa Renewable Energy follow, at 3.9–6.5% each.
- **Where missing capacities are.** Only one turbine with a known manufacturer is missing its capacity (Northern Power Systems). The 3,282 missing capacities are almost entirely turbines with no manufacturer reported. So the manufacturer averages are essentially complete, and the turbines of unknown make (about 4.3% of the fleet) are not in this table.
- **Large manufacturers vary widely.** GE Wind ranges from 1,500 to 13,000 kW. Its 13,000 kW maximum is the offshore Vineyard Wind turbines (see q06).
- **Small manufacturers.** Many have only a few turbines and a standard deviation of 0, meaning they built a single turbine type. Their averages describe one model rather than a manufacturer-wide trend, which is why q02 applies a minimum sample size.

<a id='q02'></a>
## Q02. Which manufacturers have the highest average turbine capacity?

**What the query does.** Ranks manufacturers by mean rated capacity, keeping only manufacturers with at least 100 turbines that have a known capacity so that averages are not driven by a handful of turbines. Also shows each manufacturer's installation-year range, because newer fleets are expected to be larger.

**SQL concepts:** CTE, JOIN, GROUP BY + HAVING (minimum sample size), RANK() window, scalar subquery for the national average

File: [`sql/analytics/q02_top_manufacturers_by_capacity.sql`](../sql/analytics/q02_top_manufacturers_by_capacity.sql)

```sql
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
```

**Result** (18 rows):

| capacity_rank | manufacturer_name | turbines_with_capacity | projects | avg_capacity_kw | diff_from_national_avg_kw | first_year | last_year |
|---|---|---|---|---|---|---|---|
| 1 | Nordex | 1984 | 45 | 3,547.4 | 1,368.7 | 1999 | 2025 |
| 2 | GE Vernova | 521 | 27 | 3,403.5 | 1,224.8 | 2004 | 2025 |
| 3 | Siemens Gamesa Renewable Energy | 2790 | 59 | 2,978.2 | 799.5 | 2001 | 2025 |
| 4 | Clipper | 198 | 19 | 2,500 | 321.3 | 2007 | 2012 |
| 5 | Vestas | 18,082 | 397 | 2,379.7 | 201 | 1982 | 2025 |
| 6 | Siemens | 4675 | 93 | 2,343.9 | 165.2 | 2006 | 2021 |
| 7 | GE Wind | 34,477 | 640 | 2,060 | -118.7 | 2001 | 2025 |
| 8 | REpower | 559 | 16 | 2,033.6 | -145.1 | 2009 | 2012 |
| 9 | Suzlon | 1137 | 60 | 2,001.5 | -177.3 | 2003 | 2012 |
| 10 | Goldwind | 194 | 26 | 1,887 | -291.8 | 2009 | 2019 |
| 11 | Gamesa | 2967 | 68 | 1,852.2 | -326.6 | 2001 | 2021 |
| 12 | Acciona | 758 | 12 | 1,810.7 | -368 | 2008 | 2015 |
| 13 | Mitsubishi | 2200 | 33 | 1,356.8 | -821.9 | 2001 | 2012 |
| 14 | NEG Micon | 437 | 48 | 992.2 | -1,186.5 | 1997 | 2015 |
| 15 | Bonus | 174 | 10 | 773.1 | -1,405.6 | 1984 | 2006 |
| 16 | Enron | 394 | 4 | 750 | -1,428.7 | 1998 | 1999 |
| 17 | Micon | 189 | 7 | 125.6 | -2,053.2 | 1982 | 2002 |
| 18 | Nordtank | 164 | 6 | 81.4 | -2,097.3 | 1984 | 2011 |

**Chart:** [`reports/figures/q02.html`](figures/q02.html) (interactive Plotly)

### Interpretation

- **Ranking.** Of the 18 manufacturers with at least 100 turbines of known capacity, the highest averages are **Nordex** (3,547 kW, +1,369 kW above the all-turbine mean of 2,178.7 kW), **GE Vernova** (3,404 kW) and **Siemens Gamesa Renewable Energy** (2,978 kW).
- **Installation years line up with the ranking.** The bottom of the ranking (Micon 126 kW, Nordtank 81 kW, Enron 750 kW, Bonus 773 kW) is made up of manufacturers whose installations end by 1999–2015 and begin in the 1980s and 1990s. Clipper, REpower and Suzlon stopped appearing after 2012.
- **What this means.** Manufacturer identity is strongly entangled with installation era. A high average may mostly reflect *when* a manufacturer sold turbines in the US, not a design advantage. The installation-year range is reported alongside each manufacturer for this reason, and it matters for interpreting the manufacturer feature in Phase 5.
- **Rebrands are separate rows.** Rebrands are not merged (Phase 2 decision). GE Wind (2,060 kW) and GE Vernova (3,404 kW) appear separately, and GE Vernova's turbines are from a later period (mean online year 2024.0, against 2014.6 for GE Wind).

<a id='q03'></a>
## Q03. How has average rated capacity changed over installation years?

**What the query does.** Uses the v_capacity_by_year view (turbine JOIN project, grouped by online year) and adds the year-over-year change and a 3-year moving average with window functions. Turbines with an unknown project year (-9999) or unknown capacity are excluded by the view's definition and by AVG ignoring NULLs. Years with fewer than 30 turbines of known capacity are flagged as small_sample.

**SQL concepts:** VIEW (v_capacity_by_year), window functions LAG and moving AVG, filtering

File: [`sql/analytics/q03_capacity_trend_by_year.sql`](../sql/analytics/q03_capacity_trend_by_year.sql)

```sql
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
```

**Result** (39 rows):

| online_year | turbines | turbines_with_capacity | avg_capacity_kw | change_vs_prev_year_kw | moving_avg_3yr_kw | avg_rotor_diameter_m | avg_hub_height_m | small_sample |
|---|---|---|---|---|---|---|---|---|
| 1982 | 879 | 4 | 80.8 | NULL | 80.8 | NULL | NULL | 1 |
| 1984 | 155 | 155 | 65 | -15.8 | 72.9 | 16.3 | 24 | 0 |
| 1985 | 148 | 35 | 186 | 121 | 110.6 | 16.8 | 24.1 | 0 |
| 1986 | 57 | 57 | 150.9 | -35.1 | 134 | 20.4 | 25.3 | 0 |
| 1987 | 193 | 179 | 107.8 | -43.1 | 148.2 | NULL | NULL | 0 |
| 1990 | 1 | 1 | 350 | 242.2 | 202.9 | NULL | NULL | 1 |
| 1991 | 1 | 1 | 225 | -125 | 227.6 | 27 | NULL | 1 |
| 1992 | 2 | 2 | 375 | 150 | 316.7 | 36 | 41.5 | 1 |
| 1994 | 10 | 10 | 470 | 95 | 356.7 | 40.2 | 40 | 1 |
| 1995 | 1 | 1 | 65 | -405 | 303.3 | 15.5 | 25 | 1 |
| 1997 | 228 | 38 | 495.8 | 430.8 | 343.6 | 37.7 | 41.7 | 0 |
| 1998 | 184 | 184 | 724.7 | 228.9 | 428.5 | 47.6 | 52.2 | 0 |
| 1999 | 524 | 524 | 727.6 | 2.9 | 649.4 | 48.5 | 61.1 | 0 |
| 2000 | 28 | 28 | 848.4 | 120.8 | 766.9 | 48.9 | 61.5 | 1 |
| 2001 | 1701 | 1701 | 906.8 | 58.4 | 827.6 | 55.2 | 58.5 | 0 |
| 2002 | 457 | 457 | 875 | -31.8 | 876.7 | 52.4 | 62.7 | 0 |
| 2003 | 915 | 915 | 1,618 | 743 | 1,133.3 | 79.1 | 71.8 | 0 |
| 2004 | 87 | 86 | 1,159.7 | -458.3 | 1,217.6 | 61.9 | 66.9 | 0 |
| 2005 | 1209 | 1149 | 1,522.4 | 362.7 | 1,433.4 | 80.6 | 74.5 | 0 |
| 2006 | 1025 | 1024 | 1,612.8 | 90.4 | 1,431.6 | 79.5 | 74.7 | 0 |
| 2007 | 2968 | 2968 | 1,663.6 | 50.8 | 1,599.6 | 81.9 | 78.2 | 0 |
| 2008 | 4827 | 4826 | 1,686.3 | 22.7 | 1,654.2 | 83.4 | 78.2 | 0 |
| 2009 | 5697 | 5695 | 1,741.1 | 54.8 | 1,697 | 84 | 78.7 | 0 |
| 2010 | 2959 | 2954 | 1,773.8 | 32.7 | 1,733.7 | 86.3 | 79.4 | 0 |
| 2011 | 3494 | 3482 | 1,983.8 | 210 | 1,832.9 | 92.9 | 80.9 | 0 |
| 2012 | 6660 | 6640 | 1,956.9 | -26.9 | 1,904.8 | 95.5 | 83.9 | 0 |
| 2013 | 579 | 566 | 1,846.7 | -110.2 | 1,929.1 | 96.4 | 80.4 | 0 |
| 2014 | 2503 | 2498 | 1,940.7 | 94 | 1,914.8 | 99.4 | 82.7 | 0 |
| 2015 | 4305 | 4288 | 2,004.1 | 63.4 | 1,930.5 | 102.3 | 82.4 | 0 |
| 2016 | 3814 | 3809 | 2,153.9 | 149.8 | 2,032.9 | 108.2 | 83 | 0 |
| 2017 | 4349 | 4341 | 2,110.6 | -43.3 | 2,089.5 | 106.1 | 83.5 | 0 |
| 2018 | 3109 | 3056 | 2,442.7 | 332.1 | 2,235.7 | 115.9 | 88.2 | 0 |
| 2019 | 3583 | 3568 | 2,549.8 | 107.1 | 2,367.7 | 121.2 | 90.1 | 0 |
| 2020 | 6231 | 6172 | 2,761.5 | 211.7 | 2,584.7 | 124.9 | 90.1 | 0 |
| 2021 | 4491 | 4366 | 3,011.5 | 250 | 2,774.3 | 127.9 | 94.3 | 0 |
| 2022 | 2625 | 2613 | 3,263.3 | 251.8 | 3,012.1 | 132.1 | 98.5 | 0 |
| 2023 | 1993 | 1973 | 3,338.9 | 75.6 | 3,204.6 | 132.9 | 101 | 0 |
| 2024 | 1236 | 1140 | 3,573.9 | 235 | 3,392 | 137.4 | 106 | 0 |
| 2025 | 1097 | 932 | 4,693 | 1,119.1 | 3,868.6 | 151.8 | 106.7 | 0 |

**Chart:** [`reports/figures/q03.html`](figures/q03.html) (interactive Plotly)

### Interpretation

- **Overall trend.** Average rated capacity rose from about 65–186 kW in the mid-1980s to 906.8 kW in 2001, 1,741 kW in 2009, 2,761 kW in 2020 and 3,574 kW in 2024. The 3-year moving average increases in every year after 2014.
- **Rotor and hub grew too.** Average rotor diameter rose from 55.2 m (2001) to 137.4 m (2024), and average hub height from 58.5 m to 106.0 m. Design size and capacity grew together over time.
- **2025.** 4,693 kW (+1,119 kW over 2024) is the largest single-year jump. 60 of the 79 offshore turbines (11–13 MW, see q06) came online in 2025. Without them, the 2025 onshore average is 4,181 kW, still the highest of any year. The file may not contain every 2025 installation yet, so 2025 should be read as provisional.
- **Unreliable years.** Years flagged `small_sample` (fewer than 30 turbines with known capacity: 1982, 1990–1995, 2000) swing a lot and shouldn't be read as trend points. 1982 has 879 turbines but only 4 with a known capacity.
- **Excluded turbines.** 1,125 turbines with an unknown project year are left out, as are turbines without a capacity.

<a id='q04'></a>
## Q04. What is the relationship between rotor diameter and rated capacity?

### q04a (a): Rotor diameter vs rated capacity (10 m bins and correlation)

**What the query does.** Groups turbines into 10 m rotor-diameter bins and reports the capacity statistics of each bin, together with the Pearson correlation coefficient r computed over all turbines that have both values (r = cov(x,y) / (sd(x) * sd(y)), computed with population aggregates).

**SQL concepts:** CTE, computed GROUP BY bins, aggregate-based Pearson correlation in SQL, CROSS JOIN

File: [`sql/analytics/q04a_rotor_diameter_vs_capacity.sql`](../sql/analytics/q04a_rotor_diameter_vs_capacity.sql)

```sql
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
```

**Result** (18 rows):

| rd_bin_start_m | rd_bin_end_m | turbines | avg_capacity_kw | min_capacity_kw | max_capacity_kw | kw_per_m_diameter | n_pairs | pearson_r |
|---|---|---|---|---|---|---|---|---|
| 10 | 20 | 304 | 76.2 | 50 | 120 | 4.54 | 72,198 | 0.8649 |
| 20 | 30 | 97 | 128.3 | 99 | 275 | 5.78 | 72,198 | 0.8649 |
| 30 | 40 | 40 | 412.5 | 225 | 500 | 11.41 | 72,198 | 0.8649 |
| 40 | 50 | 1943 | 664.7 | 450 | 1000 | 14.17 | 72,198 | 0.8649 |
| 50 | 60 | 616 | 840.7 | 750 | 1000 | 16.16 | 72,198 | 0.8649 |
| 60 | 70 | 1871 | 1,070.9 | 950 | 2000 | 17.27 | 72,198 | 0.8649 |
| 70 | 80 | 6761 | 1,501.9 | 1500 | 1650 | 19.6 | 72,198 | 0.8649 |
| 80 | 90 | 10,095 | 1,727.5 | 1500 | 2500 | 20.53 | 72,198 | 0.8649 |
| 90 | 100 | 8203 | 1,992.9 | 1500 | 3000 | 21.64 | 72,198 | 0.8649 |
| 100 | 110 | 11,892 | 2,008.5 | 1600 | 3000 | 19.59 | 72,198 | 0.8649 |
| 110 | 120 | 11,423 | 2,281.8 | 1620 | 4300 | 20.13 | 72,198 | 0.8649 |
| 120 | 130 | 13,402 | 2,697.1 | 2000 | 3450 | 21.46 | 72,198 | 0.8649 |
| 130 | 140 | 1669 | 3,719.1 | 3000 | 4500 | 27.57 | 72,198 | 0.8649 |
| 140 | 150 | 1603 | 4,137.5 | 2820 | 5000 | 28.76 | 72,198 | 0.8649 |
| 150 | 160 | 1755 | 4,479.8 | 3800 | 6100 | 29.62 | 72,198 | 0.8649 |
| 160 | 170 | 452 | 5,153.8 | 4500 | 6000 | 31.71 | 72,198 | 0.8649 |
| 200 | 210 | 38 | 11,000 | 11,000 | 11,000 | 55 | 72,198 | 0.8649 |
| 220 | 230 | 34 | 13,000 | 13,000 | 13,000 | 59.09 | 72,198 | 0.8649 |

### q04b (b): Distinct (rotor diameter, rated capacity) combinations

**What the query does.** Collapses the turbines into the distinct rotor-diameter / capacity combinations with how many turbines share each one, used for the bubble scatter plot (exact values, no sampling).

**SQL concepts:** GROUP BY two columns, COUNT, filtering NULLs

File: [`sql/analytics/q04b_rotor_capacity_pairs.sql`](../sql/analytics/q04b_rotor_capacity_pairs.sql)

```sql
SELECT
    rotor_diameter_m,
    rated_capacity_kw,
    COUNT(*) AS turbines
FROM turbine
WHERE rotor_diameter_m IS NOT NULL AND rated_capacity_kw IS NOT NULL
GROUP BY rotor_diameter_m, rated_capacity_kw
ORDER BY rotor_diameter_m, rated_capacity_kw
```

**Result** (273 rows):

_Showing the 15 rows with the highest `turbines` of 273; the full result is in the HTML report._

| rotor_diameter_m | rated_capacity_kw | turbines |
|---|---|---|
| 77 | 1500 | 6277 |
| 127 | 2820 | 5524 |
| 110 | 2000 | 3917 |
| 108 | 2300 | 1995 |
| 82 | 1650 | 1947 |
| 116 | 2300 | 1943 |
| 120 | 2200 | 1832 |
| 100 | 2000 | 1789 |
| 100 | 1790 | 1437 |
| 61.4 | 1000 | 1433 |
| 82.5 | 1500 | 1389 |
| 127 | 2800 | 1353 |
| 100 | 1700 | 1346 |
| 47 | 660 | 1338 |
| 116 | 2500 | 1242 |

**Chart:** [`reports/figures/q04.html`](figures/q04.html) (interactive Plotly)

### Interpretation

- **Strong correlation.** Over the 72,198 turbines with both values, the Pearson correlation between rotor diameter and rated capacity is **r = 0.865**.
- **Monotonic but not linear.** Average capacity rises in every 10 m bin, from 76 kW (10–20 m) to 2,697 kW (120–130 m), 4,480 kW (150–160 m) and 13,000 kW (220–230 m, offshore). Capacity per metre of diameter generally increases with size, from 4.5 kW/m in the smallest bin to 59 kW/m in the largest, with a small dip at 100–110 m. Theory predicts this because swept area grows with the square of the diameter.
- **Same diameter, very different ratings.** The 120–130 m bin ranges from 2,000 to 3,450 kW, and the 140–150 m bin from 2,820 to 5,000 kW. Rotor diameter alone doesn't determine capacity.
- **Most common designs.** The most frequent combinations are 77 m / 1,500 kW (6,277 turbines), 127 m / 2,820 kW (5,524) and 110 m / 2,000 kW (3,917).
- **Phase 5 implication.** A linear model on diameter alone will likely underfit the large-turbine end. Tree-based models or a non-linear term are worth testing.

<a id='q05'></a>
## Q05. How does turbine capacity vary across US states?

**What the query does.** Capacity statistics per state (via county -> state, so the state is never duplicated on the turbine row). States with fewer than 10 turbines with known capacity are excluded by HAVING. Offshore turbines in federal waters have no state and are therefore not part of this query.

**SQL concepts:** 4-table JOIN (turbine-county-state, turbine-project), GROUP BY, HAVING, conditional aggregation, subquery

File: [`sql/analytics/q05_capacity_by_state.sql`](../sql/analytics/q05_capacity_by_state.sql)

```sql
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
```

**Result** (41 rows):

| state_code | state_name | census_region | turbines | turbines_with_capacity | avg_capacity_kw | max_capacity_kw | total_capacity_mw | turbines_since_2015 | avg_online_year | pct_of_us_capacity |
|---|---|---|---|---|---|---|---|---|---|---|
| MS | Mississippi | South | 41 | 41 | 4,500 | 4500 | 184.5 | 41 | 2,024 | 0.12 |
| AR | Arkansas | South | 33 | 32 | 4,362.5 | 4500 | 139.6 | 31 | 2,024.3 | 0.09 |
| AZ | Arizona | West | 539 | 424 | 2,912.4 | 4500 | 1,234.9 | 351 | 2,019.1 | 0.78 |
| MD | Maryland | South | 90 | 89 | 2,700.6 | 6100 | 240.4 | 23 | 2,013.3 | 0.15 |
| NC | North Carolina | South | 152 | 149 | 2,664.4 | 4200 | 397 | 151 | 2,019.1 | 0.25 |
| ME | Maine | Northeast | 466 | 461 | 2,637.7 | 4200 | 1,216 | 231 | 2,014 | 0.77 |
| WY | Wyoming | West | 1661 | 1605 | 2,634.3 | 6100 | 4,228.1 | 867 | 2,015.2 | 2.68 |
| NH | New Hampshire | Northeast | 84 | 84 | 2,549.4 | 3200 | 214.2 | 14 | 2,012.3 | 0.14 |
| SD | South Dakota | Midwest | 1503 | 1490 | 2,427.6 | 4800 | 3,617.1 | 1,005 | 2,016.5 | 2.29 |
| OK | Oklahoma | South | 5624 | 5447 | 2,335.6 | 6000 | 12,722.2 | 3,560 | 2,015.5 | 8.06 |
| NE | Nebraska | Midwest | 1504 | 1467 | 2,329.8 | 5000 | 3,417.8 | 1,025 | 2,016.5 | 2.17 |
| NM | New Mexico | West | 2408 | 1862 | 2,321.3 | 4500 | 4,322.3 | 1,553 | 2,016.9 | 2.74 |
| NV | Nevada | West | 68 | 66 | 2,300 | 2300 | 151.8 | 0 | 2,012 | 0.1 |
| TX | Texas | South | 19,464 | 19,267 | 2,282.3 | 6000 | 43,973.1 | 12,196 | 2,015 | 27.86 |
| RI | Rhode Island | Northeast | 35 | 35 | 2,268.1 | 6000 | 79.4 | 26 | 2,015.5 | 0.05 |
| OH | Ohio | Midwest | 504 | 494 | 2,243.7 | 4200 | 1,108.4 | 254 | 2,015.1 | 0.7 |
| IL | Illinois | Midwest | 3827 | 3711 | 2,229.8 | 6000 | 8,274.9 | 1,642 | 2,014 | 5.24 |
| MO | Missouri | Midwest | 1107 | 1102 | 2,208 | 4200 | 2,433.2 | 852 | 2,016.9 | 1.54 |
| IN | Indiana | Midwest | 1652 | 1644 | 2,203.5 | 4800 | 3,622.5 | 614 | 2,013.4 | 2.3 |
| KS | Kansas | Midwest | 4415 | 4410 | 2,198.8 | 4800 | 9,696.6 | 2,684 | 2,015.3 | 6.14 |
| MI | Michigan | Midwest | 1713 | 1704 | 2,190.1 | 6000 | 3,731.9 | 831 | 2,016 | 2.36 |
| NY | New York | Northeast | 1419 | 1310 | 2,089.5 | 5500 | 2,737.3 | 321 | 2,011.4 | 1.73 |
| MT | Montana | West | 1031 | 1024 | 2,088.3 | 2820 | 2,138.4 | 572 | 2,016.3 | 1.35 |
| PR | Puerto Rico | Territory | 63 | 62 | 2,073 | 2300 | 128.5 | 13 | 2,014.6 | 0.08 |
| ND | North Dakota | Midwest | 2170 | 2162 | 2,070.2 | 4800 | 4,475.7 | 1,113 | 2,013.5 | 2.84 |
| IA | Iowa | Midwest | 6462 | 6372 | 2,068.4 | 4800 | 13,180.2 | 3,355 | 2,013.6 | 8.35 |
| WV | West Virginia | South | 487 | 419 | 2,052.5 | 5000 | 860 | 92 | 2,010.5 | 0.54 |
| VT | Vermont | Northeast | 73 | 73 | 2,049.3 | 3000 | 149.6 | 15 | 2,010.2 | 0.09 |
| PA | Pennsylvania | Northeast | 814 | 766 | 2,019.3 | 6000 | 1,546.8 | 54 | 2,009.9 | 0.98 |
| OR | Oregon | West | 2187 | 2183 | 1,968.2 | 5000 | 4,296.6 | 349 | 2,009.7 | 2.72 |
| ID | Idaho | West | 588 | 588 | 1,925.7 | 3400 | 1,132.3 | 47 | 2,011.5 | 0.72 |
| UT | Utah | West | 208 | 205 | 1,905.7 | 2500 | 390.7 | 29 | 2,010.5 | 0.25 |
| WA | Washington | West | 1825 | 1822 | 1,863.6 | 3600 | 3,395.5 | 96 | 2,008.1 | 2.15 |
| HI | Hawaii | West | 128 | 127 | 1,861.9 | 3450 | 236.5 | 13 | 2,010.4 | 0.15 |
| CO | Colorado | West | 2904 | 2898 | 1,858.2 | 4300 | 5,385 | 1,269 | 2,013.3 | 3.41 |
| CA | California | West | 4903 | 3343 | 1,801.6 | 4500 | 6,022.6 | 483 | 2,000.7 | 3.82 |
| TN | Tennessee | South | 15 | 15 | 1,800 | 1800 | 27 | 0 | 2,004 | 0.02 |
| MN | Minnesota | Midwest | 2726 | 2717 | 1,774.6 | 3600 | 4,821.6 | 884 | 2,011.1 | 3.05 |
| WI | Wisconsin | Midwest | 480 | 478 | 1,731.7 | 3400 | 827.8 | 78 | 2,010 | 0.52 |
| MA | Massachusetts | Northeast | 90 | 90 | 1,365.2 | 2500 | 122.9 | 9 | 2,011.4 | 0.08 |
| AK | Alaska | West | 144 | 122 | 557 | 2050 | 68 | 11 | 2,009.3 | 0.04 |

**Chart:** [`reports/figures/q05.html`](figures/q05.html) (interactive Plotly)

### Interpretation

- **Coverage.** 41 states and territories have at least 10 turbines with known capacity (the HAVING threshold).
- **Highest averages come from tiny, recent fleets.** **Mississippi** (4,500 kW, 41 turbines) and **Arkansas** (4,363 kW, 32 turbines) have the highest averages. Both are very small fleets with a mean online year of about 2024.
- **Lowest averages come from old fleets.** The lowest are **Alaska** (557 kW, mean online year 2009.3) and **Massachusetts** (1,365 kW). **California** (1,802 kW) has a mean online year of 2000.7, the oldest of any large fleet.
- **The pattern.** State averages largely follow how recently each state's turbines were installed. Like manufacturer, state is confounded with installation year.
- **Largest fleets.** **Texas** has 19,464 turbines and 27.9% of US capacity, with an average of 2,282 kW, close to the national mean. **Iowa** (8.4%) and **Oklahoma** (8.1%) come next.
- **Excluded turbines.** The 74 federal-water offshore turbines and the 19 records with an unrecognized state have no state, so they're not in this query.

<a id='q06'></a>
## Q06. What is the average capacity of offshore versus onshore turbines?

**What the query does.** Compares the two groups on capacity, rotor diameter, hub height, installation year and number of projects. Missing capacities are excluded from averages and counted separately.

**SQL concepts:** JOIN, GROUP BY on a derived label, COUNT DISTINCT, multiple aggregates

File: [`sql/analytics/q06_offshore_vs_onshore.sql`](../sql/analytics/q06_offshore_vs_onshore.sql)

```sql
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
```

**Result** (2 rows):

| location_type | turbines | turbines_with_capacity | projects | avg_capacity_kw | min_capacity_kw | max_capacity_kw | avg_rotor_diameter_m | avg_hub_height_m | first_year | last_year |
|---|---|---|---|---|---|---|---|---|---|---|
| Offshore | 79 | 79 | 5 | 11,417.7 | 6000 | 13,000 | 204.3 | 132.5 | 2016 | 2025 |
| Onshore | 75,648 | 72,366 | 1962 | 2,168.6 | 50 | 6100 | 102.1 | 83.9 | 1982 | 2025 |

**Chart:** [`reports/figures/q06.html`](figures/q06.html) (interactive Plotly)

### Interpretation

- **Offshore turbines are about five times larger.** The 79 offshore turbines average **11,418 kW** (6,000–13,000 kW), against **2,169 kW** for the 72,366 onshore turbines with known capacity. Offshore rotors average 204.3 m vs 102.1 m, and hubs 132.5 m vs 83.9 m.
- **Small, recent offshore sample.** The offshore group is only 5 projects built between 2016 and 2025, all with known capacity. The comparison is between a handful of recent offshore projects and the whole onshore history since 1982, so it's not a like-for-like comparison by installation year.
- **For modelling.** The offshore flag isolates a very small group of very large turbines. It can matter for prediction even though it affects only 0.1% of rows.

<a id='q07'></a>
## Q07. Which projects contain the largest number of turbines?

**What the query does.** Top 15 projects by turbine rows present in the database, compared with the turbine count the source reports for the project (p_tnum). Placeholder groups named "unknown ..." are excluded because they are area groupings, not real projects. The dominant turbine model and the states spanned are found with correlated subqueries.

**SQL concepts:** VIEW (v_project_summary), JOIN, correlated subqueries, GROUP_CONCAT, filtering, ORDER BY + LIMIT

File: [`sql/analytics/q07_largest_projects.sql`](../sql/analytics/q07_largest_projects.sql)

```sql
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
```

**Result** (15 rows):

| project_id | project_name | online_year | turbine_rows | reported_turbine_count | row_count_status | avg_turbine_capacity_kw | project_capacity_mw | states | most_common_model |
|---|---|---|---|---|---|---|---|---|---|
| 1667 | Western Spirit | 2021 | 377 | 377 | match | 2,800 | 1,055.6 | NM | GE Wind GE2.8-127 |
| 1573 | Traverse Wind | 2022 | 297 | 356 | fewer_rows | 2,800 | 996.4 | OK | GE Wind GE2.8-127 |
| 1005 | Mojave 16, 17 & 18 (Desertwind III PPC Trust) | 1989 | 276 | 297 | fewer_rows | NULL | 84.75 | CA | NULL |
| 275 | Cedar Creek | 2007 | 274 | 274 | match | 1,096.7 | 300.5 | CO | Mitsubishi MWT62/1.0 |
| 1482 | Stateline Wind Project | 2001 | 268 | 454 | fewer_rows | 660 | 176.88 | OR, WA | Vestas V47-0.66 |
| 505 | Flat Ridge 2 | 2012 | 261 | 294 | fewer_rows | 1,600 | 470.4 | KS | GE Wind GE1.6-100 |
| 1333 | Sagamore Wind | 2020 | 240 | 240 | match | 2,178.3 | 522.8 | NM | Vestas V120-2.2 |
| 628 | Hale Wind | 2019 | 239 | 239 | match | 2,000 | 478 | TX | Vestas V116-2.0 |
| 663 | High Banks Wind Project | 2023 | 233 | 233 | match | 2,761.5 | 643.44 | KS | GE Wind GE2.8-127 |
| 308 | Cheyenne Ridge | 2020 | 228 | 228 | match | 2,177.2 | 496.4 | CO | Vestas V120-2.2 |
| 791 | King Mtn. Wind Ranch | 2001 | 213 | 214 | fewer_rows | 1,300 | 278.2 | TX | Siemens Gamesa Renewable Energy SG-1.3-65 |
| 673 | Highland I | 2015 | 211 | 211 | match | 2,346 | 495.01 | IA | Siemens SWT-2.346-108 |
| 254 | Capricorn Ridge | 2017 | 209 | 207 | more_rows | 1,748.8 | 361.7 | TX | GE Wind GE1.5-91 |
| 1313 | Roscoe | 2008 | 209 | 209 | match | 1,000 | 209 | TX | Mitsubishi MWT62/1.0 |
| 1539 | Tehachapi Windplant II | 1997 | 202 | 224 | fewer_rows | 660 | 22.16 | CA | Vestas V47 |

**Chart:** [`reports/figures/q07.html`](figures/q07.html) (interactive Plotly)

### Interpretation

- **Largest named projects.** **Western Spirit** (NM, 2021, 377 turbines of GE2.8-127) is the largest, followed by **Traverse Wind** (OK, 2022, 297 rows) and **Mojave 16, 17 & 18** (CA, 1989, 276 rows).
- **Reported vs present.** 8 of the top 15 have exactly the reported number of turbines.
  - 6 have fewer rows than reported. Traverse Wind has 297 of 356, and Stateline has 268 of 454, because Stateline is listed as separate phases.
  - Capricorn Ridge has 2 more rows than reported (209 vs 207).
- **Mojave has no capacity data.** It has no known capacity and no model for any of its 276 turbines. That's an example of the missing-capacity records that `v_ml_training_set` excludes.
- **Project capacity isn't always consistent with turbine capacity.** Tehachapi Windplant II reports 22.165 MW for 224 turbines whose rated capacity is 660 kW each, which would be about 148 MW. Project capacity isn't reliably equal to turbines × turbine capacity, which is one more reason it isn't used as a predictor.
- **Project sizes.** Recent large projects (2019–2023) use 2.0–2.8 MW turbines. The large 2001–2008 projects use 0.66–1.3 MW turbines.

<a id='q08'></a>
## Q08. What is the distribution of turbine capacities?

### q08a (a): Distribution of turbine rated capacities (500 kW bins)

**What the query does.** Histogram of rated capacity in 500 kW bins with the share and cumulative share of turbines. Only turbines with a known capacity are counted (the -9999 placeholders are NULL and filtered out).

**SQL concepts:** CTE with computed bins, GROUP BY, window functions SUM() OVER () for percentages and running cumulative share

File: [`sql/analytics/q08a_capacity_distribution.sql`](../sql/analytics/q08a_capacity_distribution.sql)

```sql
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
```

**Result** (15 rows):

| bin_start_kw | bin_end_kw | turbines | pct_turbines | cumulative_pct |
|---|---|---|---|---|
| 0 | 500 | 648 | 0.89 | 0.89 |
| 500 | 1000 | 2516 | 3.47 | 4.37 |
| 1000 | 1500 | 1900 | 2.62 | 6.99 |
| 1500 | 2000 | 24,329 | 33.58 | 40.57 |
| 2000 | 2500 | 21,837 | 30.14 | 70.72 |
| 2500 | 3000 | 12,574 | 17.36 | 88.07 |
| 3000 | 3500 | 4049 | 5.59 | 93.66 |
| 3500 | 4000 | 1050 | 1.45 | 95.11 |
| 4000 | 4500 | 1370 | 1.89 | 97 |
| 4500 | 5000 | 1516 | 2.09 | 99.09 |
| 5000 | 5500 | 221 | 0.31 | 99.4 |
| 5500 | 6000 | 80 | 0.11 | 99.51 |
| 6000 | 6500 | 283 | 0.39 | 99.9 |
| 11,000 | 11,500 | 38 | 0.05 | 99.95 |
| 13,000 | 13,500 | 34 | 0.05 | 100 |

### q08b (b): Summary statistics of rated capacity

**What the query does.** Exact quartiles (nearest-rank method) computed in SQL, plus mean, standard deviation, the most common capacity and how many turbines have no capacity in the source.

**SQL concepts:** CTE, ROW_NUMBER() and COUNT() OVER () for exact quartiles, conditional aggregation, scalar subqueries

File: [`sql/analytics/q08b_capacity_summary_statistics.sql`](../sql/analytics/q08b_capacity_summary_statistics.sql)

```sql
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
```

**Result** (1 rows):

| turbines_total | turbines_with_capacity | turbines_missing_capacity | min_kw | q1_kw | median_kw | q3_kw | max_kw | mean_kw | sd_kw | mode_kw | mode_turbines | distinct_capacity_values |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 75,727 | 72,445 | 3282 | 50 | 1600 | 2000 | 2520 | 13,000 | 2,178.7 | 897.2 | 1500 | 10,104 | 108 |

**Chart:** [`reports/figures/q08.html`](figures/q08.html) (interactive Plotly)

### Interpretation

- **Summary.** Of 75,727 turbines, 72,445 have a known capacity and 3,282 (4.3%) don't. Among those with a value:
  - mean 2,178.7 kW, standard deviation 897.2 kW
  - median 2,000 kW, quartiles 1,600 / 2,520 kW
  - range 50–13,000 kW
- **Concentrated, not continuous.** There are only 108 distinct rated capacities. The most common is 1,500 kW (10,104 turbines, 14% of those with a value). 63.7% of turbines fall between 1,500 and 2,500 kW, and 88.1% are below 3,000 kW.
- **Long, sparse right tail.** 170 turbines (0.23%) are rated above 6,000 kW. 72 of them are offshore (11,000 and 13,000 kW), and the other 98 are onshore 6,100 kW turbines.
- **Phase 5 implication.** The target is lumpy (a few very common standard ratings) and right-skewed. RMSE will be sensitive to the few very large turbines, so MAE should be reported alongside it, and errors should be looked at by capacity range.
