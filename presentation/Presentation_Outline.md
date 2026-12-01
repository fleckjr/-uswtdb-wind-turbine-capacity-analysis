# Presentation Outline: USWTDB Final Presentation

Analysis and Prediction of Rated Capacity of Wind Turbines in the United States · Sudheer Barri · Database Systems · Purdue University Northwest · December 1, 2026

16 slides, 16:9, planned time 16:50. File: `USWTDB_Final_Presentation.pptx` (fully editable; native charts and shapes).

## Rubric coverage

| Criterion (points) | Slides |
|---|---|
| Technical/scientific problem statement (1) | 2, 3 |
| Method (3) | 5 architecture, 6 database (B), 7 ingestion (A), 8 SQL analytics (C), 9 ML pipeline (D), 14 application (E) |
| Experimental setup (2) | 4 data, 9 split and leakage, 10 setup and hyperparameters |
| Experimental results (2) | 11 Graph B, 12 Graph A, 13 Graphs C–D, 15 hypothesis verdicts |
| Time management (1) | per-slide timing plan in Speaker_Notes.md; 16:50 planned |

## Slides

| # | Title | Key message | Rubric | Time |
|---|---|---|---|---|
| 1 | Title | Problem → method → setup → results → conclusions for USWTDB rated-capacity prediction | Introduction | 0:35 |
| 2 | Technical Problem Statement and Motivation | Regression: estimate t_cap (kW) from turbine and project characteristics; six sources of difficulty | Problem statement (1 pt) | 1:00 |
| 3 | Research Objectives and Experimental Hypotheses | Five objectives; H1 physical features, H2 trees vs linear, H3 t_model accuracy vs generalization | Problem statement (1 pt) | 1:05 |
| 4 | Dataset Overview | 75,727 turbines × 30 columns → 72,047 modelling rows in 1,671 projects | Experimental setup (2 pts) | 0:45 |
| 5 | End-to-End System Architecture | MySQL = data management, Python = ML training/prediction, Streamlit = presentation | Method (3 pts) · E | 0:55 |
| 6 | Relational Database Design and ER Diagram | Six 3NF core tables with PK/FK/UK; ML tables linked by FKs | Method (3 pts) · B | 1:05 |
| 7 | Data Ingestion, Cleaning and Transformation | CSV → staging → SQL transform → normalised tables; idempotent, transactional | Method (3 pts) · A | 0:55 |
| 8 | SQL Analytics and Findings | Questions → JOIN/GROUP BY/CTE/window SQL in MySQL → findings (r = 0.865, trend, shares) | Method (3 pts) · C | 1:00 |
| 9 | Machine Learning Methodology | MySQL view → preprocessing → project split → grouped CV → train/evaluate → saved model | Method (3 pts) · D | 1:05 |
| 10 | Experimental Setup and Hyperparameter Selection | Exact counts, features, folds, grids and the pre-declared CV selection rule | Experimental setup (2 pts) | 1:15 |
| 11 | Regression Model Comparison (Graph B) | Trees beat linear (H2 supported); t_model raises CV but not RF test (H3); RF chosen by CV rule | Experimental results (2 pts) | 1:25 |
| 12 | Actual vs Predicted Capacity (Graph A) | Real test predictions hug y = x; CV 0.951 vs test 0.949; offshore 13 MW under-predicted | Experimental results (2 pts) | 1:30 |
| 13 | Model Performance Experimental Graphs | H1 supported by permutation importance; onshore-only scores explain RF vs GB; t_model hurts rare models | Experimental results (2 pts) | 1:20 |
| 14 | Backend Integration and Streamlit Application | Six-step prediction flow ending in a MySQL row; six app pages | Method (3 pts) · E | 1:20 |
| 15 | Limitations, Discussion and Conclusion | H1 and H2 supported, H3 supported with mixed test evidence; limitations and future work | Results + discussion | 1:15 |
| 16 | Questions and Answers | Recap of method, setup, results and evidence | Time management (1 pt) | 0:20 |

## Experimental graphs (all from real project results)

- **Graph A (slide 12):** actual vs predicted, selected Random Forest, all 14,294 test turbines from `ml_split_project` scored with `models/session_002/random_forest__design.joblib` (reproduces test R² 0.9488, RMSE 217.5 kW, MAE 80.9 kW).
- **Graph B (slide 11):** test R² of 4 algorithms × with/without `t_model` (reports/phase5_ml_report.md §5).
- **Graph C (slide 13):** permutation importance of the selected model (§6).
- **Graph D (slide 13):** test R² all vs onshore-only for models without `t_model` (§7).
- Supporting: Q3 capacity trend (slide 8, reports/phase4_analytics_report.md).
