"""Reproducible tests for the SQL analytics module.

Every query in sql/analytics/ is executed against MySQL and its output is
verified two ways:
  * structural checks (runs, non-empty, metadata present, no -9999 leaks,
    internal consistency such as percentages summing to 100), and
  * an INDEPENDENT recomputation from the raw CSV with pandas (not from the
    database), applying the documented missing-value rules (-9999 / "missing").

Usage:  python scripts/test_analytics.py      -> exit code 0 if all pass,
        writes reports/analytics_tests.md
"""
import math

import numpy as np
import pandas as pd

import _bootstrap  # noqa: F401
from wtdb.analytics import load_queries, run_all
from wtdb.config import DEFAULT_CSV, REPORTS_DIR

results: list[tuple[str, str, bool, str]] = []


def check(qid, name, ok, detail=""):
    results.append((qid, name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {qid} {name} {('- ' + detail) if detail else ''}")


def close(a, b, tol):
    return (a is None and b is None) or (a is not None and b is not None and abs(float(a) - float(b)) <= tol)


def load_csv() -> pd.DataFrame:
    df = pd.read_csv(DEFAULT_CSV, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    df = df.replace({"-9999": np.nan, "-9999.0": np.nan, "missing": np.nan, "": np.nan})
    for c in ["t_cap", "t_rd", "t_hh", "p_year", "p_tnum", "p_cap", "t_offshore"]:
        df[c] = pd.to_numeric(df[c])
    df["state"] = df.t_state.where(~df.t_state.isin(["NA", "missi"]))
    return df


def main():
    csv = load_csv()
    cap = csv.dropna(subset=["t_cap"])

    # ---------------------------------------------------------- structural
    queries = load_queries()
    for q in queries:
        missing = [k for k in ("id", "title", "question", "chart", "purpose", "concepts") if k not in q.meta]
        check(q.qid + q.part, f"{q.path.name}: metadata complete", not missing, f"missing {missing}" if missing else "")
    res = run_all()
    for qid, r in res.items():
        for q, df in r.parts:
            check(qid + q.part, "executes and returns rows", len(df) > 0, f"{len(df)} rows x {df.shape[1]} cols")
            num = df.select_dtypes("number")
            leak = int((num <= -9999).sum().sum()) if not num.empty else 0
            check(qid + q.part, "no -9999 placeholder values in result", leak == 0)
    corpus = " ".join(q.sql.upper() for q in queries)
    for kw in ("JOIN", "GROUP BY", "HAVING", "OVER (", "WITH ", "(SELECT", "LIMIT", "WHERE"):
        check("all", f"query set uses {kw.strip()}", kw in corpus)
    check("all", "8 questions answered", sorted(res) == [f"q0{i}" for i in range(1, 9)], ", ".join(sorted(res)))

    # ---------------------------------------------------------- q01
    q1 = res["q01"].frame().set_index("manufacturer_name")
    g = csv.dropna(subset=["t_manu"]).groupby("t_manu")
    exp = pd.DataFrame({"turbines": g.size(), "with": g.t_cap.count(), "avg": g.t_cap.mean(),
                        "min": g.t_cap.min(), "max": g.t_cap.max()})
    check("q01", "same manufacturer set as CSV", set(q1.index) == set(exp.index), f"{len(q1)} manufacturers")
    bad = [m for m in exp.index if m in q1.index and not (
        q1.at[m, "turbines"] == exp.at[m, "turbines"] and q1.at[m, "turbines_with_capacity"] == exp.at[m, "with"]
        and close(q1.at[m, "avg_capacity_kw"], exp.at[m, "avg"], 0.051)
        and close(q1.at[m, "min_capacity_kw"], exp.at[m, "min"], 0) and close(q1.at[m, "max_capacity_kw"], exp.at[m, "max"], 0))]
    check("q01", "counts, avg, min, max match CSV recomputation", not bad, f"mismatches: {bad[:5]}")
    check("q01", "pct_of_all_turbines uses all turbines with capacity as denominator",
          close(q1.pct_of_all_turbines.sum(), 100 * exp["with"].sum() / len(cap), 0.3),
          f"sum {q1.pct_of_all_turbines.sum():.2f}% (turbines with unknown manufacturer make up the rest)")

    # ---------------------------------------------------------- q02
    q2 = res["q02"].frame()
    keep = exp[exp["with"] >= 100].sort_values("avg", ascending=False)
    check("q02", "HAVING >= 100 keeps the same manufacturers", set(q2.manufacturer_name) == set(keep.index),
          f"{len(q2)} manufacturers")
    check("q02", "ranking order matches CSV", list(q2.manufacturer_name) == list(keep.index))
    nat = cap.t_cap.mean()
    check("q02", "diff_from_national_avg = avg - national mean",
          all(close(r.diff_from_national_avg_kw, r.avg_capacity_kw - nat, 0.11) for r in q2.itertuples()),
          f"national mean {nat:.1f} kW")

    # ---------------------------------------------------------- q03
    q3 = res["q03"].frame().set_index("online_year")
    gy = csv.dropna(subset=["p_year"]).groupby("p_year")
    ey = pd.DataFrame({"turbines": gy.size(), "with": gy.t_cap.count(), "avg": gy.t_cap.mean()})
    ey = ey[ey["with"] > 0]
    check("q03", "same years as CSV", list(q3.index) == [int(y) for y in ey.index], f"{len(q3)} years")
    bad = [y for y in ey.index if not (q3.at[int(y), "turbines"] == ey.at[y, "turbines"]
                                       and close(q3.at[int(y), "avg_capacity_kw"], ey.at[y, "avg"], 0.051))]
    check("q03", "per-year counts and averages match CSV", not bad, f"mismatches: {bad[:5]}")
    lag_ok = all(close(q3.change_vs_prev_year_kw.iloc[i], q3.avg_capacity_kw.iloc[i] - q3.avg_capacity_kw.iloc[i - 1], 0.051)
                 for i in range(1, len(q3)))
    check("q03", "LAG() year-over-year change consistent", lag_ok and pd.isna(q3.change_vs_prev_year_kw.iloc[0]))
    check("q03", "turbines with unknown project year excluded",
          q3.turbines.sum() == ey.turbines.sum() == csv.p_year.notna().sum() - (gy.t_cap.count() == 0).mul(gy.size()).sum(),
          f"{int(csv.p_year.isna().sum()):,} unknown-year rows not in any year")

    # ---------------------------------------------------------- q04
    q4a, q4b = res["q04"].frame("a"), res["q04"].frame("b")
    both = csv.dropna(subset=["t_rd", "t_cap"])
    r = np.corrcoef(both.t_rd, both.t_cap)[0, 1]
    check("q04", "Pearson r computed in SQL equals numpy corrcoef", close(q4a.pearson_r.iloc[0], r, 0.0001),
          f"SQL {q4a.pearson_r.iloc[0]:.4f} vs numpy {r:.4f}, n={len(both):,}")
    check("q04", "bins cover every turbine with both values", q4a.turbines.sum() == len(both) == q4a.n_pairs.iloc[0])
    eb = both.groupby((both.t_rd // 10) * 10).t_cap.agg(["size", "mean"])
    bad = [b for b in eb.index if not ((q4a.rd_bin_start_m == b).any()
           and close(q4a.loc[q4a.rd_bin_start_m == b, "avg_capacity_kw"].iloc[0], eb.at[b, "mean"], 0.051))]
    check("q04", "per-bin averages match CSV", not bad, f"{len(eb)} bins")
    check("q04", "distinct pairs sum to all turbines", q4b.turbines.sum() == len(both)
          and len(q4b) == both.groupby(["t_rd", "t_cap"]).ngroups, f"{len(q4b)} distinct pairs")

    # ---------------------------------------------------------- q05
    q5 = res["q05"].frame().set_index("state_code")
    gs = csv.dropna(subset=["state"]).groupby("state")
    es = pd.DataFrame({"turbines": gs.size(), "with": gs.t_cap.count(), "avg": gs.t_cap.mean()})
    es = es[es["with"] >= 10]
    check("q05", "HAVING >= 10 keeps the same states", set(q5.index) == set(es.index), f"{len(q5)} states")
    bad = [s for s in es.index if s in q5.index and not (
        q5.at[s, "turbines"] == es.at[s, "turbines"] and close(q5.at[s, "avg_capacity_kw"], es.at[s, "avg"], 0.051))]
    check("q05", "per-state counts and averages match CSV", not bad, f"mismatches: {bad[:5]}")
    check("q05", "results ordered by avg capacity desc", q5.avg_capacity_kw.is_monotonic_decreasing)

    # ---------------------------------------------------------- q06
    q6 = res["q06"].frame().set_index("location_type")
    for label, flag in (("Offshore", 1), ("Onshore", 0)):
        sub = csv[csv.t_offshore == flag]
        check("q06", f"{label}: count / avg / max match CSV",
              q6.at[label, "turbines"] == len(sub) and close(q6.at[label, "avg_capacity_kw"], sub.t_cap.mean(), 0.051)
              and q6.at[label, "max_capacity_kw"] == sub.t_cap.max(),
              f"n={len(sub):,}, avg={sub.t_cap.mean():.1f}")
    check("q06", "groups partition all turbines", q6.turbines.sum() == len(csv))

    # ---------------------------------------------------------- q07
    q7 = res["q07"].frame()
    named = csv[~csv.p_name.str.startswith("unknown")]
    gp = (named.fillna({"p_year": -1, "p_cap": -1}).groupby(["p_name", "p_year", "p_tnum", "p_cap"]).size()
          .sort_values(ascending=False))
    check("q07", "top-15 turbine counts match CSV grouping", list(q7.turbine_rows) == list(gp.head(15).values),
          f"largest: {q7.project_name.iloc[0]} ({q7.turbine_rows.iloc[0]})")
    check("q07", "no 'unknown …' placeholder projects", not q7.project_name.str.startswith("unknown").any())
    check("q07", "row_count_status consistent with counts",
          all((r.row_count_status == "match") == (r.turbine_rows == r.reported_turbine_count) for r in q7.itertuples()))

    # ---------------------------------------------------------- q08
    q8a, q8b = res["q08"].frame("a"), res["q08"].frame("b").iloc[0]
    eh = cap.groupby((cap.t_cap // 500) * 500).size()
    check("q08", "histogram bin counts match CSV", dict(zip(q8a.bin_start_kw, q8a.turbines)) == {int(k): int(v) for k, v in eh.items()})
    check("q08", "percentages sum to 100 and cumulative ends at 100",
          close(q8a.pct_turbines.sum(), 100, 0.1) and close(q8a.cumulative_pct.iloc[-1], 100, 0))
    s = np.sort(cap.t_cap.values)
    n = len(s)
    nearest = {p: s[math.ceil(p * n) - 1] for p in (0.25, 0.5, 0.75)}
    check("q08", "quartiles (nearest rank) match CSV",
          (q8b.q1_kw, q8b.median_kw, q8b.q3_kw) == (nearest[0.25], nearest[0.5], nearest[0.75]),
          f"Q1={q8b.q1_kw}, median={q8b.median_kw}, Q3={q8b.q3_kw}")
    mode = cap.t_cap.value_counts()
    check("q08", "mean, sd, mode and missing count match CSV",
          close(q8b.mean_kw, cap.t_cap.mean(), 0.051) and close(q8b.sd_kw, cap.t_cap.std(), 0.051)
          and q8b.mode_kw == mode.index[0] and q8b.mode_turbines == mode.iloc[0]
          and q8b.turbines_missing_capacity == csv.t_cap.isna().sum() and q8b.turbines_total == len(csv),
          f"mean={q8b.mean_kw}, mode={q8b.mode_kw} ({q8b.mode_turbines:,}), missing={q8b.turbines_missing_capacity:,}")

    passed = sum(ok for *_, ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    REPORTS_DIR.mkdir(exist_ok=True)
    lines = ["# SQL Analytics Tests", "",
             "_Generated by `scripts/test_analytics.py`: every query executed on MySQL and checked against an "
             "independent pandas recomputation from `data/raw/uswtdb.csv`._", "",
             "| Query | Check | Result | Detail |", "|---|---|---|---|"]
    lines += [f"| {q} | {n} | {'PASS' if ok else '**FAIL**'} | {d.replace('|', '/')} |" for q, n, ok, d in results]
    lines += ["", f"**{passed}/{len(results)} checks passed.**", ""]
    (REPORTS_DIR / "analytics_tests.md").write_text("\n".join(lines), encoding="utf-8")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
