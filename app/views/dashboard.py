"""Dashboard: project overview, dataset statistics and key ML metrics (all from MySQL)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb.analytics import build_figure  # noqa: E402

common.page_header("Wind Turbine Rated Capacity: Analysis & Prediction",
                   "CS 51550 Database Systems · United States Wind Turbine Database (USWTDB)")

st.markdown(
    "> **Research question:** What turbine design and project characteristics are associated with the rated "
    "capacity of wind turbines in the United States?\n\n"
    "The USWTDB file is loaded into a normalised **MySQL** database (staging → 3NF core tables → views). "
    "**SQL analytics** answer descriptive questions directly in the database. A **Random Forest** trained on "
    "the `v_ml_training_set` view predicts rated capacity, and every prediction is stored back in MySQL.")

with st.spinner("Reading statistics from MySQL…"), common.db_errors("load dataset statistics"):
    s = common.dataset_summary()
    info = common.selected_model_info()

st.subheader("Database")
c = st.columns(6)
c[0].metric("Turbines", f"{s['turbines']:,}")
c[1].metric("Projects", f"{s['projects']:,}", help="Derived project groups (USWTDB has no official project ID)")
c[2].metric("Manufacturers", f"{s['manufacturers']:,}")
c[3].metric("Turbine models", f"{s['turbine_models']:,}")
c[4].metric("States & territories", f"{s['states']:,}")
c[5].metric("Counties", f"{s['counties']:,}")
c = st.columns(6)
c[0].metric("Known capacity", f"{s['turbines_with_capacity']:,}",
            help=f"{s['turbines'] - s['turbines_with_capacity']:,} turbines have no rated capacity (-9999 in source)")
c[1].metric("Average capacity", common.kw(s["avg_capacity_kw"]))
c[2].metric("Total capacity", f"{s['total_capacity_gw']:,.1f} GW")
c[3].metric("Offshore turbines", f"{s['offshore_turbines']:,}")
c[4].metric("Installation years", f"{s['first_year']}–{str(s['last_year'])[2:]}",
            help=f"Project online years {s['first_year']}–{s['last_year']}")
c[5].metric("Stored predictions", f"{s['predictions']:,}")

st.subheader("Machine learning (selected model)")
c = st.columns([2, 1, 1, 1, 1])
c[0].metric("Model", info["model_name"], help=f"{info['algorithm']}, feature set '{info['feature_set']}', "
                                              f"model run {info['model_run_id']}, session {info['session_id']}")
c[1].metric("CV R²", f"{info['cv_r2']:.3f}", help=f"± {info['cv_r2_sd']:.3f} over {info['cv_folds']} grouped folds")
c[2].metric("Test R²", f"{info['test_r2']:.3f}", help=f"{info['n_test_rows']:,} turbines in {info['n_test_projects']} held-out projects")
c[3].metric("Test RMSE", common.kw(info["test_rmse_kw"]))
c[4].metric("Test MAE", common.kw(info["test_mae_kw"]))

left, right = st.columns([3, 2])
with left:
    with st.spinner("Running SQL query q03…"), common.db_errors("run the capacity-trend query"):
        q3 = common.run_question("q03")
    st.plotly_chart(build_figure(q3), width="stretch")
    st.caption("Live result of `sql/analytics/q03_capacity_trend_by_year.sql` (see SQL Analytics).")
with right:
    st.markdown("**Most important features** (permutation importance, selected model)")
    imp = info["permutation_importance"][["feature_name", "importance"]].rename(
        columns={"feature_name": "Feature", "importance": "Drop in test R²"})
    st.dataframe(imp, hide_index=True, width="stretch",
                 column_config={"Drop in test R²": st.column_config.ProgressColumn(
                     format="%.3f", min_value=0.0, max_value=float(imp["Drop in test R²"].max()))})
    run = s["last_ingestion"]
    if run:
        st.markdown(f"**Last ingestion:** run {run['run_id']} · {run['finished_at']:%Y-%m-%d %H:%M} · "
                    f"{run['rows_read']:,} rows read · {run['rows_rejected']} rejected · "
                    f"{run['values_cleaned']:,} values cleaned · source SHA-256 `{run['source_sha256'][:12]}…`")

with st.expander("Database objects (information_schema)"):
    st.caption(f"MySQL {s['mysql_version']}. Row counts for tables are InnoDB estimates.")
    st.dataframe(s["schema_objects"], hide_index=True, width="stretch")
