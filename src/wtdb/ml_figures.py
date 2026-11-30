"""Plotly figures and tables for model evaluation, shared by the Phase 5 report
(scripts/ml_report.py) and the Streamlit Model Performance page."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .analytics import INK_2, MUTED, SERIES_1, SERIES_2, SURFACE, _layout

FS_LABEL = {"design": "without t_model", "design_plus_model": "with t_model"}
FS_COLOR = {"design": SERIES_1, "design_plus_model": SERIES_2}
MODEL_ORDER = ["Mean baseline", "Linear Regression", "Decision Tree", "Random Forest", "Gradient Boosting"]
BANDS = [0, 1000, 1500, 2000, 2500, 3000, 4000, 6000, 14000]


def metric_by_model(lb: pd.DataFrame, metric: str, title: str, y_title: str) -> go.Figure:
    """Grouped bars: one bar per model and feature set (expects v_model_leaderboard columns)."""
    real = lb[lb.model_name != "Mean baseline"].copy()
    real["order"] = real.model_name.map(MODEL_ORDER.index)
    real = real.sort_values("order")
    fig = go.Figure()
    for fs in FS_LABEL:
        d = real[real.feature_set == fs]
        fmt = "%{y:.4f}" if metric.endswith("r2") else "%{y:,.1f} kW"
        fig.add_trace(go.Bar(x=d.model_name, y=d[metric], name=FS_LABEL[fs], marker_color=FS_COLOR[fs],
                             hovertemplate="%{x}<br>" + fmt + "<extra>" + FS_LABEL[fs] + "</extra>"))
    fig.update_layout(barmode="group", bargroupgap=0.08)
    if metric.endswith("r2"):
        fig.update_yaxes(range=[max(0, real[metric].min() - 0.05), 1])
    return _layout(fig, title, "", y_title)


def overfitting_chart(lb: pd.DataFrame) -> go.Figure:
    real = lb[lb.model_name != "Mean baseline"].copy()
    real["order"] = real.model_name.map(MODEL_ORDER.index)
    real = real.sort_values(["feature_set", "order"])
    fig = go.Figure()
    for col, name, color in (("train_r2", "Train", INK_2), ("cv_mean_r2", "Cross-validation", SERIES_1),
                             ("test_r2", "Test", SERIES_2)):
        for fs, sym in (("design", "circle"), ("design_plus_model", "diamond")):
            d = real[real.feature_set == fs]
            fig.add_trace(go.Scatter(
                x=[f"{m}<br>({'no' if fs == 'design' else 'with'} t_model)" for m in d.model_name], y=d[col],
                mode="markers", name=name, legendgroup=name, showlegend=fs == "design",
                marker=dict(color=color, size=11, symbol=sym, line=dict(color=SURFACE, width=2)),
                hovertemplate="%{x}<br>" + name + " R² %{y:.4f}<extra></extra>"))
    return _layout(fig, "Train vs CV vs test R²", "", "R²", height=500)


def importance_chart(imp: pd.DataFrame, title: str, color: str = SERIES_1) -> go.Figure:
    """Horizontal bars from rows with feature_name, importance, importance_std."""
    p = imp.sort_values("importance")
    fig = go.Figure(go.Bar(x=p.importance, y=p.feature_name, orientation="h", marker_color=color,
                           error_x=dict(type="data", array=p.importance_std.fillna(0), color=MUTED),
                           hovertemplate="%{y}: %{x:.4f}<extra></extra>"))
    return _layout(fig, title, "Mean drop in test R² when shuffled", "")


def actual_vs_predicted(actual, predicted, title: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scattergl(x=actual, y=predicted, mode="markers", name="Test turbines",
                               marker=dict(color=SERIES_1, opacity=0.35, size=5),
                               hovertemplate="actual %{x:,} kW<br>predicted %{y:,.0f} kW<extra></extra>"))
    lim = [0, max(max(actual), max(predicted)) * 1.03]
    fig.add_trace(go.Scatter(x=lim, y=lim, mode="lines", name="perfect prediction",
                             line=dict(color=INK_2, dash="dot", width=1.5)))
    return _layout(fig, title, "Actual rated capacity (kW)", "Predicted (kW)", height=560)


def capacity_band(actual: pd.Series) -> pd.Series:
    return pd.cut(actual, BANDS, right=False, labels=[f"{a:,}–{b - 1:,}" for a, b in zip(BANDS[:-1], BANDS[1:])])


def residuals_by_band(band: pd.Series, resid: pd.Series) -> go.Figure:
    fig = go.Figure(go.Box(x=band.astype(str), y=resid, marker_color=SERIES_1, boxpoints="outliers",
                           marker=dict(size=3, opacity=0.4), line=dict(width=1.5), name="residual"))
    fig.add_hline(y=0, line=dict(color=INK_2, width=1, dash="dot"))
    return _layout(fig, "Residuals (actual − predicted) by actual-capacity band", "Actual capacity band (kW)",
                   "Residual (kW)", height=500)


def residuals_vs_predicted(predicted, resid) -> go.Figure:
    fig = go.Figure(go.Scattergl(x=predicted, y=resid, mode="markers", marker=dict(color=SERIES_1, opacity=0.3, size=5),
                                 hovertemplate="predicted %{x:,.0f} kW<br>residual %{y:,.0f} kW<extra></extra>"))
    fig.add_hline(y=0, line=dict(color=INK_2, width=1, dash="dot"))
    return _layout(fig, "Residuals vs predicted capacity", "Predicted (kW)", "Residual (kW)")


def band_table(actual: pd.Series, predicted: pd.Series) -> pd.DataFrame:
    d = pd.DataFrame({"actual": actual.values, "pred": predicted.values})
    d["resid"] = d.actual - d.pred
    d["band"] = capacity_band(d.actual)
    t = d.groupby("band", observed=True).agg(turbines=("actual", "size"), mean_actual=("actual", "mean"),
                                              mean_pred=("pred", "mean"), mae=("resid", lambda r: r.abs().mean()),
                                              bias=("resid", "mean")).reset_index()
    t.columns = ["Actual capacity band (kW)", "Turbines", "Mean actual (kW)", "Mean predicted (kW)", "MAE (kW)",
                 "Mean residual (actual − predicted, kW)"]
    return t
