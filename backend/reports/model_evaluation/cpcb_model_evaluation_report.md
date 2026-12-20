# Hawa Mode - real CPCB PM2.5 forecaster: model evaluation report

> **Observed CPCB data.** Values are CAAQM monitoring-station readings as published (XKDR India Air Quality Database, CC BY 4.0 - attribute XKDR Forum and CPCB CAAQM); they may be preliminary/unvalidated. This is a chronological backtest at monitoring stations, **not** validation of roadside or route-level exposure. Weather columns are empty in this extract and were not fabricated.

## Decision

- Best model selected on validation: **`hist_gradient_boosting`**
- Production promotion: **PASSED - promoted**
- hist_gradient_boosting passed all 10 pre-registered gates (validation, one-shot test, bootstrap, rolling-origin, per-station, time-of-day, seasonal baseline).
- Only the candidate selected on validation is eligible; test data were used once and never for selection.
- Evaluation is for KNOWN stations over FUTURE time. The station-held-out diagnostic is informational.

### Pre-registered gates (candidate only)

| gate | result | detail |
|---|---|---|
| validation_mae_gain_each_horizon | PASS | >= 2.0% at every horizon; observed {'1': 6.55, '2': 9.99, '3': 13.52, '4': 16.27, '5': 18.58, '6': 20.39} |
| validation_rmse_not_worse_each_horizon | PASS | observed {'1': 6.54, '2': 10.62, '3': 14.52, '4': 17.15, '5': 19.48, '6': 21.0} |
| test_mae_gain_pooled | PASS | >= 5.0% pooled over horizons; observed 17.43% |
| test_mae_gain_each_horizon | PASS | >= 2.0% at every horizon; observed {'1': 6.96, '2': 11.37, '3': 15.39, '4': 18.59, '5': 21.09, '6': 23.0} |
| test_rmse_not_worse_each_horizon | PASS | observed {'1': 4.64, '2': 9.68, '3': 13.71, '4': 16.86, '5': 19.04, '6': 20.66} |
| bootstrap_ci_excludes_zero_each_horizon | PASS | 95% day-block bootstrap CI lower bound of MAE gain > 0; observed {'1': 0.2551, '2': 0.6274, '3': 1.0244, '4': 1.3863, '5': 1.6957, '6': 1.9777} |
| rolling_origin_fold_wins_each_horizon | PASS | candidate beats persistence in >= 80% of 5 folds at every horizon; observed {'1': '5/5', '2': '5/5', '3': '5/5', '4': '5/5', '5': '5/5', '6': '5/5'} |
| stations_not_worse_than_persistence | PASS | <= 20% of stations worse at every horizon; observed {'1': 0.0435, '2': 0.0, '3': 0.0, '4': 0.0, '5': 0.0, '6': 0.0} |
| time_windows_not_degraded | PASS | no IST time-of-day window (00-06, 06-12, 12-18, 18-24) is worse than persistence at any horizon; worst window gain 5.01% |
| beats_seasonal_persistence_each_horizon | PASS | MAE below 24h seasonal persistence at every horizon |

## Test block: MAE / RMSE by horizon (ug/m3)

Identical rows for every model (origin value, target and 24h-seasonal baseline all observed). Lower is better.

