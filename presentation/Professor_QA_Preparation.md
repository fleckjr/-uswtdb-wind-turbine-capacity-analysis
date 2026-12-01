# Professor Q&A Preparation: USWTDB Final Presentation

Sudheer Barri · Database Systems · Purdue University Northwest · December 1, 2026

Every number below comes from the project reports. The main sources are `reports/phase5_ml_report.md` (ML), `reports/phase4_analytics_report.md` (SQL), `reports/ingestion_report.md` (loading) and `reports/final_submission_report.md` (tests and installation). Keep answers short: give the answer first, then the evidence, then the slide to go back to.

---

## A. Problem statement and hypotheses

**Q1. Why is this a regression problem and not classification?**
Rated capacity is a continuous number in kW, from 50 to 13,000 kW, so the model predicts a number. Treating it as classes would throw away the size of the error.

**Q2. What is the difference between rated capacity and project capacity?**
`t_cap` is the nameplate power of one turbine. `p_cap` is the total of a whole wind farm, roughly the number of turbines times `t_cap`. The target is `t_cap`. `p_cap` is excluded because it would leak the answer. State totals in SQL Q5 are sums of turbine ratings, not `p_cap`.

**Q3. Were the hypotheses decided before seeing the results?**
The selection rule (best CV R² without `t_model`) and the with/without `t_model` design were fixed in the training code before the test set was scored. The verdicts on slide 15 only report what the stored metrics show.
- H3 is reported as "supported, mixed" rather than simply supported, because the test evidence is not uniform: Decision Tree and GB improve on test with `t_model`, while RF does not.

**Q4. Is H1 really "supported", given that permutation importance is not causal?**
It is supported in the sense the hypothesis states: rotor diameter and hub height carry useful *information*.
- Shuffling rotor diameter lowers test R² by 1.055, and shuffling hub height lowers it by 0.114.
- SQL independently gives r = 0.865 between rotor diameter and capacity.

I do not claim causation. Correlated inputs (diameter, height, year) share credit between them.

---

## B. Database method

**Q5. Why is the schema in 3NF, and how did you decide on the tables?**
From functional dependencies checked on the real data:
- the county FIPS code determines the county and the state;
- the turbine model determines its manufacturer;
- project attributes depend on the project.

Rated capacity stays on `turbine` because the same model name appears with different ratings. The result is 6 core tables, 18 foreign keys, 29 CHECK constraints and 28 secondary indexes.

**Q6. USWTDB has no project ID. How do you identify projects?**
- `project_id` is a surrogate key.
- The natural key (name, year, turbine count, project capacity) is stored as `project_key`. This is a generated SHA-256 column with a UNIQUE constraint. It writes an explicit `<NULL>` marker for missing parts, so uniqueness still works when a part is NULL.
- Three name collisions more than 50 km apart in different states were split by state, which gives 1,967 projects.

**Q7. What does "idempotent ingestion" mean, and how did you prove it?**
Running the load twice gives the same database:
- staging rows carry a hash;
- only new keys are inserted;
- only changed rows are updated.

A second load of the same file reported 0 changes.

The load runs as one transaction with ROLLBACK on error, and each run is logged in `ingestion_run`.

**Q8. Why do the cleaning in SQL rather than in pandas?**
The database is the single source of truth. Cleaning there means the SQL analytics, the ML view and the app all see the same cleaned data. The steps are auditable in `sql/10_transform.sql` and `data_quality_log`. 151,652 values were cleaned, and 0 rows were rejected.

**Q9. What does MySQL do in the ML part? Does it train the model?**
No. MySQL stores and serves the data and the results:
- the training data, through `v_ml_training_set`;
- the train/test assignment of every project (`ml_split_project`);
- model runs, metrics and feature importances;
- every user prediction.

Training and prediction run in Python with scikit-learn.

**Q10. Why do views matter here?**
Each consumer gets exactly the data it needs. `v_ml_training_set` keeps only turbines with known capacity, rotor diameter, hub height and year (72,047 rows), and it does not expose the leakage columns.

---

## C. Experimental setup

