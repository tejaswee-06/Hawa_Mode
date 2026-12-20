# Mumbai CPCB CAAQM PM2.5 observations via XKDR

## Purpose

This is the historical-observation dataset path for the Bandra West–Goregaon West MVP. It is separate from Open-Meteo's forecast archive.

## Source and attribution

- API: https://airquality.xkdr.org/
- API reference: https://airquality.xkdr.org/v1/docs
- Source networks: CPCB Continuous Ambient Air Quality Monitoring (CAAQM) stations.
- Compilation: XKDR Forum, licensed CC BY 4.0.
- Required attribution: India Air Quality Database, XKDR Forum, and CPCB CAAQM.
- Values are published as received by the monitoring networks. They may be preliminary/unvalidated; this package does not calibrate, gap-fill, or remove outliers.

## API workflow

1. `GET /v1/stations?source=cpcb_caaqm&state=Maharashtra&city=Mumbai&format=csv`
2. Select stations with coordinates inside the configured corridor envelope and within 12 km of at least one of the Bandra, Andheri, or Goregaon anchor points. If the registry includes a `parameters` field, require PM2.5 capability.
3. For each selected station and calendar year, query `GET /v1/measurements` with `station`, `parameter=PM2.5`, `source=cpcb_caaqm`, `start`, `end`, `agg=raw`, and `format=csv`.
4. Normalize CPCB timestamps as Asia/Kolkata (the API documents CPCB timestamps as Indian Standard Time).
5. Convert mg/m³ to µg/m³ if a row reports mg/m³; preserve µg/m³ as-is.
6. Aggregate duplicate station-hour readings by mean and retain a count. Negative readings are marked invalid/missing, never changed to zero.

## Private API key

Put the personal API key in the project-root `.env` file:

```text
XKDR_API_KEY=your_private_key
```

Do not commit `.env`, paste the key into chat, or include it in screenshots. `.gitignore` excludes `.env`.

## Output files

- `data/raw/xkdr_mumbai/stations_mumbai_registry.csv`
- `data/raw/xkdr_mumbai/stations_corridor_selected.csv`
- `data/raw/xkdr_mumbai/pm25_observations_raw.csv`
- `data/processed/mumbai_cpcb_pm25_hourly.csv`
- `reports/data_quality/xkdr_mumbai_quality_report.json`

The processed CSV follows Shreya's forecasting input contract (`valid_time`, `anchor_id`, `pm2_5_ug_m3`, plus the weather columns). This pollutant API extract does not provide aligned meteorological features, so the weather columns intentionally remain null. The forecaster excludes columns that are entirely missing rather than imputing synthetic weather values.

## Interpretation limits

- These are monitoring-station observations, not direct measurements for every road segment.
- A chronological station-time backtest measures predictive skill at available stations; it does not establish street-level route exposure accuracy.
- Spatial interpolation between stations is a model estimate and must show coverage/uncertainty.
- Open-Meteo may still be used for forward-looking forecasts and weather, but its archived forecast values must not be relabelled as CPCB observations.
