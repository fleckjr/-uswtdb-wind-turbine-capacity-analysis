# Speaker Notes: USWTDB Final Presentation

**Presenter:** Sudheer Barri · **Course:** Database Systems · **Purdue University Northwest** · **December 1, 2026**

**Planned speaking time: 16:50** (target 16–17 minutes; minimum 15). The same notes are embedded in the PowerPoint notes pane of every slide.

## Timing plan

| # | Slide | Rubric criterion | Time | Ends at |
|---|---|---|---|---|
| 1 | Title | Introduction | 0:35 | 0:35 |
| 2 | Technical Problem Statement and Motivation | Problem statement (1 pt) | 1:00 | 1:35 |
| 3 | Research Objectives and Experimental Hypotheses | Problem statement (1 pt) | 1:05 | 2:40 |
| 4 | Dataset Overview | Experimental setup (2 pts) | 0:45 | 3:25 |
| 5 | End-to-End System Architecture | Method (3 pts) · E | 0:55 | 4:20 |
| 6 | Relational Database Design and ER Diagram | Method (3 pts) · B | 1:05 | 5:25 |
| 7 | Data Ingestion, Cleaning and Transformation | Method (3 pts) · A | 0:55 | 6:20 |
| 8 | SQL Analytics and Findings | Method (3 pts) · C | 1:00 | 7:20 |
| 9 | Machine Learning Methodology | Method (3 pts) · D | 1:05 | 8:25 |
| 10 | Experimental Setup and Hyperparameter Selection | Experimental setup (2 pts) | 1:15 | 9:40 |
| 11 | Regression Model Comparison (Graph B) | Experimental results (2 pts) | 1:25 | 11:05 |
| 12 | Actual vs Predicted Capacity (Graph A) | Experimental results (2 pts) | 1:30 | 12:35 |
| 13 | Model Performance Experimental Graphs | Experimental results (2 pts) | 1:20 | 13:55 |
| 14 | Backend Integration and Streamlit Application | Method (3 pts) · E | 1:20 | 15:15 |
| 15 | Limitations, Discussion and Conclusion | Results + discussion | 1:15 | 16:30 |
| 16 | Questions and Answers | Time management (1 pt) | 0:20 | 16:50 |

**Time management tips**

- Checkpoints: finish slide 4 by about 3:25, slide 9 by about 8:25, slide 12 by about 12:35.
- If you are running late, shorten slides 4 and 7 (the numbers are on the slide); never cut slides 10–13.
- If you are early, expand on slide 12 (read two or three points off the graph) and slide 13.
- Speak at roughly 130 words per minute; each note is written for its time budget.

## Slide 1: Title  (0:35)

Good morning. I'm Sudheer Barri, and my Database Systems project is the analysis and prediction of the rated capacity of wind turbines in the United States.

I took a public 75,727-row CSV file, designed and loaded a normalised MySQL database, answered questions with SQL, and ran a controlled machine-learning experiment that predicts a turbine's rated capacity on wind projects the model has never seen.

The talk follows the rubric: problem and hypotheses, method, experimental setup, results, then conclusions.

[Transition] Let me start with the problem.

*Sources for the numbers:* reports/final_submission_report.md; reports/phase5_ml_report.md §3, §9

## Slide 2: Technical Problem Statement and Motivation  (1:00)

The scientific problem is regression: given a turbine's physical and project characteristics, estimate its rated electrical capacity in kilowatts. Regression simply means the answer is a number.

Rated capacity is the nameplate power of one turbine. Project capacity, p_cap, is the total of a whole wind farm; I never mix them. Capacity matters for energy and grid planning, and it changes fast: the average new turbine went from 907 kilowatts in 2001 to 3,574 in 2024.

Six things make it non-trivial. Ratings vary from 50 to 13,000 kilowatts. Rotor diameter correlates strongly with capacity, r = 0.865, but not linearly. There are 62 manufacturers. 3,282 turbines have no rating. The model must work on unseen projects. And, in amber, leakage: project capacity is roughly turbine count times turbine capacity, so using it would be cheating.

[Transition] From this I derived three hypotheses.

*Sources for the numbers:* reports/phase4_analytics_report.md (q03 trend, q04 r, q01 shares); reports/ingestion_report.md (-9999 count); reports/phase5_ml_report.md §1

## Slide 3: Research Objectives and Experimental Hypotheses  (1:05)

