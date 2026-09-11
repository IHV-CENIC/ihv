"""Own ordered PurpleAir API fields shared by live requests, history, and cache validation.

Historical requests use telemetry fields only. Live requests prepend sensor metadata.
The field order is part of request URLs and the retained historical cache schema.
"""

PURPLEAIR_API_URL = "https://api.purpleair.com/v1"

HISTORICAL_FIELDS = (
    "rssi",
    "uptime",
    "humidity",
    "temperature",
    "pressure",
    "pm1.0_cf_1_a",
    "pm1.0_cf_1_b",
    "pm2.5_cf_1_a",
    "pm2.5_cf_1_b",
    "pm10.0_cf_1_a",
    "pm10.0_cf_1_b",
    "pm1.0_atm_a",
    "pm1.0_atm_b",
    "pm2.5_atm_a",
    "pm2.5_atm_b",
    "pm10.0_atm_a",
    "pm10.0_atm_b",
)

API_FIELDS = (
    "name",
    "last_seen",
    "firmware_version",
    "hardware",
    "location_type",
    "confidence",
    "channel_flags",
    "channel_state",
    *HISTORICAL_FIELDS,
)

__all__ = ["API_FIELDS", "HISTORICAL_FIELDS", "PURPLEAIR_API_URL"]
