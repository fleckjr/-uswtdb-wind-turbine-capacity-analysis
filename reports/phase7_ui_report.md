# Phase 7: Streamlit User Interface

Status: **complete.** The six pages are implemented and tested headlessly with Streamlit's `AppTest` against live MySQL 8.4.0, and checked in a real browser session. All earlier test suites still pass.

| Test suite | Phase | Result |
|---|---|---|
| `scripts/check_pipeline.py` | 3: ingestion | **21/21** |
| `scripts/test_analytics.py` | 4: SQL analytics | **66/66** |
| `scripts/test_ml.py` | 5: ML pipeline | **82/82** |
| `scripts/test_integration.py` | 6: integration | **57/57** |
| `scripts/test_ui.py` | **7: user interface** | **46/46**. Details: [`ui_tests.md`](ui_tests.md) |

## 1. Launch

```bash
streamlit run app/streamlit_app.py
```

Run this from the project root with the virtual environment active, then open <http://localhost:8501>. Credentials come from `.env` through the existing `wtdb.config` / `wtdb.db.get_engine()`. The app holds no connection strings or passwords.

## 2. Structure: the UI is a thin layer over the existing backend

```
app/streamlit_app.py      entry: page config, st.navigation (3 groups / 6 pages), sidebar DB status + "Refresh data"
app/common.py             cached read-only wrappers around wtdb.* , DB-error display, formatting
app/views/dashboard.py            -> wtdb.explorer.dataset_summary, wtdb.model_info, wtdb.analytics (q03)
app/views/explorer.py             -> wtdb.explorer.search_turbines / filter_options
app/views/sql_analytics.py        -> wtdb.analytics.list_questions / run_question / build_figure / interpretations
app/views/model_performance.py    -> wtdb.model_info + wtdb.ml_figures
app/views/prediction.py           -> wtdb.prediction.predict / load_selected_model
app/views/history.py              -> wtdb.prediction.list_predictions / get_prediction / compare_predictions
```

Nothing in `app/` contains SQL, preprocessing, encoders or prediction logic. Phase 7 added three small **backend** pieces, so the UI never needed its own queries:

| Backend addition | Why |
|---|---|
| `src/wtdb/explorer.py` | `search_turbines()` (filtered, sorted, paginated in MySQL with `COUNT(*)` + `LIMIT/OFFSET` over `v_turbine_detail`), `filter_options()`, `dataset_summary()` |
| `src/wtdb/ml_figures.py` | Plotly figures and tables for model evaluation, **moved out of `scripts/ml_report.py`** so the report and the UI share one implementation. The regenerated Phase 5 report is **byte-identical** to the previous one |
| `model_info.test_set_predictions()`, `model_info.interpretation_sections()`, `analytics.interpretations()` | rebuild the stored test split (`ml_split_project`) and score it with the saved model; expose the written interpretations to the UI (the `interpretations()` parser moved from `scripts/run_analytics.py`, which now imports it) |

**Caching policy:**
- Read-only queries (summary, filter options, analytics results, model metrics) use `st.cache_data` with a 60 s or 600 s TTL, and the sidebar **Refresh data** button clears them.
- Test-set predictions are cached per `model_run_id`, since the saved model and its stored split never change.
- The selected model object is loaded once per process by `wtdb.prediction`.
- **Prediction writes and prediction history are never cached.** History always reads MySQL.

**Loading and errors:**
- Every database call is wrapped in a spinner.
- Failures are shown as a clear message with a hint, not a stack trace. For example: "Is MySQL running (`docker compose up -d`) and are the `MYSQL_*` values in `.env` correct?", or "Run `python scripts/train_models.py`" when a model file is missing.
- The sidebar shows the live MySQL version, or an error if the database can't be reached.

## 3. Pages

### Dashboard
- **Overview:** the research question, and how MySQL, SQL analytics and the model fit together.
- **Database metrics, all computed by MySQL:**
  - turbines (75,727), projects (1,967), manufacturers (62), turbine models, states, counties
  - known-capacity count, average and total capacity, offshore turbines, year range, stored predictions
- **ML metrics** for the selected model, from `ml_model_metric`: name, CV R², test R², RMSE, MAE.
- **Also shown:**
  - the live q03 capacity-trend chart
  - a permutation-importance table
  - the last ingestion run (rows, rejects, cleaned values, source SHA-256)
  - an `information_schema` object list

### Database Explorer
- **Filters:** manufacturer and state multi-select, year and capacity sliders, onshore/offshore, project-name search, include/exclude unknown values, sort column and direction, rows per page (25–250).
- **Paging in MySQL:** `wtdb.explorer` runs a `COUNT(*)` and a `LIMIT … OFFSET …` query, so only one page (at most 500 rows) ever reaches the browser. Previous/Next buttons, go to page, and a CSV download of the current page.