| horizon | persistence MAE / RMSE | seasonal_persistence MAE / RMSE | ridge MAE / RMSE | hist_gradient_boosting MAE / RMSE | hist_gradient_boosting_pooled MAE / RMSE | random_forest MAE / RMSE |
|---|---|---|---|---|---|---|
| +1h | 3.99 / 10.77 | 9.20 / 19.36 | 4.23 / 10.47 | 3.71 / 10.27 | 4.06 / 9.94 | 3.92 / 10.43 |
| +2h | 5.94 / 14.98 | 9.19 / 19.32 | 6.01 / 13.66 | 5.26 / 13.53 | 5.47 / 12.95 | 5.59 / 13.60 |
| +3h | 7.14 / 17.02 | 9.18 / 19.26 | 6.88 / 14.86 | 6.04 / 14.69 | 6.25 / 14.21 | 6.51 / 14.75 |
| +4h | 8.04 / 18.42 | 9.17 / 19.21 | 7.48 / 15.46 | 6.55 / 15.32 | 6.78 / 14.92 | 7.09 / 15.38 |
| +5h | 8.76 / 19.36 | 9.19 / 19.34 | 7.91 / 15.92 | 6.91 / 15.67 | 7.19 / 15.42 | 7.53 / 15.82 |
| +6h | 9.31 / 20.15 | 9.19 / 19.32 | 8.19 / 16.16 | 7.17 / 15.99 | 7.54 / 15.84 | 7.90 / 16.17 |
| pooled | 7.19 / 17.06 | 9.19 / 19.30 | 6.77 / 14.54 | 5.93 / 14.37 | 6.21 / 14.01 | 6.42 / 14.48 |

### MAE improvement over persistence (%, test)

| horizon | seasonal_persistence | ridge | hist_gradient_boosting | hist_gradient_boosting_pooled | random_forest |
|---|---|---|---|---|---|
| +1h | -130.71 | -6.09 | 6.96 | -1.78 | 1.81 |
| +2h | -54.73 | -1.15 | 11.37 | 7.9 | 5.79 |
| +3h | -28.47 | 3.67 | 15.39 | 12.46 | 8.86 |
| +4h | -14.08 | 7.01 | 18.59 | 15.7 | 11.88 |
| +5h | -4.88 | 9.71 | 21.09 | 17.93 | 14.05 |
| +6h | 1.23 | 12.02 | 23.0 | 18.95 | 15.09 |
| pooled | -27.85 | 5.72 | 17.43 | 13.59 | 10.72 |

### R2 (test) for `hist_gradient_boosting` vs persistence

| horizon | hist_gradient_boosting | persistence |
|---|---|---|
| +1h | 0.8383 | 0.8222 |
| +2h | 0.7194 | 0.656 |
| +3h | 0.6698 | 0.5564 |
| +4h | 0.6397 | 0.4787 |
| +5h | 0.6245 | 0.427 |
| +6h | 0.6092 | 0.3792 |

### Bootstrap (paired day-block) MAE gain vs persistence, ug/m3

| horizon | mean gain | 95% CI |
|---|---|---|
| +1h | 0.2778 | [0.2551, 0.3012] |
| +2h | 0.6749 | [0.6274, 0.7223] |
| +3h | 1.1 | [1.0244, 1.1678] |
| +4h | 1.4949 | [1.3863, 1.612] |
| +5h | 1.8481 | [1.6957, 1.9831] |
| +6h | 2.141 | [1.9777, 2.3241] |

## Validation search (bounded grid; train -> validation)

