# Phase 4 interpretations

These notes go with the query results in `reports/phase4_analytics_report.md`. Every number comes from the query output for the database loaded from `data/raw/uswtdb.csv` (SHA-256 `e500025c…`). The data is observational, so the findings describe **associations**, not causes. `scripts/run_analytics.py` merges each `## qNN` section into the report under the matching question.

## q01
- **Fleet concentration.** 62 manufacturers appear in the data. **GE Wind** (34,477 turbines, 47.6% of turbines with a known capacity) and **Vestas** (18,082, 25.0%) account for almost three quarters of the fleet. Siemens, Gamesa and Siemens Gamesa Renewable Energy follow, at 3.9–6.5% each.
- **Where missing capacities are.** Only one turbine with a known manufacturer is missing its capacity (Northern Power Systems). The 3,282 missing capacities are almost entirely turbines with no manufacturer reported. So the manufacturer averages are essentially complete, and the turbines of unknown make (about 4.3% of the fleet) are not in this table.
- **Large manufacturers vary widely.** GE Wind ranges from 1,500 to 13,000 kW. Its 13,000 kW maximum is the offshore Vineyard Wind turbines (see q06).
- **Small manufacturers.** Many have only a few turbines and a standard deviation of 0, meaning they built a single turbine type. Their averages describe one model rather than a manufacturer-wide trend, which is why q02 applies a minimum sample size.

## q02
- **Ranking.** Of the 18 manufacturers with at least 100 turbines of known capacity, the highest averages are **Nordex** (3,547 kW, +1,369 kW above the all-turbine mean of 2,178.7 kW), **GE Vernova** (3,404 kW) and **Siemens Gamesa Renewable Energy** (2,978 kW).
- **Installation years line up with the ranking.** The bottom of the ranking (Micon 126 kW, Nordtank 81 kW, Enron 750 kW, Bonus 773 kW) is made up of manufacturers whose installations end by 1999–2015 and begin in the 1980s and 1990s. Clipper, REpower and Suzlon stopped appearing after 2012.
- **What this means.** Manufacturer identity is strongly entangled with installation era. A high average may mostly reflect *when* a manufacturer sold turbines in the US, not a design advantage. The installation-year range is reported alongside each manufacturer for this reason, and it matters for interpreting the manufacturer feature in Phase 5.
- **Rebrands are separate rows.** Rebrands are not merged (Phase 2 decision). GE Wind (2,060 kW) and GE Vernova (3,404 kW) appear separately, and GE Vernova's turbines are from a later period (mean online year 2024.0, against 2014.6 for GE Wind).

## q03
- **Overall trend.** Average rated capacity rose from about 65–186 kW in the mid-1980s to 906.8 kW in 2001, 1,741 kW in 2009, 2,761 kW in 2020 and 3,574 kW in 2024. The 3-year moving average increases in every year after 2014.
- **Rotor and hub grew too.** Average rotor diameter rose from 55.2 m (2001) to 137.4 m (2024), and average hub height from 58.5 m to 106.0 m. Design size and capacity grew together over time.
- **2025.** 4,693 kW (+1,119 kW over 2024) is the largest single-year jump. 60 of the 79 offshore turbines (11–13 MW, see q06) came online in 2025. Without them, the 2025 onshore average is 4,181 kW, still the highest of any year. The file may not contain every 2025 installation yet, so 2025 should be read as provisional.
- **Unreliable years.** Years flagged `small_sample` (fewer than 30 turbines with known capacity: 1982, 1990–1995, 2000) swing a lot and shouldn't be read as trend points. 1982 has 879 turbines but only 4 with a known capacity.
- **Excluded turbines.** 1,125 turbines with an unknown project year are left out, as are turbines without a capacity.

## q04
- **Strong correlation.** Over the 72,198 turbines with both values, the Pearson correlation between rotor diameter and rated capacity is **r = 0.865**.
- **Monotonic but not linear.** Average capacity rises in every 10 m bin, from 76 kW (10–20 m) to 2,697 kW (120–130 m), 4,480 kW (150–160 m) and 13,000 kW (220–230 m, offshore). Capacity per metre of diameter generally increases with size, from 4.5 kW/m in the smallest bin to 59 kW/m in the largest, with a small dip at 100–110 m. Theory predicts this because swept area grows with the square of the diameter.
- **Same diameter, very different ratings.** The 120–130 m bin ranges from 2,000 to 3,450 kW, and the 140–150 m bin from 2,820 to 5,000 kW. Rotor diameter alone doesn't determine capacity.
- **Most common designs.** The most frequent combinations are 77 m / 1,500 kW (6,277 turbines), 127 m / 2,820 kW (5,524) and 110 m / 2,000 kW (3,917).
- **Phase 5 implication.** A linear model on diameter alone will likely underfit the large-turbine end. Tree-based models or a non-linear term are worth testing.

