# Speaker Notes

**Analysis and Prediction of Rated Capacity of Wind Turbines in the United States**  
Sudheer Barri · Database Systems · Purdue University Northwest · 2026

Target length: about 13–14 minutes of speaking (suggested time per slide below; it adds up to 13:30, leaving room for questions). The same notes are embedded in the PowerPoint file (View → Notes). Every number in the slides comes from the project files listed under *Sources*.

**Terms to keep straight while presenting:**

- *Turbine rated capacity* (`t_cap`, kW) is the target. *Project capacity* (`p_cap`, MW) is a whole wind farm's total and is never used as a predictor.
- *Train* scores use data the model saw; *CV* scores use held-out folds of the training projects; *test* scores use the 335 held-out projects, used once at the end.
- MySQL stores data, metrics, the split and predictions. The model is trained in Python and saved as a file.

## Slide 1: Title  (0:30)

Good morning. My project is an end-to-end, database-driven system for the US Wind Turbine Database. The focus is not only the machine-learning prediction: it is how a public CSV becomes a properly designed relational database, and how SQL analytics, a trained model and a web application are built on top of it. The three numbers on the right are real results: 75,727 turbine records loaded into MySQL, 16 tables plus 5 views, and 272 automated checks that all pass.

*Sources:* README.md; reports/final_submission_report.md (272 checks); sql/01_schema.sql + sql/03_views.sql (16 tables, 5 views)

## Slide 2: Problem Statement and Motivation  (0:45)

The research question is about association, not causation: which design and project characteristics go together with a turbine's rated capacity. Rated capacity is the turbine's nameplate power in kilowatts; it is different from project capacity, which is the total for a whole wind farm. In our own database the average new turbine grew from about 907 kW in 2001 to about 3,574 kW in 2024, so capacity is changing fast. The raw file is not analysis-ready: it has -9999 placeholders, the word 'missing', repeated text in every row and no project ID. The five objectives on the right are the structure of the whole talk.

*Sources:* docs/phase1_findings.md; MySQL view v_capacity_by_year (907 kW in 2001, 3,574 kW in 2024)

## Slide 3: Dataset Overview  (0:45)

The data comes from the US Wind Turbine Database, published through the ORNL Open Energy Data Portal. Each of the 75,727 rows is one turbine, with 30 columns. The target is t_cap, the turbine's rated capacity in kW; 3,282 turbines have no capacity, recorded as -9999. Attributes fall into four groups: turbine design, project, technology and location. Important quality issues: -9999 and the word 'missing' are placeholders; the state code 'NA' means federal offshore waters, not 'not available'; there is no project ID; and p_cap is the total capacity of the whole project, which must not be confused with turbine capacity.

*Sources:* docs/phase1_findings.md; reports/ingestion_report.md (STATE_NA_OFFSHORE = 74, TARGET_MISSING = 3,282)

## Slide 4: Why a Relational Database?  (0:50)

Why not just keep using the CSV? Five reasons. Redundancy: in the CSV, the manufacturer name and every project attribute are repeated on each turbine row; in the database there are 62 manufacturer rows and 1,967 project rows, referenced by keys. Integrity: a CSV accepts anything, while the database enforces primary and foreign keys, unique natural keys and 29 CHECK constraints. Querying: SQL with indexes and views instead of re-reading the file. Reuse: the SQL analytics, the ML pipeline and the web app all read the same tables and views, so cleaning is done once. Traceability: every load, every data-quality issue, every model result and every prediction is recorded in tables.

*Sources:* sql/01_schema.sql; reports/final_submission_report.md §4 (18 FKs, 29 CHECKs); MySQL row counts

## Slide 5: Database Design and ER Diagram  (1:05)

This is the core of the schema, taken directly from sql/01_schema.sql. The turbine table is the fact table; its primary key is case_id, the official USWTDB turbine ID. Each turbine belongs to one project, one turbine model and one county, through foreign keys. Each turbine model belongs to one manufacturer, and each county to one state. Why these tables? We checked functional dependencies on the real data: the FIPS code determines county and state, a model determines its manufacturer, and project attributes depend on the project, not the turbine. Rated capacity stays on the turbine because the same model name appears with different ratings in 35 cases. Because USWTDB has no project ID, project_id is a generated surrogate key, and the derived key of name, year, turbine count and project capacity is stored as a unique SHA-256 hash, project_key. Arrows point from the '1' side to the 'many' side.

*Sources:* sql/01_schema.sql; docs/phase2_schema_design.md (functional-dependency checks)

## Slide 6: Data Ingestion and Transformation  (0:55)

The pipeline has five stages. Python reads the CSV strictly as text, so values like 'NA' and -9999 are not silently changed, and stores every row verbatim in a staging table with a SHA-256 hash. All cleaning then happens in SQL: 27 named transformation steps convert placeholders to NULL, cast types, check ranges, validate county FIPS codes against the state, and split three project-name collisions. Core tables are then filled with insert-new-keys-only and update-only-changed-rows logic, so loading the same file twice changes nothing. Everything runs in one transaction with rollback, and each run is logged. Actual results: 75,727 rows loaded, 0 rejected, 151,652 values cleaned, 1,967 projects, and a second load changed nothing.

