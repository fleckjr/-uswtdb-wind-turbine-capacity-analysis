"""Phase 1 dataset profiling for the USWTDB CSV.

Reproduces the findings in docs/phase1_findings.md: placeholder counts,
value ranges, candidate keys and functional-dependency checks.

Usage:  python scripts/profile_dataset.py [path/to/uswtdb.csv]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CSV = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data/raw/uswtdb.csv"
PLACEHOLDERS = ["-9999", "-9999.0", "missing"]


def load() -> pd.DataFrame:
    # keep_default_na=False so the literal state code "NA" is not silently turned into NaN
    df = pd.read_csv(CSV, encoding="utf-8-sig", na_values=PLACEHOLDERS, keep_default_na=False)
    return df.replace("", np.nan)


def fd_violations(df, lhs, rhs):
    """Number of LHS groups that map to more than one RHS value (0 => FD holds)."""
    g = df.dropna(subset=lhs).groupby(lhs)[rhs].nunique(dropna=False)
    return len(g), int((g > 1).sum())


def main():
    df = load()
    print(f"Shape: {df.shape}\n")

    print("== Missing values after placeholder handling (-9999, 'missing', empty)")
    na = df.isna().sum()
    print(na[na > 0].to_string(), "\n")

    print("== Numeric ranges")
    for c in ["t_cap", "t_hh", "t_rd", "t_rsa", "t_ttlh", "p_cap", "p_tnum", "p_year"]:
        s = df[c]
        print(f"{c:8s} min={s.min():>9} median={s.median():>9} max={s.max():>9} non-positive={(s <= 0).sum()}")

    print("\n== Candidate keys")
    print("case_id unique:", df.case_id.is_unique)
    print("faa_ors duplicates (non-null):", int(df.faa_ors.dropna().duplicated().sum()))
    print("duplicate coordinates:", int(df.duplicated(["xlong", "ylat"]).sum()))

    print("\n== Functional dependencies  (groups, violating groups)")
    checks = [
        (["p_name"], "p_year"), (["p_name"], "t_state"), (["p_name"], "eia_id"),
        (["eia_id"], "p_name"),
        (["t_model"], "t_manu"), (["t_manu", "t_model"], "t_cap"), (["t_manu", "t_model"], "t_rd"),
        (["t_fips"], "t_county"), (["t_fips"], "t_state"),
    ]
    for lhs, rhs in checks:
        print(f"{'+'.join(lhs):>16} -> {rhs:8s}", fd_violations(df, lhs, rhs))

    key = ["p_name", "p_year", "p_tnum", "p_cap"]
    proj = df.fillna({"p_year": -1, "p_cap": -1}).groupby(key).agg(
        rows=("case_id", "size"), eia=("eia_id", "nunique"), states=("t_state", "nunique"),
        counties=("t_fips", "nunique"))
    print(f"\nProjects by natural key {key}: {len(proj)}")
    print("  spanning >1 state:", int((proj.states > 1).sum()), " >1 county:", int((proj.counties > 1).sum()),
          " >1 eia_id:", int((proj.eia > 1).sum()))
    print("  rows == p_tnum:", int((proj.rows == proj.index.get_level_values("p_tnum")).sum()))

    print("\n== Derived / leakage checks")
    s = df.dropna(subset=["t_rd", "t_rsa"])
    print("t_rsa == pi*(t_rd/2)^2 :", round((abs(s.t_rsa - np.pi * (s.t_rd / 2) ** 2) < 0.1).mean(), 4))
    s = df.dropna(subset=["t_rd", "t_hh", "t_ttlh"])
    print("t_ttlh == t_hh + t_rd/2:", round((abs(s.t_ttlh - (s.t_hh + s.t_rd / 2)) < 1).mean(), 4))
    s = df.dropna(subset=["p_cap", "t_cap"])
    est = s.p_tnum * s.t_cap / 1000
    print("corr(p_cap, p_tnum*t_cap):", round(np.corrcoef(s.p_cap, est)[0, 1], 4),
          " within 1%:", round((abs(s.p_cap - est) / s.p_cap < 0.01).mean(), 3))
    print("\nCorrelation with t_cap:")
    print(df[["t_cap", "t_rd", "t_hh", "t_ttlh", "t_rsa", "p_year", "p_tnum", "p_cap"]].corr()["t_cap"].round(3).to_string())


if __name__ == "__main__":
    main()
