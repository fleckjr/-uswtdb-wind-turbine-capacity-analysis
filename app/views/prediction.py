"""Capacity Prediction: validated inputs -> selected Random Forest -> kW, stored in MySQL."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb.prediction import InputValidationError, TurbineInput, load_selected_model, predict  # noqa: E402

NONE = "(not specified)"
common.page_header("Capacity Prediction", "Machine-learning estimate of rated capacity from turbine design and "
                   "project characteristics. Inputs are validated by the prediction service against MySQL.")

with st.spinner("Loading the selected model…"), common.db_errors("load the selected model"):
    model = load_selected_model()
    opts = common.filter_options()
r = model.training_ranges

st.info(f"**Model:** {model.model_name} (model run {model.model_run_id}, training session {model.session_id}, "
        f"feature set `{model.feature_set}`). **Training range:** rotor diameter {r['rd_min']:g}–{r['rd_max']:g} m · "
        f"hub height {r['hh_min']:g}–{r['hh_max']:g} m · years {r['yr_min']:.0f}–{r['yr_max']:.0f}. "
        "Inputs outside this range are still predicted but flagged, because tree models cannot extrapolate.",
        icon=":material/model_training:")

states = opts["all_states"]
state_label = {NONE: NONE, **dict(zip(states.state_code, states.state_code + " – " + states.state_name))}
models = opts["models"]

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Turbine design**")
    rd = st.number_input("Rotor diameter (m)", min_value=0.0, max_value=1000.0, value=127.0, step=1.0)
    hh = st.number_input("Hub height (m)", min_value=0.0, max_value=1000.0, value=89.0, step=1.0)
    manu = st.selectbox("Manufacturer", [NONE] + opts["manufacturers"])
    choices = models.loc[models.manufacturer_name == manu, "model_name"].tolist() if manu != NONE else []
    tmodel = st.selectbox("Turbine model (stored only, not used by the model)", [NONE] + choices,
                          disabled=manu == NONE,
                          help="t_model is excluded from the selected model to avoid target leakage (Phase 5).")
with c2:
    st.markdown("**Project and location**")
    year = st.number_input("Project online year", min_value=1900, max_value=2100, value=2021, step=1)
    use_count = st.checkbox("Specify number of turbines in the project", value=True)
    tcount = st.number_input("Turbines in project", min_value=0, max_value=5000, value=100, step=1,
                             disabled=not use_count)
    offshore = st.toggle("Offshore turbine")
    state = st.selectbox("State", list(state_label), format_func=state_label.get,
                         index=list(state_label).index("TX") if "TX" in state_label else 0)
    use_coords = st.checkbox("Specify coordinates", value=True)
    lc1, lc2 = st.columns(2)
    lat = lc1.number_input("Latitude", -90.0, 90.0, 32.5, step=0.1, format="%.4f", disabled=not use_coords)
    lon = lc2.number_input("Longitude", -180.0, 180.0, -100.4, step=0.1, format="%.4f", disabled=not use_coords)

save = st.checkbox("Save this prediction to MySQL", value=True)
if st.button("Predict rated capacity", type="primary"):
    inp = TurbineInput(rotor_diameter_m=rd, hub_height_m=hh, online_year=int(year),
                       project_turbine_count=int(tcount) if use_count else None, is_offshore=int(offshore),
                       manufacturer_name=None if manu == NONE else manu,
                       model_name=None if tmodel == NONE else tmodel,
                       state_code=None if state == NONE else state,
                       latitude=lat if use_coords else None, longitude=lon if use_coords else None)
    try:
        with st.spinner("Validating and predicting…"):
            st.session_state.last_prediction = predict(inp, save=save, source=common.UI_SOURCE)
            st.session_state.last_error = None
    except InputValidationError as e:
        st.session_state.last_prediction = None
        st.session_state.last_error = e.problems
    except Exception as exc:  # noqa: BLE001
        st.session_state.last_prediction = None
        st.session_state.last_error = [f"{type(exc).__name__}: {exc}"]

if st.session_state.get("last_error"):
    st.error("**The inputs were not accepted:**\n\n" + "\n".join(f"- {p}" for p in st.session_state.last_error))

res = st.session_state.get("last_prediction")
if res is not None:
    out_of_range = [w for w in res.warnings if "outside the training range" in w]
    other = [w for w in res.warnings if w not in out_of_range]
    m1, m2, m3 = st.columns([2, 2, 3])
    m1.metric("Predicted rated capacity", f"{res.predicted_capacity_kw:,.1f} kW")
    m2.metric("≈ in MW", f"{res.predicted_capacity_kw / 1000:,.2f} MW")
    if res.prediction_id:
        m3.success(f"Saved as prediction **#{res.prediction_id}** at {res.created_at:%Y-%m-%d %H:%M:%S}. "
                   "See Prediction History.", icon=":material/save:")
    else:
        m3.info("Not saved (saving was switched off).")
    if out_of_range:
        st.warning("**Outside the model's training range: treat this prediction with caution.**\n\n"
                   + "\n".join(f"- {w}" for w in out_of_range), icon=":material/warning:")
    for w in other:
        st.caption(f"Note: {w}")
    with st.expander("Exact feature vector sent to the saved pipeline"):
        st.dataframe(pd.DataFrame([res.feature_vector]), hide_index=True, width="stretch")
        st.caption("Imputation and one-hot encoding are done inside the saved scikit-learn pipeline (Phase 5), "
                   "the same object that was evaluated on the test projects.")