Five objectives on the left: store, load, analyse, predict and deliver. The first three are database work; the fourth is the experiment.

The experiment tests three hypotheses, fixed before looking at test results.

H1: physical characteristics like rotor diameter and hub height carry useful information about capacity. I test it with permutation importance: shuffle one input and measure how much the test score drops.

H2: non-linear tree models beat linear regression. All models get the same split and features, plus a mean baseline as a sanity check.

H3: adding the turbine model name may improve accuracy but hurt generalization to rare models. Every algorithm is trained twice, with and without t_model, and errors are split by how common the model is.

Each card names the slide with the evidence.

[Transition] First, the data.

*Sources for the numbers:* Hypotheses defined by the student; tests per reports/phase5_ml_report.md §5–§8

## Slide 4: Dataset Overview  (0:45)

The data is the US Wind Turbine Database from the ORNL Open Energy Data Portal: 75,727 turbines, 30 columns, projects from 1982 to 2025.

The target, in amber, is t_cap. Other attributes describe the design, the project, the technology and the location.

Left to right, the cards show the path to the experiment: 3,282 turbines have no rating, and the ML view keeps only turbines with known capacity, rotor diameter, hub height and year. That leaves 72,047 turbines in 1,671 projects.

On the right are the quality issues the pipeline handles: -9999 and 'missing' placeholders, state 'NA' meaning offshore waters, and no project ID.

[Transition] Now the method, starting with the architecture.

*Sources for the numbers:* reports/ingestion_report.md; docs/phase1_findings.md; reports/phase5_ml_report.md §1

## Slide 5: End-to-End System Architecture  (0:55)

The system has three layers with separate roles.

At the bottom, MySQL is the data management layer. It stores the staging data, the normalised tables, five views, and the experiment results: sessions, model runs, metrics and every user prediction. MySQL does not train the model.

In the middle, Python is the processing and ML layer: ingest.py loads data, analytics.py runs the SQL files, ml.py trains and evaluates models with scikit-learn, and prediction.py serves predictions. The trained model is a joblib file whose checksum is recorded in MySQL.

At the top, Streamlit is only the presentation layer, with six pages. It calls the Python backend; it never trains or queries directly.

[Transition] Inside the bottom layer is the database design.

