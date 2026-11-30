# Phase 5 interpretation

All numbers come from training session 2. They are stored in MySQL (`ml_model_metric`, `ml_feature_importance`) and reproduced in the tables above. They describe statistical associations in observational data, not causal effects.

### Which model performs best and why

- **Selected model: Random Forest without `t_model`** (`design` feature set).
  - CV R² 0.9506 ± 0.0322.
  - Test R² **0.9488**, RMSE **217.5 kW**, MAE **80.9 kW**.
  - 77.3% of test turbines are predicted within ±100 kW, and 93.0% within ±250 kW.
- **Selection rule:** fixed before training. It's the highest grouped-CV R² among models that don't use `t_model`. The test set played no part in the choice.
- **Why not `t_model`:** turbine model identity mostly *encodes* the rating. 89.3% of models in the training view have exactly one rated capacity. It doesn't help answer the research question about design and project characteristics.
- **Gradient Boosting has the better overall test score** (no `t_model`): test R² 0.9603 and RMSE 191.6 kW, but a higher MAE (99.9 kW) and a lower CV R² (0.9460). Two points argue against preferring it:
  - The CV gap between RF and GB (0.005) is far smaller than the fold-to-fold spread (sd ≈ 0.03). On cross-validation the two are statistically indistinguishable.
  - GB's test advantage comes almost entirely from the 34 offshore 13 MW test turbines. On the 14,260 onshore test turbines, the Random Forest is clearly better: R² 0.9724 vs 0.9613, RMSE 134.1 vs 158.7 kW, MAE 72.7 vs 94.8 kW.
- **Ranking of model families without `t_model`:** all three tree models beat linear regression (test R² 0.8696, MAE 254.6 kW), and every model beats the mean baseline (test R² −0.009). This matches the non-linear rotor–capacity relationship found in Phase 4 (q04).

### Features associated with predicted capacity

- **Rotor diameter dominates.** In the selected model, shuffling it lowers test R² by 1.055: the predictions become worse than predicting the mean. It also carries 60.0% of the impurity importance.
- **Next in importance:**
  - hub height (ΔR² 0.114)
  - manufacturer (0.062)
  - census region (0.038)
  - installation year (0.028)
  - longitude (0.026)
  - offshore flag (0.016)
  - project turbine count (0.013)
  - latitude (0.003)
- **Overall reading:** physical size is by far the strongest predictor. Manufacturer, era and location add smaller amounts of information.
- **Linear regression coefficients** (standardized inputs, other inputs held fixed): +757 kW per SD of rotor diameter and +130 kW per SD of hub height.
  - The year coefficient is *negative* (−115 kW per SD). This **doesn't** mean newer turbines are smaller (Phase 4 q03 shows the opposite). Year is strongly correlated with rotor diameter and hub height, so its *conditional* coefficient captures what's left once size is accounted for. Coefficients and importances of correlated inputs shouldn't be read one at a time.
- **Permutation importance measures what the fitted model relies on.** It doesn't measure what physically determines capacity. Correlated inputs (diameter, hub height, year, manufacturer) share or swap credit.

### With vs without `t_model`

- **CV R² rises for every algorithm with `t_model`:**
  - Linear Regression 0.824 → 0.969
  - Decision Tree 0.939 → 0.942
  - Random Forest 0.951 → 0.964
  - Gradient Boosting 0.946 → 0.967
- **Test MAE falls sharply:**
  - Random Forest 80.9 → 47.9 kW
  - Gradient Boosting 99.9 → 43.6 kW
  - Linear Regression 254.6 → 40.5 kW
  - Decision Tree 85.5 → 30.8 kW

  This is the "artificially easy" effect: for a turbine of a known, common model, the model name almost directly gives the rating.
