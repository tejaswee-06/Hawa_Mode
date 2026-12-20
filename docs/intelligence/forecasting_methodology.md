# 2. Forecasting methodology

**Task.** Predict PM2.5 (µg/m³) at `t+h`, h = 1…6 h, from information available at origin time `t`.

**Features** (all observed at or before `t`; machine-checked by `audit_feature_timing`): `pm25_t0`, lags 1/2/3/6 h, temperature, humidity, wind speed, wind direction (sin/cos), pressure, hour-of-day and day-of-week (sin/cos), lead time. One row per (origin, lead).

**Leakage controls.** Hourly grid rebuilt by timestamp (a gap yields NaN lags, never shifted rows) · chronological 60/20/20 split by origin time · per-row purge (train rows need `target_time < validation start`) · imputers/scalers live inside pipelines, fitted on training rows only · every model scored on identical rows · a test corrupts all future values and asserts past-origin features are unchanged.

**Missing values.** Rows with a missing target or missing persistence input are dropped and counted in the audit. Missing feature values: train-median imputation plus missing-indicator columns. Negative PM2.5 → missing. Nothing is zero-filled.

**Protocol.** (1) hyper-parameters chosen on validation only; (2) rolling-origin, expanding window, 168 h folds over the development period, refit per fold; (3) refit on train+val and score once on the untouched test block; (4) paired moving-block bootstrap (24-origin blocks, 1000 resamples) of the MAE gain vs persistence; (5) promotion gates.

**Promotion gates (declared before looking at results).** MAE gain ≥ 5 % · bootstrap 95 % CI of gain > 0 · beats persistence in ≥ 60 % of rolling folds · no lead time worse than persistence by > 2 %. Fail any → `provider_forecast` stays in production.

**Gradient boosting** runs only with ≥ 1500 training origins; Open-Meteo `past_days` (≤ 92 days ≈ 1300 train origins) normally falls short, so it is reported as skipped.

**What the target is.** For real data the "truth" is the archived provider forecast, not an observation. Skill is therefore *relative to persistence of the same product* and is never described as accuracy against reality. The native CAMS global series is 3-hourly; check how the hourly series is derived before interpreting 1 h lag structure.