*Sources for the numbers:* README.md; src/wtdb/*.py; app/views/*.py

## Slide 6: Relational Database Design and ER Diagram  (1:05)

This is the core schema from sql/01_schema.sql, in third normal form.

Turbine, in teal, is the central table; its primary key is case_id, the official turbine ID. It has three foreign keys: project, turbine model and county. Each model belongs to a manufacturer, each county to a state. Every arrow is one-to-many.

The tables come from functional dependencies checked on the real data: FIPS determines county and state, the model determines the manufacturer, and project attributes depend on the project. Capacity stays on turbine, because one model name can be sold at different ratings.

The USWTDB has no project ID, so project_id is a surrogate key and the natural key is stored as a unique SHA-256 hash, project_key.

On the right, the experiment tables are linked by foreign keys too: 18 FKs, 29 CHECK constraints and 28 indexes in total.

[Transition] How does the CSV get in?

*Sources for the numbers:* sql/01_schema.sql; information_schema.key_column_usage (18 FKs); docs/phase2_schema_design.md

## Slide 7: Data Ingestion, Cleaning and Transformation  (0:55)

Ingestion follows the path on the slide: CSV, staging, SQL transformation, normalised tables.

Python reads the CSV strictly as text, so 'NA' and -9999 aren't silently converted, and stores each row verbatim with a hash. The cleaning then runs as SQL inside MySQL: placeholders become NULL, types are cast, ranges and FIPS codes are checked, and the core tables are filled.

Four properties: missing values are explicit; a row is rejected only if a required value is invalid; the load is idempotent, so running it twice gives the same database; and it runs in one transaction with rollback, logged per run.

Results: 75,727 rows loaded, 0 rejected, 151,652 values cleaned, 1,967 projects, and a reload changed nothing.

[Transition] With relational data, SQL answers questions directly.

*Sources for the numbers:* reports/ingestion_report.md; sql/10_transform.sql; src/wtdb/ingest.py

## Slide 8: SQL Analytics and Findings  (1:00)

Each analytical question is one SQL file executed in MySQL. Because the data is relational, a question becomes joins and aggregations instead of parsing code.

The table maps question, SQL technique and result. Q1 joins three tables and groups by manufacturer: GE Wind has 47.6 percent of rated turbines. Q4 computes the Pearson correlation in SQL from averages and standard deviations: r = 0.865, the first evidence for H1. Q5 sums turbine ratings by state; Texas has 27.9 percent. I deliberately sum turbine ratings, not p_cap.

The chart is Q3, built with a view and the LAG window function: the average rating rose from 907 to 3,574 kilowatts. The code box is part of Q2, with a CTE, JOINs, GROUP BY, HAVING and RANK.

[Transition] These patterns motivate the prediction experiment.

*Sources for the numbers:* sql/analytics/q01–q08; reports/phase4_analytics_report.md

## Slide 9: Machine Learning Methodology  (1:05)

The ML pipeline has six steps.

One: data comes only from the MySQL view v_ml_training_set, 72,047 rows, which excludes leakage columns. Two: preprocessing inside a scikit-learn pipeline: median imputation, one-hot encoding of categories, and scaling for the linear model. Three: the project-level split: 80 percent of projects for training, 20 percent held out, seed 42. Four: grid search with 5-fold grouped cross-validation inside the training projects. Five: refit the best settings and score once on the held-out projects. Six: save the model with a checksum and write all metrics to MySQL.

Why split by project? Turbines in one wind farm are usually identical, so a random split would put copies on both sides and inflate the score.

On the right, excluded columns: p_cap leaks the target, swept area and tip height are derived, and t_model is only used for H3. The code rejects them.

[Transition] Now the exact setup.

*Sources for the numbers:* src/wtdb/ml.py (build_pipeline, project_split, train_session); sql/03_views.sql; reports/phase5_ml_report.md §2–§3

## Slide 10: Experimental Setup and Hyperparameter Selection  (1:15)

The key word is controlled: every model gets identical data, split, folds, seed and metrics.

Left: 72,047 turbines in 1,671 projects. Training has 57,753 turbines in 1,336 projects; the test set has 14,294 turbines in 335 other projects, and SQL confirms zero overlap. Nine design features; the variant adds t_model. CV is 5-fold GroupKFold, seed 42.

Right: hyperparameters from the training code. The baseline and linear regression have none. For trees, a small grid of depth and leaf size; for gradient boosting, depth and learning rate. The Random Forest uses 200 trees and half the features per split; CV chose depth 20 and at least 5 turbines per leaf.

R-squared is the share of variation explained; RMSE and MAE are typical errors in kilowatts, RMSE punishing large errors.

Most important, in amber: the selection rule was declared in advance: highest CV R-squared without t_model. The test set is never used to choose.

[Transition] The results.

*Sources for the numbers:* reports/phase5_ml_report.md §2–§4; src/wtdb/ml.py (model_specs, CATEGORICAL_MIN_FREQ)

## Slide 11: Regression Model Comparison (Graph B)  (1:25)

This is Graph B. The X-axis lists four algorithms, each trained twice: teal without t_model, navy with it. The Y-axis is test R-squared on the 335 unseen projects; it starts at 0.80, and the mean baseline, about zero, is in the table.

H2: without t_model, linear regression scores 0.870 and the tree models 0.941 to 0.960, with the same order in cross-validation. H2 is supported.

H3: t_model raises CV R-squared for all four algorithms, but the Random Forest's test score falls from 0.949 to 0.926. So the gain does not transfer everywhere; H3 is supported, with mixed evidence.

CV versus test: CV R-squared averages five folds of training projects and is used to choose; test R-squared is one score on unseen projects and is only reported. By the rule, Random Forest wins with CV 0.951. Gradient Boosting has higher test R-squared, 0.960, but switching after seeing the test set would make it a selection set. And the CV gap, 0.005, is far below the fold spread of about 0.03.

[Transition] Now the selected model's predictions.

*Sources for the numbers:* reports/phase5_ml_report.md §5, §8, §9 (ml_model_metric, training session 2)

## Slide 12: Actual vs Predicted Capacity (Graph A)  (1:30)

This is Graph A: actual versus predicted capacity for the selected Random Forest, using the real predictions on all 14,294 test turbines from 335 unseen projects.

The X-axis is the actual rating, the Y-axis the prediction, both in kilowatts. The dashed diagonal is perfect prediction; above it is over-prediction, below it under-prediction. Teal is onshore, amber offshore. Identical turbines overlap, so 14,294 predictions show as about a thousand markers.

The hypothesis is that the model generalizes to unseen projects. Results: CV R-squared 0.951, test R-squared 0.949, RMSE 217.5 and MAE 80.9 kilowatts. CV and test agree closely, so the evaluation is not over-optimistic. 77.3 percent of turbines are within 100 kilowatts.

The visible failure is the amber cluster: 34 offshore 13-megawatt turbines predicted at about 9,442. Trees average training values, and the largest offshore rating in training is 11 megawatts, so they can't extrapolate. For onshore turbines the hypothesis holds: R-squared 0.972.

[Transition] That cluster also explains Random Forest versus Gradient Boosting.

*Sources for the numbers:* MySQL ml_split_project + saved model random_forest__design.joblib via wtdb.model_info.test_set_predictions(14); reports/phase5_ml_report.md §7

## Slide 13: Model Performance Experimental Graphs  (1:20)

Two more experimental graphs on the same test projects.

Graph C tests H1 with permutation importance. The X-axis is the drop in test R-squared when one input is shuffled; the Y-axis lists the inputs. Shuffling rotor diameter drops R-squared by 1.055, so the model becomes worse than predicting the average. Hub height is second at 0.114. H1 is supported: physical size carries most of the information. Importance shows reliance, not causation.

Graph D explains the selection. The X-axis is the four algorithms without t_model; light bars use all test turbines, dark bars only the 14,260 onshore ones. Gradient Boosting's overall lead comes from the 34 offshore turbines; onshore, the Random Forest is better: 0.972 versus 0.961, with lower RMSE and MAE. This is a diagnostic re-scoring, not a second test set.

H3 detail: on 870 turbines of rare models, the Random Forest with t_model has a larger error, 294 versus 240 kilowatts.

[Transition] Finally, how this reaches a user.

*Sources for the numbers:* reports/phase5_ml_report.md §6, §7 (offshore table), §8 (rare-model table)

## Slide 14: Backend Integration and Streamlit Application  (1:20)

This closes the loop between database and model.

The prediction flow: one, the user fills in the form. Two, the Python service validates the inputs against MySQL: state, manufacturer and value ranges. Three, it loads the model file and checks its SHA-256 against MySQL. Four, the Random Forest predicts; Python does this, not MySQL. Five, the result is inserted into the prediction table with the inputs, the feature vector as JSON and a foreign key to the model run. Six, the history page reads it back.

The example is real row 13, made in Streamlit: 127-metre rotor, 89-metre hub, 2021, 100 turbines in Texas. Predicted: 2,838.4 kilowatts, model run 14.

The six pages, all real screenshots: Dashboard with key counts; Database Explorer for filtering; SQL Analytics running the questions live; Capacity Prediction; Model Performance, read from MySQL; and Prediction History.

[Transition] To finish, what the evidence shows.

*Sources for the numbers:* src/wtdb/prediction.py; MySQL table prediction (row 13); docs/screenshots/*.png; reports/phase7_ui_report.md

## Slide 15: Limitations, Discussion and Conclusion  (1:15)

The table is the hypothesis scorecard. H1 is supported: rotor diameter dominates, and SQL independently found r = 0.865. H2 is supported in CV and on test. H3 is supported but mixed: t_model raises CV scores, yet the Random Forest's test score falls and rare models get worse.

Conclusions: the database made the data reliable and gave SQL, ML and the app one source of truth. Design features alone predict capacity well on unseen projects: test R-squared 0.949, MAE 80.9 kilowatts. And the project split plus the pre-declared rule kept evaluation honest.

Limitations: trees can't extrapolate to 13-megawatt offshore turbines; there are only 79 offshore turbines; fold spread exceeds the gaps between top models; the data shows associations, not causes; and the Docker setup was reviewed but not executed. The clean install was verified on a new local MySQL server instead.

Future work: models that extrapolate, repeated CV with prediction intervals, and running Docker.

[Transition] Thank you.

*Sources for the numbers:* reports/phase5_ml_report.md §6–§9; reports/final_submission_report.md (Docker not run); reports/phase4_analytics_report.md

## Slide 16: Questions and Answers  (0:20)

Thank you for listening. The four boxes summarise the method, the setup, the results and the evidence, for reference during questions. Detailed answers to likely questions are in Professor_QA_Preparation.md.

*Sources for the numbers:* Summary of slides 5–15