*Sources:* src/wtdb/ingest.py; sql/10_transform.sql (27 steps); reports/clean_install_log.txt (run results)

## Slide 7: Database Implementation  (0:45)

The database runs on MySQL 8.4 and has 16 tables in three layers. Staging and lineage tables keep the raw data and record every load. The six core tables are the normalised model from the ER diagram. Six more tables store machine-learning sessions, the project-level train/test split, model runs, metrics, feature importances and user predictions. Five views give each consumer exactly the data it needs; for example v_ml_training_set excludes the leakage columns. The schema has 18 foreign keys, 29 CHECK constraints and 28 secondary indexes. The example at the bottom is the generated, unique project key: missing values are written as an explicit '<NULL>' marker so that uniqueness works even when year or project capacity is missing.

*Sources:* sql/01_schema.sql; sql/03_views.sql; information_schema counts in reports/final_submission_report.md

## Slide 8: SQL Analytics  (1:05)

SQL is used for all descriptive analysis: eight questions, ten SQL files, each executed live in MySQL. The chart is Question 3: average rated capacity by installation year, from a view plus window functions. Capacity rose from 907 kW in 2001 to 3,574 kW in 2024 (2025 is provisional, so it is not plotted). Other findings, all from the query results: GE Wind accounts for 47.6% of turbines with known capacity and Vestas 25%; Texas holds 27.9% of total US turbine capacity, which we compute as the sum of turbine ratings, not from the project capacity column; offshore turbines average 11,418 kW against 2,169 kW onshore, but there are only 79 offshore turbines; rotor diameter correlates with capacity at r = 0.865, computed directly in SQL; the largest named project is Western Spirit with 377 turbines; and the median rating is 2,000 kW. The code box shows part of Question 2, which uses a JOIN, GROUP BY, HAVING and the RANK window function.

*Sources:* reports/phase4_analytics_report.md (Q1–Q8); sql/analytics/q02_top_manufacturers_by_capacity.sql

## Slide 9: Machine Learning Problem  (0:55)

The prediction task is regression: predict t_cap, the turbine's rated capacity in kW. The training data comes only from MySQL, through the view v_ml_training_set: 72,047 turbines in 1,671 projects that have capacity, rotor diameter, hub height and year. Nine design and project features are used. Four columns are excluded: project capacity, because it is roughly turbine count times turbine capacity, so it leaks the answer; swept area and tip height, because they are calculated from rotor diameter and hub height; and the turbine model name, which we test separately because the name usually encodes the rating. The split is by project, not by row: turbines within one wind farm are near-identical, so a random split would leak copies of the same turbine into the test set. 1,336 projects are used for training and 335 projects are held out for testing.

*Sources:* src/wtdb/ml.py (FEATURE_SETS, PROHIBITED_FEATURES); reports/phase5_ml_report.md §1–3

## Slide 10: Model Development and Comparison  (1:05)

All four required models, plus a mean baseline, were trained as scikit-learn pipelines, with and without the turbine model name. Hyper-parameters were chosen with 5-fold cross-validation grouped by project, using only the training projects. Three kinds of score: training scores are on data the model has seen, so they are optimistic; cross-validation scores are on held-out folds of the training projects; test scores are on the 335 projects that were never used until the end. The selection rule was fixed before training: highest CV R² among models without t_model. Random Forest wins with 0.951. Gradient Boosting has a higher test R², 0.960, but choosing by test score would mean using the test set for selection. And its advantage comes mostly from 34 offshore 13-megawatt test turbines: on onshore turbines only, Random Forest is better, R² 0.972 against 0.961. The gaps between the top models are smaller than the CV standard deviation of about 0.03.

*Sources:* reports/phase5_ml_report.md §4–5 and §7 (onshore-only diagnostic); docs/phase5_interpretation.md

## Slide 11: Model Results and Interpretation  (0:55)

On the 14,294 held-out turbines, the selected model has R² 0.949, RMSE 217.5 kW and MAE 80.9 kW; 77.3% of predictions are within 100 kW of the true rating, and 93% within 250 kW. Feature importance is measured by shuffling one input and seeing how much test R² drops. Rotor diameter dominates: shuffling it drops R² by more than 1, meaning the predictions become worse than simply predicting the average. Hub height and manufacturer come next. These are associations the model relies on, not causes. The actual-versus-predicted plot, taken from the application, follows the diagonal closely, except for one cluster: 34 offshore Haliade-X turbines rated 13,000 kW are predicted around 9,442 kW, because the largest offshore turbine in the training projects is 11,000 kW and a random forest cannot predict beyond the range it was trained on. Including t_model raises accuracy for common models, but it is worse for rare or unseen models, so it was not used for the selected model.