| model | config | mean val MAE | +1h | +2h | +3h | +4h | +5h | +6h |
|---|---|---|---|---|---|---|---|---|
| ridge@alpha=0.1 | {"alpha": 0.1} | 7.3305 | 4.4533 | 6.421 | 7.421 | 8.1243 | 8.6229 | 8.9407 |
| ridge@alpha=10 | {"alpha": 10.0} | 7.3306 | 4.4532 | 6.421 | 7.421 | 8.1244 | 8.623 | 8.9409 |
| ridge@alpha=100 | {"alpha": 100.0} | 7.3312 | 4.453 | 6.4207 | 7.4211 | 8.1253 | 8.6244 | 8.9426 |
| ridge@alpha=1000 | {"alpha": 1000.0} | 7.3406 | 4.453 | 6.4227 | 7.4267 | 8.1382 | 8.6409 | 8.9621 |
| hgb_l2_fast | {"loss": "squared_error", "learning_rate": 0.1, "max_iter": 150, "max_leaf_nodes": 31, "min_samples_leaf": 200, "l2_regularization": 1.0} | 6.6478 | 3.9601 | 5.7577 | 6.7155 | 7.3928 | 7.8617 | 8.1993 |
| hgb_l1_fast | {"loss": "absolute_error", "learning_rate": 0.1, "max_iter": 150, "max_leaf_nodes": 31, "min_samples_leaf": 200, "l2_regularization": 1.0} | 6.4537 | 3.8422 | 5.5855 | 6.5294 | 7.1862 | 7.6375 | 7.9415 |
| hgb_l2_deep | {"loss": "squared_error", "learning_rate": 0.06, "max_iter": 300, "max_leaf_nodes": 63, "min_samples_leaf": 300, "l2_regularization": 5.0} | 6.6087 | 3.9366 | 5.7177 | 6.6779 | 7.3252 | 7.8293 | 8.1656 |
| hgb_pooled | {"loss": "squared_error", "learning_rate": 0.08, "max_iter": 250, "max_leaf_nodes": 63, "min_samples_leaf": 300, "l2_regularization": 3.0} | 6.7111 | 4.3158 | 5.8615 | 6.7716 | 7.3666 | 7.8044 | 8.1468 |
| random_forest | {"n_estimators": 60, "max_depth": 14, "min_samples_leaf": 40, "max_features": 0.5, "train_stride": 6} | 6.8744 | 4.0232 | 5.9075 | 6.933 | 7.6374 | 8.1625 | 8.5826 |

### One pooled multi-horizon model vs separate per-horizon models (HistGradientBoosting)

| horizon | val pooled | val per-horizon | test pooled | test per-horizon |
|---|---|---|---|---|
| +1h | 4.3158 | 3.8422 | 4.0604 | 3.7114 |
| +2h | 5.8615 | 5.5855 | 5.4686 | 5.2628 |
| +3h | 6.7716 | 6.5294 | 6.2545 | 6.0448 |
| +4h | 7.3666 | 7.1862 | 6.7797 | 6.5473 |
| +5h | 7.8044 | 7.6375 | 7.1908 | 6.9133 |
| +6h | 8.1468 | 7.9415 | 7.5433 | 7.1659 |

## Rolling-origin evaluation (retrained per fold)

expanding window; each fold retrained on every row whose labels end before the fold starts; folds partition the test period.

| fold | period | train rows | hist_gradient_boosting gain +1h (%) | hist_gradient_boosting gain +2h (%) | hist_gradient_boosting gain +3h (%) | hist_gradient_boosting gain +4h (%) | hist_gradient_boosting gain +5h (%) | hist_gradient_boosting gain +6h (%) |
|---|---|---|---|---|---|---|---|---|
| 1 | 2025-06-23 to 2025-10-01 | 771951 | 7.11 | 11.91 | 15.75 | 18.88 | 21.15 | 23.13 |
| 2 | 2025-10-01 to 2026-01-09 | 822524 | 7.8 | 11.49 | 15.71 | 19.34 | 22.08 | 24.6 |
| 3 | 2026-01-09 to 2026-04-19 | 868987 | 6.59 | 10.61 | 14.3 | 16.71 | 18.92 | 20.22 |
| 4 | 2026-04-19 to 2026-07-28 | 917881 | 7.51 | 13.43 | 17.68 | 21.32 | 24.01 | 25.92 |
| 5 | 2026-07-29 to 2026-11-08 | 965135 | 6.74 | 11.03 | 15.3 | 18.51 | 20.73 | 22.26 |

Fold wins vs persistence: +1h 5/5, +2h 5/5, +3h 5/5, +4h 5/5, +5h 5/5, +6h 5/5

## Station diagnostics

| horizon | eligible stations | worse than persistence | stations |
|---|---|---|---|
| +1h | 23 | 1 | site_5807 |
| +2h | 23 | 0 | - |
| +3h | 23 | 0 | - |
| +4h | 23 | 0 | - |
| +5h | 23 | 0 | - |
| +6h | 23 | 0 | - |

Per-station MAE at every horizon is in `real_cpcb_station_metrics.csv`.

### Time-of-day windows (IST, by forecast origin): MAE gain vs persistence (%)