**Q11. Why split by project instead of randomly by turbine?**
Turbines in one wind farm are usually identical, with the same model, rotor and hub height. A random row split would put near-copies in both train and test and overstate accuracy. The test therefore uses 335 whole projects (14,294 turbines) that never appear in training, and an SQL check confirms 0 overlap. Cross-validation is grouped by project in the same way (GroupKFold).

**Q12. What exactly was tuned, and how?**
GridSearchCV with 5-fold GroupKFold inside the 1,336 training projects, scored by R². All seeds are 42.

| Model | Fixed settings | Grid searched |
|---|---|---|
| Decision Tree | – | max_depth {10, 20, None}, min_samples_leaf {1, 10} |
| Random Forest | 200 trees, max_features 0.5 | max_depth {20, None}, min_samples_leaf {1, 5} |
| Gradient Boosting | 300 trees | max_depth {3, 5}, learning_rate {0.05, 0.1} |

The selected RF uses max_depth 20 and min_samples_leaf 5. The baseline and linear regression have no hyperparameters.

**Q13. Why such small grids?**
The grids were kept small to fit compute time; the RF fit alone took 23.7 s and GB with `t_model` took 364 s. The CV spread (sd ≈ 0.03) is already larger than the differences between the top models, so a finer grid would be unlikely to change the conclusions. A larger search is listed as future work.

**Q14. Which features were excluded, and why?**
- `p_cap`: about `p_tnum` × `t_cap`, so it leaks the target.
- `t_rsa` and `t_ttlh`: calculated from rotor diameter and hub height, so they are redundant.
- `t_model`: used only in the comparison variant for H3.

`PROHIBITED_FEATURES` in `src/wtdb/ml.py` rejects the leakage columns, and `test_ml.py` checks this.

**Q15. How are categorical variables and missing values handled?**
- Numbers: median imputation, plus standardisation for linear regression.
- Categories: imputed as "Unknown", then one-hot encoded. Rare levels share an "infrequent" column: manufacturers with fewer than 100 training turbines, and models with fewer than 20. Unseen levels map to that column at prediction time.

---

## D. Results

**Q16. Gradient Boosting has a higher test R² (0.960) than your Random Forest (0.949). Why not choose GB?**
1. **The rule was declared in advance.** The highest CV R² among models without `t_model` is RF (0.951 vs 0.946). Switching after seeing the test score would turn the test set into a selection set and bias the reported result.
2. **The CV difference is within noise.** The gap is 0.005, while the fold standard deviation is about 0.03.
3. **GB's test advantage comes from 34 offshore 13 MW turbines.** On the 14,260 onshore test turbines, RF is better on every metric:

   | Metric (onshore) | RF | GB |
   |---|---|---|
   | R² | 0.972 | 0.961 |
   | RMSE (kW) | 134.1 | 158.7 |
   | MAE (kW) | 72.7 | 94.8 |

   RF's overall MAE is also lower (80.9 vs 99.9 kW).

**Q17. Explain the difference between train, CV and test metrics.**
- **Train R²:** fit on data the model has seen. It is 0.999 for RF, which shows memorisation.
- **CV R²:** the mean over 5 folds of held-out *training* projects, used for choosing. RF: 0.951 ± 0.032.
- **Test R²:** one final score on 335 never-used projects, used for reporting. RF: 0.949.

The close agreement between CV and test (0.951 vs 0.949) supports the evaluation design.

**Q18. Isn't train R² 0.999 a sign of overfitting?**
The tree models memorise the training turbines, which is easy because many turbines are identical. The relevant measure is held-out performance, which is 0.95 on both CV and test. The gap between train and held-out scores is reported openly in the Phase 5 report.