### SQL Analytics
- **Question selector:** lists the eight questions found in `sql/analytics/`.
- **For each question:**
  - the interactive Plotly chart (`analytics.build_figure`)
  - for every query part: what it does, the SQL concepts used, an expandable **SQL statement**, the live result table and a CSV download
  - the written interpretation, labelled as written in Phase 4 for the current dataset; the tables themselves are always live

### Capacity Prediction
- **Inputs:**
  - rotor diameter, hub height, year
  - optional turbine count
  - offshore toggle
  - manufacturer and dependent turbine-model drop-downs, filled from MySQL
  - state
  - optional coordinates
  - "save" checkbox
- **Validation is left to the service:** widget limits are deliberately wide, so the prediction service (`wtdb.prediction`) does the validation, and its messages are listed in a red error box.
- **Training range** (from `v_ml_training_set`) is shown up front. Inputs outside it are predicted but carry a yellow **"Outside the model's training range"** warning.
- **Result:** kW and MW, the stored prediction id and timestamp, and the exact feature vector sent to the saved pipeline.

### Model Performance
Five tabs, all read from MySQL or computed with the saved model:

1. **Model comparison:** `v_model_leaderboard` table, test R² / RMSE / MAE grouped bars, and a train vs CV vs test (overfitting) chart.
2. **Feature importance:** permutation chart with ±sd, and permutation and impurity table.
3. **Actual vs predicted** on the 14,294 held-out test turbines, plus the share within ±100, ±250 and ±500 kW.
4. **Residual analysis:** error by capacity band, residual box plot and scatter, an onshore-only diagnostic computed live, and the ten largest errors.
5. **Limitations:** the "best model", "overfitting" and "limitations" sections written in Phase 5.

### Prediction History
- **Filters:** manufacturer, dependent turbine-model filter, optional date range, row limit.
- **Table:** newest first, always live.
- **Pick one prediction:** shows its detail view (metrics, input table, recorded warnings, full stored `input_json`).
- **Pick several:** shows a side-by-side comparison table and a bar chart of predicted kW.

## 4. Tests (`scripts/test_ui.py`, 46 checks, all passing)

Each page file is run with `streamlit.testing.v1.AppTest`, its widgets are operated, and the output is compared with direct SQL or backend calls. Predictions created by the test are tagged `source='ui_test'` (through `WTDB_UI_PREDICTION_SOURCE`) and deleted at the end.

| Area | Checks |
|---|---|
| App shell / connectivity (3) | entry point renders the Dashboard; sidebar shows the live MySQL version; refresh button present |
| Dashboard (4) | no errors; turbine/project/manufacturer metrics = live `COUNT(*)`; test R² = `ml_model_metric`; trend chart drawn |
| Database Explorer (7) | unfiltered total = `COUNT(*)`; **only 50 rows sent**; manufacturer+state filter total = SQL count and every row matches; **Next ▶ loads page 2 with different rows**; capacity filter (unknown excluded) = SQL count; no errors |
| SQL Analytics (11) | 8 questions listed; **for each of the 8 questions**, the result tables equal a direct execution (rows and columns), the SQL appears in the expander, and a chart is drawn; q08 totals = live counts; interpretation shown |
| Capacity Prediction (9) | page shows model + training range; **valid input → kW equals the prediction service**; **row persisted with the entered characteristics**; success message shows the id; **out-of-range input flagged**; **invalid input shows the service's messages, stores nothing, and raises no exception**; unticked "save" stores nothing |
| Model Performance (5) | five tabs, no errors; CV/test R², RMSE, MAE = stored metrics; comparison table has all 10 runs; at least 8 charts; limitations shown |
| Prediction History (6) | newest first, uncached; single-prediction detail; two-prediction comparison (table + chart); manufacturer filter; date filter; no errors |
| Cleanup (1) | UI-test predictions removed |

**Real-browser check:** the app was also run with `streamlit run` and driven in a browser.
- The Dashboard was inspected visually. That led to one layout fix: metric values such as "1982–2025" and "Random Forest" were being truncated.
- A prediction made through the real form returned **2,838.4 kW** and was stored as **#13** (source `streamlit`).
- The Explorer, SQL Analytics, Model Performance and History pages loaded with no exceptions or error boxes.
- Limitation: the browser pane was hidden during part of this session, so the last four pages were checked from their rendered DOM rather than from screenshots.

## 5. Notes

- **Responsive layout:** the app uses Streamlit's wide layout with columns that stack on narrow screens. Navigation is grouped into Overview, Analysis and Machine learning.
- **Interpretation text:** the written interpretations (Phases 4 and 5) were written for the current dataset and training session, and are labelled that way. The tables, metrics and charts around them are always computed live.
- **Model file needed:** a fresh clone needs the model file (`scripts/train_models.py`, about 10 minutes) before the Prediction and Model Performance pages work. Otherwise those pages show a clear message telling you to run it.
