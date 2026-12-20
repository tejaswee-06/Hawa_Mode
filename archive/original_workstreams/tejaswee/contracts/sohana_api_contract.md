# Contract: Tejaswee's route API → Sohana's Next.js frontend

## Endpoint

`POST /route/compare` (API Gateway HTTP API)

## Request

```json
{
  "origin": {"lat": 19.0544, "lon": 72.8406},
  "destination": {"lat": 19.1663, "lon": 72.8526},
  "departure_time": "2026-12-20T09:00:00+05:30",
  "mode": "drive"
}
```

Coordinates above are approximate pilot pins; confirm/snap the final pickup and drop-off points in the UI. `departure_time` is used to select the nearest common forecast timestamp available across all configured anchors. This first route API then freezes that selected snapshot for the whole route. It does not yet interpolate pollutant concentration at each edge's estimated arrival time; do not imply full time-dependent routing is implemented.

## Response fields

- `fastest_route.geometry`: GeoJSON LineString; its coordinates are `[longitude, latitude]` as required by GeoJSON.
- `cleanest_route.geometry`: GeoJSON LineString.
- `fastest_route.leaflet_positions` and `cleanest_route.leaflet_positions`: arrays of `[latitude, longitude]` pairs for React-Leaflet `Polyline`.
- Each route includes `distance_m`, `duration_s`, `duration_min`, `average_pm25_ug_m3`, `exposure_index_ug_min_m3`, `coverage_percent`, `nodes_expanded`.
- `comparison.exposure_reduction_percent`: Green exposure-index reduction vs Red, or `null` when Red exposure is zero.
- `comparison.extra_travel_time_s` and `extra_travel_time_min`: Green minus Red.
- `data_quality`: source names, valid times, sample count, model resolution and caveat.
- `assumptions`: fixed speed model, IDW power, exposure units, and snapshot behaviour.

## Frontend rendering requirements

- Red is `fastest_route`; Green is `cleanest_route`.
- Use `leaflet_positions` directly in React-Leaflet `Polyline` (`[lat, lon]`). Use `geometry.coordinates` only with GeoJSON tooling (`[lon, lat]`).
- Display travel time and distance as estimates, not live traffic ETAs.
- Call the PM2.5 metric a modelled estimate. Display the source timestamp and data-coverage percentage.
- Do not call `exposure_index_ug_min_m3` an inhaled dose or medical risk.
- If API returns a non-2xx status, show a recoverable error and do not display stale route metrics as if fresh.
