"""SQL analytics module.

Every analytical question is a plain ``.sql`` file in ``sql/analytics/`` with a
metadata header (``-- key: value``). This module loads those files, executes
them against MySQL (results come only from the database) and builds Plotly
figures from the returned rows. No ML code lives here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from sqlalchemy import text

from .config import SQL_DIR
from .db import get_engine

ANALYTICS_DIR = SQL_DIR / "analytics"

# Reference palette (dataviz skill, light mode): categorical slots 1-2, blue sequential ramp, neutrals.
SERIES_1 = "#2a78d6"
SERIES_2 = "#eb6834"
SEQUENTIAL_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
NO_DATA = "#d4d3cd"


@dataclass
class AnalyticQuery:
    qid: str
    part: str
    path: Path
    meta: dict
    sql: str

    @property
    def title(self) -> str:
        return self.meta.get("title", self.path.stem)


@dataclass
class QuestionResult:
    qid: str
    question: str
    parts: list[tuple[AnalyticQuery, pd.DataFrame]] = field(default_factory=list)

    def frame(self, part: str = "") -> pd.DataFrame:
        for q, df in self.parts:
            if q.part == part:
                return df
        raise KeyError(part)


def load_queries(directory: Path = ANALYTICS_DIR) -> list[AnalyticQuery]:
    queries = []
    for path in sorted(directory.glob("q*.sql")):
        text_ = path.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^--\s*([a-z_]+):\s*(.+)$", text_, flags=re.M))
        body = "\n".join(ln for ln in text_.splitlines() if not ln.lstrip().startswith("--")).strip()
        body = body.rstrip(";").strip()
        if ";" in body:
            raise ValueError(f"{path.name}: analytics files must contain exactly one statement")
        queries.append(AnalyticQuery(meta["id"], meta.get("part", ""), path, meta, body))
    return queries


def run_query(q: AnalyticQuery, engine=None) -> pd.DataFrame:
    engine = engine or get_engine()
    with engine.connect() as conn:
        df = pd.read_sql(text(q.sql), conn)
    # DECIMAL columns arrive as Python Decimal objects; convert to floats for display/plotting.
    for col in df.columns:
        if df[col].dtype == object:
            converted = pd.to_numeric(df[col], errors="coerce")
            if converted.notna().sum() == df[col].notna().sum() and df[col].notna().any():
                df[col] = converted
    return df


def run_all(engine=None) -> dict[str, QuestionResult]:
    engine = engine or get_engine()
    results: dict[str, QuestionResult] = {}
    for q in load_queries():
        res = results.setdefault(q.qid, QuestionResult(q.qid, q.meta.get("question", "")))
        res.parts.append((q, run_query(q, engine)))
    return results


def run_question(qid: str, engine=None) -> QuestionResult:
    """Run the query file(s) of one question (e.g. 'q05') against live MySQL."""
    engine = engine or get_engine()
    res = QuestionResult(qid, "")
    for q in load_queries():
        if q.qid == qid:
            res.question = q.meta.get("question", "")
            res.parts.append((q, run_query(q, engine)))
    if not res.parts:
        raise KeyError(f"no analytics query with id {qid!r}")
    return res


def interpretations() -> dict[str, str]:
    """Written interpretations (docs/phase4_interpretations.md), keyed by question id."""
    from .config import PROJECT_ROOT
    path = PROJECT_ROOT / "docs" / "phase4_interpretations.md"
    if not path.exists():
        return {}
    txt = path.read_text(encoding="utf-8")
    return {m.group(1): m.group(2).strip()
            for m in re.finditer(r"^## (q\d\d)\n(.*?)(?=^## q\d\d|\Z)", txt, flags=re.M | re.S)}


def list_questions() -> list[tuple[str, str]]:
    """(id, question) for every analytical question, in order."""
    seen = {}
    for q in load_queries():
        seen.setdefault(q.qid, q.meta.get("question", ""))
    return list(seen.items())


# ---------------------------------------------------------------- figures
def _layout(fig: go.Figure, title: str, x_title: str, y_title: str, height: int = 460) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color=INK), x=0, xanchor="left", y=0.98, yanchor="top"),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=height,
        font=dict(family="Inter, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", color=INK_2, size=12),
        margin=dict(l=70, r=30, t=95, b=60), hovermode="closest",
        hoverlabel=dict(bgcolor="white", bordercolor=AXIS, font=dict(color=INK)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        bargap=0.25,
    )
    fig.update_xaxes(title=x_title, gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=MUTED))
    fig.update_yaxes(title=y_title, gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=MUTED))
    return fig


def figure_q01(r: QuestionResult) -> go.Figure:
    df = r.frame().nlargest(15, "turbines_with_capacity").sort_values("avg_capacity_kw")
    fig = go.Figure(go.Bar(
        x=df.avg_capacity_kw, y=df.manufacturer_name, orientation="h", marker_color=SERIES_1,
        customdata=df[["turbines_with_capacity", "min_capacity_kw", "max_capacity_kw"]],
        hovertemplate="<b>%{y}</b><br>avg %{x:,.0f} kW<br>%{customdata[0]:,} turbines"
                      "<br>range %{customdata[1]:,}–%{customdata[2]:,} kW<extra></extra>"))
    return _layout(fig, "Average rated capacity – 15 manufacturers with most turbines",
                   "Average rated capacity (kW)", "", height=520)


def figure_q02(r: QuestionResult) -> go.Figure:
    df = r.frame().sort_values("avg_capacity_kw")
    national = (df.avg_capacity_kw - df.diff_from_national_avg_kw).iloc[0]
    fig = go.Figure(go.Bar(
        x=df.avg_capacity_kw, y=df.manufacturer_name, orientation="h", marker_color=SERIES_1,
        customdata=df[["turbines_with_capacity", "first_year", "last_year", "capacity_rank"]],
        hovertemplate="<b>#%{customdata[3]} %{y}</b><br>avg %{x:,.0f} kW<br>%{customdata[0]:,} turbines"
                      "<br>installed %{customdata[1]}–%{customdata[2]}<extra></extra>"))
    fig.add_vline(x=national, line=dict(color=INK_2, width=1.5, dash="dot"),
                  annotation_text=f"all turbines: {national:,.0f} kW", annotation_position="top",
                  annotation_font_color=INK_2)
    return _layout(fig, "Manufacturers ranked by average capacity (≥100 turbines)",
                   "Average rated capacity (kW)", "", height=520)


def figure_q03(r: QuestionResult) -> go.Figure:
    df = r.frame()
    big = df[df.small_sample == 0]
    small = df[df.small_sample == 1]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df.online_year, y=df.avg_capacity_kw, mode="lines", name="Annual average",
        line=dict(color=SERIES_1, width=2), hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=big.online_year, y=big.avg_capacity_kw, mode="markers", name="Annual average",
        showlegend=False, marker=dict(color=SERIES_1, size=8, line=dict(color=SURFACE, width=2)),
        customdata=big[["turbines_with_capacity"]],
        hovertemplate="%{x}: %{y:,.0f} kW<br>%{customdata[0]:,} turbines<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=small.online_year, y=small.avg_capacity_kw, mode="markers", name="< 30 turbines (small sample)",
        marker=dict(color=SURFACE, size=8, line=dict(color=SERIES_1, width=2)),
        customdata=small[["turbines_with_capacity"]],
        hovertemplate="%{x}: %{y:,.0f} kW<br>only %{customdata[0]:,} turbines<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=df.online_year, y=df.moving_avg_3yr_kw, mode="lines", name="3-year moving average",
        line=dict(color=SERIES_2, width=2, dash="dash"),
        hovertemplate="%{x}: 3-yr avg %{y:,.0f} kW<extra></extra>"))
    fig.update_layout(hovermode="x unified")
    return _layout(fig, "Average rated capacity by installation year", "Project online year",
                   "Average rated capacity (kW)")


def figure_q04(r: QuestionResult) -> go.Figure:
    pairs, bins = r.frame("b"), r.frame("a")
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=pairs.rotor_diameter_m, y=pairs.rated_capacity_kw, mode="markers", name="Turbines (size = count)",
        marker=dict(color=SERIES_1, opacity=0.45, size=pairs.turbines, sizemode="area",
                    sizeref=2.0 * pairs.turbines.max() / (40 ** 2), sizemin=3,
                    line=dict(color=SURFACE, width=1)),
        customdata=pairs[["turbines"]],
        hovertemplate="rotor %{x} m, %{y:,} kW<br>%{customdata[0]:,} turbines<extra></extra>"))
    mid = (bins.rd_bin_start_m + bins.rd_bin_end_m) / 2
    fig.add_trace(go.Scatter(
        x=mid, y=bins.avg_capacity_kw, mode="lines+markers", name="Average per 10 m bin",
        line=dict(color=SERIES_2, width=2), marker=dict(size=8, color=SERIES_2, line=dict(color=SURFACE, width=2)),
        customdata=bins[["rd_bin_start_m", "rd_bin_end_m", "turbines"]],
        hovertemplate="%{customdata[0]}–%{customdata[1]} m: avg %{y:,.0f} kW"
                      "<br>%{customdata[2]:,} turbines<extra></extra>"))
    rr = bins.pearson_r.iloc[0]
    return _layout(fig, f"Rotor diameter vs rated capacity (Pearson r = {rr:.3f}, n = {int(bins.n_pairs.iloc[0]):,})",
                   "Rotor diameter (m)", "Rated capacity (kW)", height=520)


def figure_q05(r: QuestionResult) -> go.Figure:
    df = r.frame()
    fig = go.Figure(go.Choropleth(
        locations=df.state_code, z=df.avg_capacity_kw, locationmode="USA-states",
        colorscale=[[i / (len(SEQUENTIAL_BLUE) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUE)],
        marker_line_color=SURFACE, marker_line_width=1,
        colorbar=dict(title="avg kW", outlinewidth=0, tickfont=dict(color=MUTED)),
        customdata=df[["state_name", "turbines_with_capacity", "avg_online_year"]],
        hovertemplate="<b>%{customdata[0]}</b><br>avg %{z:,.0f} kW<br>%{customdata[1]:,} turbines"
                      "<br>mean online year %{customdata[2]:.0f}<extra></extra>"))
    fig.update_geos(scope="usa", bgcolor=SURFACE, showlakes=False, showland=True, landcolor=NO_DATA,
                    subunitcolor=SURFACE)
    fig = _layout(fig, "Average rated capacity by state (states with ≥10 turbines of known capacity)", "", "")
    fig.add_annotation(text="Gray: no turbines or fewer than 10 with known capacity", x=0, y=0, xref="paper",
                       yref="paper", showarrow=False, font=dict(color=MUTED, size=11), xanchor="left")
    fig.update_layout(margin=dict(l=10, r=10, t=60, b=10))
    return fig


def figure_q06(r: QuestionResult) -> go.Figure:
    df = r.frame()
    fig = go.Figure(go.Bar(
        x=df.location_type, y=df.avg_capacity_kw, marker_color=SERIES_1, width=0.5,
        text=[f"{v:,.0f} kW<br>n = {n:,}" for v, n in zip(df.avg_capacity_kw, df.turbines_with_capacity)],
        textposition="outside", textfont=dict(color=INK),
        customdata=df[["turbines_with_capacity", "projects", "avg_rotor_diameter_m", "avg_hub_height_m"]],
        hovertemplate="<b>%{x}</b><br>avg %{y:,.0f} kW<br>%{customdata[0]:,} turbines, %{customdata[1]} projects"
                      "<br>rotor %{customdata[2]} m, hub %{customdata[3]} m<extra></extra>"))
    fig.update_yaxes(range=[0, df.avg_capacity_kw.max() * 1.2])
    return _layout(fig, "Average rated capacity: offshore vs onshore", "", "Average rated capacity (kW)")


def figure_q07(r: QuestionResult) -> go.Figure:
    df = r.frame().iloc[::-1]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=df.project_name, x=df.turbine_rows, orientation="h", name="Turbine rows in database",
                         marker_color=SERIES_1,
                         hovertemplate="<b>%{y}</b><br>%{x} turbine rows<extra></extra>"))
    fig.add_trace(go.Bar(y=df.project_name, x=df.reported_turbine_count, orientation="h",
                         name="Reported project size (p_tnum)", marker_color=SERIES_2,
                         hovertemplate="<b>%{y}</b><br>reported %{x} turbines<extra></extra>"))
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08)
    return _layout(fig, "15 largest named projects by number of turbines", "Turbines", "", height=620)


def figure_q08(r: QuestionResult) -> go.Figure:
    df = r.frame("a")
    fig = go.Figure(go.Bar(
        x=(df.bin_start_kw + df.bin_end_kw) / 2, y=df.turbines, width=480, marker_color=SERIES_1,
        customdata=df[["bin_start_kw", "bin_end_kw", "pct_turbines", "cumulative_pct"]],
        hovertemplate="%{customdata[0]:,}–<%{customdata[1]:,} kW<br>%{y:,} turbines (%{customdata[2]}%)"
                      "<br>cumulative %{customdata[3]}%<extra></extra>"))
    fig.update_xaxes(dtick=1000)
    return _layout(fig, "Distribution of rated capacity (500 kW bins, turbines with known capacity)",
                   "Rated capacity (kW)", "Turbines")


FIGURES = {"q01": figure_q01, "q02": figure_q02, "q03": figure_q03, "q04": figure_q04,
           "q05": figure_q05, "q06": figure_q06, "q07": figure_q07, "q08": figure_q08}


def build_figure(result: QuestionResult) -> go.Figure | None:
    fn = FIGURES.get(result.qid)
    return fn(result) if fn else None
