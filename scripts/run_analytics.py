"""Execute every SQL analytics query against MySQL and build the Phase 4 report.

Outputs (all generated from live query results):
  reports/phase4_analytics_report.md     question, SQL, results, interpretation
  reports/phase4_analytics_report.html   same, with interactive Plotly charts
  reports/figures/qNN.html               one standalone interactive chart per question

Usage:  python scripts/run_analytics.py
"""
import html
import re
from datetime import datetime

import pandas as pd

import _bootstrap  # noqa: F401
from wtdb.analytics import build_figure, interpretations, run_all
from wtdb.config import DEFAULT_CSV, REPORTS_DIR
from wtdb.db import get_engine
from wtdb.ingest import file_sha256

MD_EMPHASIS = re.compile(r"\*\*|`")
MAX_ROWS_MD = 70         # longer results are truncated in the report (full result in the HTML table)
LONG_RESULT_SORT = {"q04b": ("turbines", False)}   # how to pick the rows shown for long results


def fmt(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "NULL"
    if isinstance(v, float):
        return f"{v:,.4f}".rstrip("0").rstrip(".") if abs(v) < 10 else f"{v:,.2f}".rstrip("0").rstrip(".")
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}" if abs(v) >= 10000 else str(v)
    return str(v)


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        out.append("| " + " | ".join(fmt(v).replace("|", "/") for v in row) + " |")
    return "\n".join(out)


def main():
    engine = get_engine()
    with engine.connect() as c:
        version = c.exec_driver_sql("SELECT VERSION()").scalar()
    results = run_all(engine)
    notes = interpretations()
    sha = file_sha256(DEFAULT_CSV)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    fig_dir = REPORTS_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    md = ["# Phase 4: SQL Analytical Queries (report)", "",
          f"_Generated {stamp} by `scripts/run_analytics.py`. Every table below is the live result of the SQL "
          f"shown, executed on MySQL {version}. Source data: `data/raw/uswtdb.csv` (SHA-256 `{sha[:16]}…`). "
          "Interactive charts: `reports/phase4_analytics_report.html` and `reports/figures/`._", "",
          "**Missing values.** The database stores the source placeholders (`-9999`, `\"missing\"`, empty) as SQL NULL "
          "(Phase 3). AVG, MIN, MAX and STDDEV ignore NULLs. Every query also filters or counts missing rated "
          "capacities explicitly (`rated_capacity_kw IS NOT NULL`, `COUNT(*) - COUNT(col)`), so no placeholder "
          "can enter a result. `scripts/test_analytics.py` verifies this and recomputes every result independently "
          "from the raw CSV.", "",
          "**Note on the question count.** The project plan lists 8 example questions, all answered here. "
          "Questions 1 and 2 overlap: q02 is a filtered, ranked version of q01.", "",
          "## Contents", ""]
    for qid, r in results.items():
        md.append(f"- [{qid.upper()}: {r.question}](#{qid})")
    md.append("")

    html_parts = [f"<h1>Phase 4: SQL Analytical Queries</h1><p class='meta'>Generated {stamp} from live MySQL "
                  f"{html.escape(version)} queries. Source SHA-256 {sha[:16]}…</p>"]
    first_fig = True
    for qid, r in results.items():
        md += [f"<a id='{qid}'></a>", f"## {qid.upper()}. {r.question}", ""]
        html_parts.append(f"<section><h2>{qid.upper()}. {html.escape(r.question)}</h2>")
        for q, df in r.parts:
            label = f"{qid}{q.part}"
            sub = f" ({q.part}): {q.title}" if q.part else ""
            if sub:
                md += [f"### {label}{sub}", ""]
            md += [f"**What the query does.** {q.meta['purpose']}", "",
                   f"**SQL concepts:** {q.meta['concepts']}", "",
                   f"File: [`sql/analytics/{q.path.name}`](../sql/analytics/{q.path.name})", "",
                   "```sql", q.sql, "```", "",
                   f"**Result** ({len(df):,} rows):", ""]
            shown = df
            if len(df) > MAX_ROWS_MD:
                col, asc = LONG_RESULT_SORT.get(label, (df.columns[0], True))
                shown = df.sort_values(col, ascending=asc).head(15)
                md += [f"_Showing the 15 rows with the {'lowest' if asc else 'highest'} `{col}` of {len(df):,}; "
                       "the full result is in the HTML report._", ""]
            md += [md_table(shown), ""]
            html_parts.append(
                (f"<h3>{html.escape(label + sub)}</h3>" if sub else "") + f"<p>{html.escape(q.meta['purpose'])}</p>"
                f"<details><summary>SQL ({q.path.name})</summary><pre>{html.escape(q.sql)}</pre></details>"
                f"<details{' open' if len(df) <= 20 else ''}><summary>Result: {len(df):,} rows</summary>"
                f"<div class='tbl'>{df.to_html(index=False, na_rep='NULL', border=0)}</div></details>")
        fig = build_figure(r)
        if fig is not None:
            fig.write_html(fig_dir / f"{qid}.html", include_plotlyjs="cdn", full_html=True)
            md += [f"**Chart:** [`reports/figures/{qid}.html`](figures/{qid}.html) (interactive Plotly)", ""]
            html_parts.append(fig.to_html(full_html=False, include_plotlyjs="cdn" if first_fig else False))
            first_fig = False
        note = notes.get(qid, "_(no interpretation written)_")
        md += ["### Interpretation", "", note, ""]
        bullets = [html.escape(MD_EMPHASIS.sub("", ln[2:])) for ln in note.splitlines() if ln.startswith("- ")]
        note_html = "".join(f"<li>{b}</li>" for b in bullets)
        html_parts.append(f"<h3>Interpretation</h3><ul>{note_html}</ul></section>")

    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "phase4_analytics_report.md").write_text("\n".join(md), encoding="utf-8")
    style = """<style>
      body{font-family:Inter,-apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:#f9f9f7;color:#0b0b0b;
           max-width:1100px;margin:0 auto;padding:24px;line-height:1.5}
      section{background:#fcfcfb;border:1px solid #e1e0d9;border-radius:8px;padding:16px 24px;margin:24px 0}
      h2{margin-top:4px} .meta{color:#52514e} pre{background:#f3f2ee;padding:12px;overflow-x:auto;font-size:12px}
      .tbl{max-height:420px;overflow:auto} table{border-collapse:collapse;font-size:12px}
      th,td{padding:4px 8px;border-bottom:1px solid #e1e0d9;text-align:right} th{background:#f3f2ee;position:sticky;top:0}
      summary{cursor:pointer;color:#256abf;margin:6px 0}
    </style>"""
    (REPORTS_DIR / "phase4_analytics_report.html").write_text(
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Phase 4 SQL Analytics</title>{style}</head>"
        f"<body>{''.join(html_parts)}</body></html>", encoding="utf-8")
    print(f"executed {sum(len(r.parts) for r in results.values())} queries for {len(results)} questions")
    print(f"wrote {REPORTS_DIR / 'phase4_analytics_report.md'}")
    print(f"wrote {REPORTS_DIR / 'phase4_analytics_report.html'} and {len(list(fig_dir.glob('*.html')))} figures")


if __name__ == "__main__":
    main()