*Sources:* reports/phase5_ml_report.md §5–7; ml_feature_importance (permutation); app Model Performance page

## Slide 12: Backend Integration  (0:55)

This slide shows how the database and the model work together, and where each thing lives. MySQL does not train the model. Python reads v_ml_training_set from MySQL, splits by project, runs cross-validation and trains the models with scikit-learn. The trained Random Forest is saved as a joblib file in models/session_002; its metrics, split and feature importances are written back to MySQL tables. When a user asks for a prediction, the prediction service loads the model the database marks as selected and checks its checksum, validates the inputs against MySQL (for example the manufacturer must exist in the manufacturer table, and hub height must exceed the rotor radius), predicts with the saved pipeline, and inserts the result into the prediction table with the model run ID and the exact inputs. History can then be listed, filtered and compared.

*Sources:* src/wtdb/prediction.py; src/wtdb/model_registry.py; reports/phase6_integration_report.md

## Slide 13: Streamlit Application  (0:50)

The application is built with Streamlit and has six pages, shown here as real screenshots. The Dashboard shows database counts and the selected model's metrics, all read from MySQL. The Database Explorer filters turbines by manufacturer, state, year and capacity; filtering and paging happen in MySQL, so only one page is sent to the browser. SQL Analytics runs the eight question files live and shows the SQL, the result table and a chart. Capacity Prediction takes turbine characteristics, validates them through the prediction service, shows the kW prediction and saves it. Model Performance reads the stored metrics and shows feature importance and residuals. Prediction History lists, filters and compares saved predictions. The app contains no SQL or model logic of its own; it calls the same backend modules as the scripts and tests.

*Sources:* docs/screenshots/*.png; reports/phase7_ui_report.md

## Slide 14: Testing and Reproducibility  (0:55)

Testing was a major part of the project. There are five automated suites with 272 checks, and all of them pass in the development checkout. They are not just smoke tests: for example, the analytics tests recompute every SQL result independently from the raw CSV with pandas, and the ML tests reload the saved model and reproduce the stored test metrics. For reproducibility, I copied exactly the committed files to a new folder, created a fresh virtual environment, started a new empty MySQL server, and followed the README: create the schema, load the data, register the shipped model without retraining, predict, launch Streamlit, and run all suites. Everything passed; the 54 skipped ML checks need model files that are intentionally not shipped. To be transparent: Docker Compose has been reviewed but never executed, because Docker was not available on my machine.

*Sources:* reports/final_submission_report.md §4–5 and §7; reports/clean_install_log.txt

## Slide 15: Challenges, Limitations and Future Improvements  (0:45)

Some challenges were solved along the way: there was no project ID, so we designed a derived, hashed key; placeholders and the offshore 'NA' code are handled in SQL and counted in a data-quality log; leakage columns are excluded and tested; and the split is by project. The honest limitations: there are only 79 offshore turbines, so offshore predictions are weak, and the largest ones are under-predicted because tree models cannot extrapolate. We used one random project split, which does not test prediction of future turbines. Rare or new models are grouped into an 'infrequent' category. And Docker has not been run yet. Realistic next steps: time-based validation, better offshore coverage, running Docker with continuous integration, incremental loading of new USWTDB releases, and prediction intervals.

*Sources:* docs/phase5_interpretation.md (Limitations); reports/final_submission_report.md §8

## Slide 16: Conclusion and Q&A  (0:30)

To conclude: this project is a complete, database-driven application. Data engineering loads 75,727 rows reproducibly; a normalised MySQL design with keys and constraints is the single source of truth; SQL answers the analytical questions directly in the database; machine learning, trained in Python and evaluated on unseen projects, predicts rated capacity with a test R² of 0.949; the backend validates predictions and stores them in MySQL; and a six-page Streamlit application puts it all in front of a user. Thank you. I'm happy to take questions.

*Sources:* Summary of slides 1–15

## Likely questions

- **Why not pick Gradient Boosting, which has the higher test R²?** Choosing by test score would turn the test set into a selection set. The rule (best CV R² without `t_model`) was fixed before training. On onshore turbines Random Forest is better (R² 0.972 vs 0.961).
- **Why not use `t_model`?** 89% of turbine models have a single rating, so the name largely identifies the answer. It helps for common models but is worse for rare or unseen ones (RMSE 1,014 vs 708 kW on 870 such test turbines).
- **Is the database really used, or only the CSV?** Training data, analytics, model metrics, predictions and the app all read MySQL. The CSV is read only by the ingestion pipeline (and by tests, as an independent check).
- **How do you know loading twice does not duplicate data?** `check_pipeline.py` compares SHA-256 fingerprints of every table before and after a second load; nothing changes.
- **Has Docker been tested?** No. The Compose file was reviewed; the same steps were verified with a local MySQL 8.4.0 server from a clean copy of the repository.