**Q19. Why are the 13 MW offshore turbines predicted at about 9,442 kW?**
A random forest predicts averages of training targets, so it cannot predict above what it has seen. The largest offshore rating in the training projects is 11,000 kW. This is a known limitation of tree models (they don't extrapolate), and it is the main source of the 217.5 kW RMSE.

**Q20. If `t_model` raises CV R² for every algorithm, why not use it?**
Two reasons:
- The model name mostly *identifies* the rating: 89.3% of models have exactly one capacity value. That doesn't answer the research question about design characteristics.
- It generalises worse. On 870 test turbines whose model has fewer than 20 training turbines, RF *with* `t_model` has an MAE of 294.4 kW, against 240.2 kW without it. For RF, test R² also falls from 0.949 to 0.926.

The `t_model` results are reported as an upper bound for when the exact model is known.

**Q21. How reliable are the results? Did you repeat with different seeds?**
One split with seed 42 was used, plus 5-fold grouped CV. The fold standard deviation (about 0.03) is the honest measure of variability. Repeating over several seeds and adding prediction intervals is listed as future work.

**Q22. What does an R² of 0.949 mean in plain terms?**
The model explains about 95% of the variation in rated capacity across unseen projects. Typical errors:
- MAE 80.9 kW;
- 77.3% of turbines within ±100 kW;
- 93.0% within ±250 kW.

**Q23. Is Graph A made from real predictions?**
Yes. It uses the saved RF model (`models/session_002/random_forest__design.joblib`), scored on the 14,294 turbines of the test projects stored in `ml_split_project`. These are the same values that reproduce test R² 0.9488, RMSE 217.5 kW and MAE 80.9 kW. Identical turbines receive identical predictions, so the points overlap; the chart shows the distinct (actual, predicted) pairs.

---

## E. Application, testing and reproducibility

**Q24. Walk through one prediction end to end.**
Stored prediction #13 was made in Streamlit with these inputs: rotor 127 m, hub 89 m, 2021, 100 turbines, onshore, Texas.
1. The Python service validates the inputs against MySQL.
2. It loads the joblib file and checks its SHA-256 against `ml_model_run`.
3. The model predicts **2,838.4 kW**.
4. The service inserts a row in `prediction`, with the inputs, `input_json` and a foreign key to model run 14.
5. Prediction History reads that row back.

**Q25. How do you know the app uses the right model?**
- `ml_model_run` stores the model file's path and SHA-256.
- The prediction service refuses to run if the file hash, the feature list or the manifest do not match the database.
- `register_model.py` registers the shipped model into a fresh database without retraining.

**Q26. How was the project tested?**
There are 272 automated checks across five suites, all passing in development:

| Suite | Checks |
|---|---|
| pipeline | 21 |
| analytics | 66 |
| ML | 82 |
| integration | 57 |
| UI | 46 |

A clean installation was also run from a fresh copy of the committed files. It used a new virtual environment and a **new, empty MySQL 8.4 server**. In that run, the ML suite ran 28 checks and skipped the 54 that need the non-shipped models.

**Q27. Did you test the Docker setup?**
No. Docker was not available on the development machine. The Docker Compose file was reviewed but **not executed**, and the report says so. Reproducibility was verified with the clean install on a new local MySQL server instead.

**Q28. What would you do with more time?**
- Use models that can extrapolate to new, larger turbines.
- Run repeated grouped CV over several seeds, with prediction intervals.
- Execute and verify the Docker setup.
- Reload the data when new USWTDB releases come out; the idempotent pipeline supports this.

---

## Quick-reference numbers

| Item | Value |
|---|---|
| Raw rows / columns | 75,727 / 30 |
| Rows loaded / rejected / values cleaned | 75,727 / 0 / 151,652 |
| Projects (derived) | 1,967 |
| ML rows / projects | 72,047 / 1,671 |
| Train turbines / projects | 57,753 / 1,336 |
| Test turbines / projects | 14,294 / 335 |
| Selected model | Random Forest without `t_model` (model run 14, session 2) |
| CV R² (mean ± sd) | 0.9506 ± 0.0322 |
| Test R² / RMSE / MAE | 0.9488 / 217.5 kW / 80.9 kW |
| Onshore-only RF test R² | 0.972 |
| Within ±100 / ±250 / ±500 kW | 77.3% / 93.0% / 98.1% |
| Schema | 16 tables, 5 views, 18 FKs, 29 CHECKs, 28 indexes |
| Tests | 272 checks passing (development) |
