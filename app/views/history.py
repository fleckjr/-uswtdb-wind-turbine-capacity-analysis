"""Prediction History: stored predictions from MySQL (never cached, always current)."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb.analytics import SERIES_1, _layout  # noqa: E402
from wtdb.prediction import compare_predictions, get_prediction, list_predictions  # noqa: E402

ALL = "(all)"
common.page_header("Prediction History", "Every saved prediction is a row in the MySQL `prediction` table, "
                   "linked to the model run that produced it.")

with common.db_errors("load filter options"):
    opts = common.filter_options()

with st.form("history_filters"):
    a, b, c, d = st.columns([2, 2, 3, 1])
    manu = a.selectbox("Manufacturer", [ALL] + opts["manufacturers"])
    mods = opts["models"]
    model_choices = (mods.loc[mods.manufacturer_name == manu, "model_name"] if manu != ALL else mods.model_name)
    tmodel = b.selectbox("Turbine model", [ALL] + sorted(set(model_choices.dropna())))
    use_dates = c.checkbox("Filter by date")
    dates = c.date_input("Date range", (date.today() - timedelta(days=30), date.today()), disabled=not use_dates)
    limit = d.number_input("Max rows", 10, 5000, 200, step=10)
    st.form_submit_button("Search", type="primary")

d_from = d_to = None
if use_dates and isinstance(dates, tuple) and len(dates) == 2:
    d_from, d_to = dates
with st.spinner("Reading prediction history from MySQL…"), common.db_errors("read prediction history"):
    hist = list_predictions(None if manu == ALL else manu, None if tmodel == ALL else tmodel,
                            d_from, d_to, limit=int(limit))

st.markdown(f"**{len(hist):,} predictions** (newest first)")
if hist.empty:
    st.info("No stored predictions match these filters. Make one on the Capacity Prediction page.")
    st.stop()
st.dataframe(hist, hide_index=True, width="stretch", column_config={
    "predicted_capacity_kw": st.column_config.NumberColumn("predicted (kW)", format="%.1f"),
    "created_at": st.column_config.DatetimeColumn("created", format="YYYY-MM-DD HH:mm:ss"),
    "is_offshore": st.column_config.CheckboxColumn("offshore")})

ids = hist.prediction_id.tolist()
st.markdown("#### View or compare predictions")
chosen = st.multiselect("Select one prediction to view its details, or several to compare", ids,
                        default=ids[:min(2, len(ids))], format_func=lambda i: f"#{i}")
if len(chosen) == 1:
    with common.db_errors("read the prediction"):
        p = get_prediction(chosen[0])
    if p is None:
        st.warning(f"Prediction #{chosen[0]} no longer exists.")
    else:
        a, b, c = st.columns(3)
        a.metric(f"Prediction #{p['prediction_id']}", f"{p['predicted_capacity_kw']:,.1f} kW")
        b.metric("Model", f"{p['ml_model']} (run {p['model_run_id']})")
        c.metric("Created", f"{p['created_at']:%Y-%m-%d %H:%M}")
        fields = {k: p[k] for k in ("rotor_diameter_m", "hub_height_m", "online_year", "turbine_count", "is_offshore",
                                    "manufacturer_name", "turbine_model", "state_code", "latitude", "longitude")}
        st.dataframe([{"input": k, "value": str(v)} for k, v in fields.items()], hide_index=True, width="stretch")
        warnings = p["input_json"].get("warnings") or []
        for w in warnings:
            st.caption(f"Note recorded with this prediction: {w}")
        with st.expander("Stored input_json (exact feature vector sent to the model)"):
            st.json(p["input_json"])
elif len(chosen) > 1:
    with common.db_errors("compare predictions"):
        cmp = compare_predictions(chosen)
    st.dataframe(cmp.astype(str), width="stretch")
    vals = cmp.loc["predicted_capacity_kw"].astype(float)
    fig = go.Figure(go.Bar(x=list(cmp.columns), y=vals, marker_color=SERIES_1,
                           text=[f"{v:,.0f} kW" for v in vals], textposition="outside",
                           hovertemplate="%{x}: %{y:,.1f} kW<extra></extra>"))
    fig.update_yaxes(range=[0, vals.max() * 1.2])
    fig.update_xaxes(type="category")
    st.plotly_chart(_layout(fig, "Predicted rated capacity of the selected predictions", "", "kW", height=380),
                    width="stretch")