## q05
- **Coverage.** 41 states and territories have at least 10 turbines with known capacity (the HAVING threshold).
- **Highest averages come from tiny, recent fleets.** **Mississippi** (4,500 kW, 41 turbines) and **Arkansas** (4,363 kW, 32 turbines) have the highest averages. Both are very small fleets with a mean online year of about 2024.
- **Lowest averages come from old fleets.** The lowest are **Alaska** (557 kW, mean online year 2009.3) and **Massachusetts** (1,365 kW). **California** (1,802 kW) has a mean online year of 2000.7, the oldest of any large fleet.
- **The pattern.** State averages largely follow how recently each state's turbines were installed. Like manufacturer, state is confounded with installation year.
- **Largest fleets.** **Texas** has 19,464 turbines and 27.9% of US capacity, with an average of 2,282 kW, close to the national mean. **Iowa** (8.4%) and **Oklahoma** (8.1%) come next.
- **Excluded turbines.** The 74 federal-water offshore turbines and the 19 records with an unrecognized state have no state, so they're not in this query.

## q06
- **Offshore turbines are about five times larger.** The 79 offshore turbines average **11,418 kW** (6,000–13,000 kW), against **2,169 kW** for the 72,366 onshore turbines with known capacity. Offshore rotors average 204.3 m vs 102.1 m, and hubs 132.5 m vs 83.9 m.
- **Small, recent offshore sample.** The offshore group is only 5 projects built between 2016 and 2025, all with known capacity. The comparison is between a handful of recent offshore projects and the whole onshore history since 1982, so it's not a like-for-like comparison by installation year.
- **For modelling.** The offshore flag isolates a very small group of very large turbines. It can matter for prediction even though it affects only 0.1% of rows.

## q07
- **Largest named projects.** **Western Spirit** (NM, 2021, 377 turbines of GE2.8-127) is the largest, followed by **Traverse Wind** (OK, 2022, 297 rows) and **Mojave 16, 17 & 18** (CA, 1989, 276 rows).
- **Reported vs present.** 8 of the top 15 have exactly the reported number of turbines.
  - 6 have fewer rows than reported. Traverse Wind has 297 of 356, and Stateline has 268 of 454, because Stateline is listed as separate phases.
  - Capricorn Ridge has 2 more rows than reported (209 vs 207).
- **Mojave has no capacity data.** It has no known capacity and no model for any of its 276 turbines. That's an example of the missing-capacity records that `v_ml_training_set` excludes.
- **Project capacity isn't always consistent with turbine capacity.** Tehachapi Windplant II reports 22.165 MW for 224 turbines whose rated capacity is 660 kW each, which would be about 148 MW. Project capacity isn't reliably equal to turbines × turbine capacity, which is one more reason it isn't used as a predictor.
- **Project sizes.** Recent large projects (2019–2023) use 2.0–2.8 MW turbines. The large 2001–2008 projects use 0.66–1.3 MW turbines.

## q08
- **Summary.** Of 75,727 turbines, 72,445 have a known capacity and 3,282 (4.3%) don't. Among those with a value:
  - mean 2,178.7 kW, standard deviation 897.2 kW
  - median 2,000 kW, quartiles 1,600 / 2,520 kW
  - range 50–13,000 kW
- **Concentrated, not continuous.** There are only 108 distinct rated capacities. The most common is 1,500 kW (10,104 turbines, 14% of those with a value). 63.7% of turbines fall between 1,500 and 2,500 kW, and 88.1% are below 3,000 kW.
- **Long, sparse right tail.** 170 turbines (0.23%) are rated above 6,000 kW. 72 of them are offshore (11,000 and 13,000 kW), and the other 98 are onshore 6,100 kW turbines.
- **Phase 5 implication.** The target is lumpy (a few very common standard ratings) and right-skewed. RMSE will be sensitive to the few very large turbines, so MAE should be reported alongside it, and errors should be looked at by capacity range.
