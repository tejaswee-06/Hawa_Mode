# Hawa Mode PM2.5 forecasting evaluation

Created: 2026-12-19T22:23:28Z
Status: **insufficient_data**

## Data

```
{
  "anchors": 0,
  "cells": 0,
  "rows": 0
}
```

**What is needed:** No real (non-synthetic) curated PM2.5 history found. Run `python scripts/run_ml_evaluation.py --fetch-history` (needs internet; fetches Open-Meteo past_days=92) or let hourly ingestion accumulate >= 3 weeks.

## Limitations

- Target series is Open-Meteo/CAMS model output (past_days archive), not independent roadside measurements.
- CAMS global is ~45 km / 3-hourly native; hourly values include provider interpolation.
- A single corridor cell is modelled; results do not generalise to other cities.
- Weather at the origin time is used; future weather (forecast) is deliberately not used to avoid leakage.