- **The gain doesn't carry over to rare or new models.** 870 test turbines belong to models with fewer than 20 training turbines. On those, the Random Forest *with* `t_model` is **worse** than without it: MAE 294.4 vs 240.2 kW, RMSE 1,013.8 vs 708.0 kW. On common models it's better: MAE 31.9 vs 70.6 kW.
  - For Random Forest, this is why test R² *falls* when `t_model` is added (0.9488 → 0.9255) and RMSE rises (217.5 → 262.5 kW), even though CV R² rose.
- **Conclusion:** `t_model` boosts accuracy mainly by identifying the product, and it generalizes worse to unfamiliar models. The design-only model is the honest answer to the research question. The `t_model` variants are reported as an upper bound for the case where the exact turbine model is known.

### Overfitting

- **Train vs held-out gap.** The tree models fit the training data almost perfectly: train R² 1.000 (Decision Tree), 0.999 (Random Forest), 0.995 (Gradient Boosting). Their grouped-CV and test R² are 0.94–0.96.
  - The roughly 0.05 gap shows they memorize training turbines. Many turbines within a project are identical, which makes memorizing easy.
  - Fully grown trees (`max_depth=None`) were chosen by CV for the decision tree. That's acceptable here because identical turbine designs repeat across projects.
- **The held-out estimates are trustworthy.** For the selected model, CV R² (0.951) and test R² (0.949) agree closely. That's the reason for splitting by project: a random row-level split would put turbines from the same project on both sides and overstate accuracy.
- **Largest disagreement:** Linear Regression with `t_model` (CV 0.969 vs test 0.935), mostly because of the offshore test turbines. On onshore test turbines alone it reaches 0.9845.
- **CV fold spread** (sd up to about 0.03 for the tree models) shows that scores depend noticeably on which projects are held out. Differences between the top models below about 0.03 R² shouldn't be over-interpreted.

### Residual analysis (selected model)

- **No large overall bias:** the mean residual is +18.1 kW. The pattern is typical of averaging models, which pull predictions toward the middle:
  - Turbines rated 1,500–2,499 kW are slightly over-predicted (mean residual −21 to −24 kW).
  - Larger onshore turbines are under-predicted: +117.5 kW for 3,000–3,999 kW and +93.8 kW for 4,000–5,999 kW.
- **Error grows with turbine size:** MAE is 6.6–37 kW below 2,000 kW and rises to 215 kW for 4,000–5,999 kW.
- **The ten largest errors are all offshore Haliade-X turbines (13,000 kW, 220 m rotor) from one test project.**
  - They're predicted at 9,442 kW, 3,558 kW too low.
  - The largest offshore rating in the training projects is 11,000 kW, and a random forest can't predict beyond the range of values it was trained on.
  - These 34 turbines (0.24% of the test set) are the main reason the all-turbine RMSE (217.5 kW) is much higher than the onshore RMSE (134.1 kW).

### Limitations

1. **Single test split.** One project-level split (335 test projects) is reported. Test scores depend on which projects are held out, as the CV fold spread shows.
2. **Random, not time-ordered, split.** It doesn't measure how well the model predicts *future* turbines. A split that trains on older years and tests on newer ones would probably score lower, especially for new large designs.
3. **Ratings for the same rotor.** Rated capacity is a few standard ratings, and the same rotor diameter is sold at several ratings (Phase 4 q04). Without `t_model`, some error can't be removed using design variables alone.
4. **Offshore turbines.** The offshore sample is tiny (5 projects). Tree models can't extrapolate to turbines larger than any in training, so predictions for new, larger offshore turbines will be too low.
5. **Rare categories.** Rare manufacturers and models are grouped into an "infrequent" category, so predictions for them rely mainly on size, year and location.
6. **Small grids.** The hyper-parameter grids were kept small (4–6 combinations) to keep training to minutes. Larger searches might change the ranking slightly.
7. **Unknown-name groups.** "unknown …" projects are area groupings rather than real projects. They're kept as split groups, so turbines from the same unknown area stay together.