| window | +1h | +2h | +3h | +4h | +5h | +6h |
|---|---|---|---|---|---|---|
| 00-06 | 8.23 | 12.33 | 15.29 | 18.34 | 20.61 | 21.63 |
| 06-12 | 5.01 | 8.33 | 12.2 | 15.56 | 18.21 | 20.55 |
| 12-18 | 7.75 | 12.28 | 15.82 | 18.91 | 21.4 | 23.34 |
| 18-24 | 7.03 | 12.77 | 18.43 | 21.7 | 24.24 | 26.42 |

### By current PM2.5 level (known at origin): MAE gain vs persistence (%)

| current PM2.5 (ug/m3) | +1h | +2h | +3h | +4h | +5h | +6h |
|---|---|---|---|---|---|---|
| <30 | 5.66 | 8.78 | 11.9 | 14.56 | 16.51 | 17.97 |
| 30-60 | 7.18 | 10.61 | 14.11 | 16.79 | 18.84 | 20.22 |
| 60-120 | 9.63 | 14.75 | 19.41 | 23.57 | 27.15 | 30.15 |
| >=120 | 7.48 | 24.97 | 38.01 | 45.22 | 52.18 | 56.07 |

## Station-held-out diagnostic (transfer to unseen monitoring stations)

Held-out stations: site_5399, site_5402, site_5413, site_5810, site_5814, site_5961. Model: hist_gradient_boosting (hgb_l1_fast), station id NOT used. Informational - production use is known stations over future time.

| horizon | unseen-station MAE | persistence MAE | gain (%) | candidate MAE (stations seen in training) |
|---|---|---|---|---|
| +1h | 3.8502 | 4.0941 | 5.96 | 3.7938 |
| +2h | 5.5844 | 6.1769 | 9.59 | 5.4768 |
| +3h | 6.4812 | 7.5401 | 14.04 | 6.3576 |
| +4h | 7.0732 | 8.5741 | 17.51 | 6.9271 |
| +5h | 7.516 | 9.4304 | 20.3 | 7.3527 |
| +6h | 7.7815 | 10.0499 | 22.57 | 7.596 |

## Data audit

- Rows: 1,014,046; stations: 28; period 2020-01-01 00:00:00+05:30 to 2026-11-08 23:00:00+05:30 (IST)
- Duplicate station-time rows: 0; missing PM2.5: 0; negative: 0; zero: 69
- PM2.5 min/max: 0.0 / 1000.0 ug/m3; rows >= 500: 655; rows at the 1000 ug/m3 value: 2 (all kept)
- Missing hourly slots inside station ranges (left missing): 211,777
- Weather available: False - excluded
- Exclusions: none of the observed rows were removed. Origin rows with no observed PM2.5 are not usable; target rows with no observed future value are dropped per horizon and counted.

## Limitations

- Forecasts are for **monitoring stations**, not for road segments. The routing/exposure layer must keep its own spatial estimate, coverage and uncertainty warnings.
- The model never changes A* route rankings or bypasses the deterministic fallback.
- CPCB values are as-published and may be preliminary; 1000 ug/m3 readings look like an instrument cap and were kept.
- Station coverage is uneven (62-96% of hours); 11 stations start only in 2023.
- No weather inputs: the dataset has none and none were fabricated.

## Figures

![forecast_model_comparison](../figures/forecast_model_comparison.png)
![forecast_mae_by_lead](../figures/forecast_mae_by_lead.png)
![forecast_improvement_by_horizon](../figures/forecast_improvement_by_horizon.png)
![forecast_actual_vs_predicted_lead1h](../figures/forecast_actual_vs_predicted_lead1h.png)
![forecast_actual_vs_predicted_lead6h](../figures/forecast_actual_vs_predicted_lead6h.png)
![forecast_scatter_actual_vs_predicted](../figures/forecast_scatter_actual_vs_predicted.png)
![forecast_rolling_origin_mae](../figures/forecast_rolling_origin_mae.png)
![forecast_station_gain_h3](../figures/forecast_station_gain_h3.png)
