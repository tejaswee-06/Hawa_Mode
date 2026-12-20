"""Machine-checkable integration contracts shared with teammates (see docs/DATA_CONTRACTS.md)."""

# Every edge in graph.json / graph.graphml exposes these keys (task spec section 4).
EDGE_FIELDS = (
    "edge_id", "u", "v", "key", "geometry", "highway", "name", "oneway", "access",
    "maxspeed", "length_m", "speed_kph", "travel_time_s", "road_multiplier",
    "pm25_base_ug_m3", "pm25_edge_ug_m3", "data_quality_flag",
)

# Every normalized environmental record (S3 curated + DynamoDB) exposes these keys.
RECORD_FIELDS = (
    "schema_version", "corridor_id", "anchor_id", "source", "retrieved_at", "valid_time",
    "valid_time_utc", "latitude", "longitude", "resolved_latitude", "resolved_longitude",
    "pm2_5_ug_m3", "weather", "quality_flag", "flags", "model_domain", "model_resolution",
)

QUALITY_FLAGS = ("valid", "missing", "invalid", "stale")

DYNAMO_ITEM_FIELDS = ("PK", "SK", "pm25", "weather", "source", "retrievedAt", "expiresAt")
