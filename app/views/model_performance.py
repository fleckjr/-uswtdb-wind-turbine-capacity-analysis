"""Model Performance: comparison, importance and residual analysis, all from MySQL + saved models."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb import ml_figures as mf  # noqa: E402

common.page_header("Model Performance", "Metrics are read from `ml_model_metric` / `v_model_leaderboard`. "
                   "Test-set charts use the saved model on the project-level split stored in `ml_split_project`.")

with st.spinner("Reading model results from MySQL…"), common.db_errors("load model results"):
    info = common.selected_model_info()
    lb = common.leaderboard()

c = st.columns([2, 1, 1, 1, 1])
c[0].metric("Selected model", info["model_name"], help=f"model run {info['model_run_id']} · session {info['session_id']}")
c[1].metric("CV R² (mean ± sd)", f"{info['cv_r2']:.4f}", f"± {info['cv_r2_sd']:.4f}", delta_color="off",
            delta_arrow="off")
c[2].metric("Test R²", f"{info['test_r2']:.4f}")
c[3].metric("Test RMSE", common.kw(info["test_rmse_kw"]))
c[4].metric("Test MAE", common.kw(info["test_mae_kw"]))
st.caption(f"Training: {info['n_train_rows']:,} turbines in {info['n_train_projects']:,} projects · "
           f"Test: {info['n_test_rows']:,} turbines in {info['n_test_projects']:,} held-out projects · "
           f"{info['cv_folds']}-fold grouped CV · seed {info['random_seed']}. Selection rule: best CV R² among "
           "models without t_model (the test set was not used for selection).")

tabs = st.tabs(["Model comparison", "Feature importance", "Actual vs predicted", "Residual analysis", "Limitations"])

with tabs[0]:
    show = lb.assign(feature_set=lb.feature_set.map(mf.FS_LABEL), selected=lb.is_selected.astype(bool)).drop(
        columns=["is_selected"])
    st.dataframe(show, hide_index=True, width="stretch", column_config={
        "cv_mean_r2": st.column_config.NumberColumn("CV R²", format="%.4f"),
        "train_r2": st.column_config.NumberColumn("train R²", format="%.4f"),
        "test_r2": st.column_config.NumberColumn("test R²", format="%.4f"),
        "test_rmse_kw": st.column_config.NumberColumn("test RMSE (kW)", format="%.1f"),
        "test_mae_kw": st.column_config.NumberColumn("test MAE (kW)", format="%.1f")})
    a, b = st.columns(2)
    a.plotly_chart(mf.metric_by_model(lb, "test_r2", "Test R² by model", "R²"), width="stretch")
    b.plotly_chart(mf.overfitting_chart(lb), width="stretch")
    a, b = st.columns(2)
    a.plotly_chart(mf.metric_by_model(lb, "test_rmse_kw", "Test RMSE by model", "kW"), width="stretch")
    b.plotly_chart(mf.metric_by_model(lb, "test_mae_kw", "Test MAE by model", "kW"), width="stretch")

with tabs[1]:
    a, b = st.columns(2)
    a.plotly_chart(mf.importance_chart(info["permutation_importance"],
                                       f"Permutation importance: {info['model_name']}"), width="stretch")
    with b:
        st.markdown("**Permutation importance** is the drop in test R² when one input is shuffled. "
                    "**Impurity share** is the forest's own split-gain importance, with one-hot columns summed "
                    "back to the original feature.")
        imp = info["permutation_importance"].merge(
            info["impurity_importance"].rename(columns={"importance": "impurity_share"}), on="feature_name", how="left")
        st.dataframe(imp, hide_index=True, width="stretch")
        st.caption("These show which inputs the model relies on, not causal effects. Correlated inputs "
                   "(rotor diameter, hub height, year) share credit between them.")

with st.spinner("Scoring the saved model on the stored test projects…"), common.db_errors("compute test-set predictions"):
    test = common.test_set_predictions(int(info["model_run_id"]))

with tabs[2]:
    st.plotly_chart(mf.actual_vs_predicted(test.actual_kw, test.predicted_kw,
                                           f"Actual vs predicted: {len(test):,} held-out test turbines"),
                    width="stretch")
    within = {k: float((test.residual_kw.abs() <= k).mean()) for k in (100, 250, 500)}
    c = st.columns(3)
    for col, k in zip(c, within):
        col.metric(f"Within ±{k} kW", f"{within[k]:.1%}")

with tabs[3]:
    st.dataframe(mf.band_table(test.actual_kw, test.predicted_kw), hide_index=True, width="stretch",
                 column_config={c_: st.column_config.NumberColumn(format="%.1f") for c_ in
                                ["Mean actual (kW)", "Mean predicted (kW)", "MAE (kW)",
                                 "Mean residual (actual − predicted, kW)"]})
    st.caption("A positive residual means the model under-predicts.")
    a, b = st.columns(2)
    a.plotly_chart(mf.residuals_by_band(mf.capacity_band(test.actual_kw), test.residual_kw), width="stretch")
    b.plotly_chart(mf.residuals_vs_predicted(test.predicted_kw, test.residual_kw), width="stretch")
    on = test.is_offshore == 0
    res_on = test.residual_kw[on]
    ss = ((test.actual_kw[on] - test.actual_kw[on].mean()) ** 2).sum()
    st.markdown(f"**Offshore effect:** the test projects include {int((~on).sum())} offshore turbines. Scored on the "
                f"{int(on.sum()):,} onshore test turbines only, the same model reaches R² "
                f"{1 - (res_on ** 2).sum() / ss:.4f}, RMSE {np.sqrt((res_on ** 2).mean()):,.1f} kW and MAE "
                f"{res_on.abs().mean():,.1f} kW (computed live from the saved model).")
    worst = test.reindex(test.residual_kw.abs().sort_values(ascending=False).index).head(10)
    st.markdown("**Largest absolute errors**")
    st.dataframe(worst[["case_id", "split_group", "online_year", "manufacturer_name", "model_name", "rotor_diameter_m",
                        "hub_height_m", "is_offshore", "actual_kw", "predicted_kw", "residual_kw"]]
                 .rename(columns={"split_group": "project_id"}), hide_index=True, width="stretch")

with tabs[4]:
    sections = common.ml_interpretation()
    for title in ("Which model performs best and why", "Overfitting", "Limitations"):
        if title in sections:
            st.markdown(f"#### {title}")
            st.markdown(sections[title])
    st.caption("Written in Phase 5 from the stored results of training session 2 (`docs/phase5_interpretation.md`). "
               "The metrics and charts on this page are always read live.")
