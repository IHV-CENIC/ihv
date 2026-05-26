# Dashboard

This directory tracks the current dashboard assets for the IHV telemetry stack:

- Thingsboard dashboard exports under `dashboard/thingsboard/`
- the InfluxDB OSS v2 API reference under `dashboard/influxdb/`
- dashboard-specific planning in `dashboard/DASHBOARD.md`

The repository stores dashboard definitions and access notes, but it does not store live
credentials.

## Current Assets

- `dashboard/device_block_map.json`: a normalized device identity map that joins the GIS sensor
  sheet's block assignments to live ThingsBoard `device_name` and `dev_eui` values, with
  lookups by device name, by dev_eui, and by block
- `dashboard/thingsboard/device_health.json`: a compact fleet-health Thingsboard dashboard
  export with battery, battery telemetry, battery voltage, RSSI, SNR, link margin, frame
  counter, and device-status charts
- `dashboard/thingsboard/VARIABLES`: a live-backed inventory of dashboard aliases, widget data
  keys, widget titles, and cross-dashboard links across the current Thingsboard tenant
- `dashboard/influxdb/influxdb-oss-v2-api.yml`: the upstream InfluxDB OSS v2 API reference for
  bucket, query, auth, and dashboard endpoints
- `dashboard/influxdb/VARIABLES`: a live-backed inventory of measurement tag keys and variable
  values for the `ihv` bucket, useful for dashboard filters, aliases, and review work

## Access Checklist

Request access through the current dashboard or platform administrator. Prefer dedicated
service accounts for automation or scripted inspection.

### Thingsboard

You need:

- the base URL for the Thingsboard tenant
- a tenant or customer login with dashboard view or edit rights
- permission to export and import dashboards if you will modify JSON definitions
- access to device, asset, and entity aliases used by the live dashboards

If you want a local handoff file, copy `dashboard/thingsboard-credentials.secret.yaml.example`
to `dashboard/thingsboard-credentials.secret.yaml`, fill in the live values, and keep the
populated `.secret.yaml` file out of git.

Thingsboard supports two practical auth paths for this repo:

- API key, which the Thingsboard docs now recommend for REST usage via
  `X-Authorization: ApiKey ...`
- username/password login through `POST /api/auth/login`, which returns JWT access and refresh
  tokens for `X-Authorization: Bearer ...`

Swagger UI does not generate that API key for you. It either reuses your current logged-in UI
session or lets you supply an existing auth value. For this repo, username/password is enough
to bootstrap a JWT for read-only inspection, so an API key is optional unless you want a
long-lived automation credential.

For the current dashboard review pass, the minimum useful Thingsboard fields are:

- `url`
- either `auth.api_key` or `auth.username` plus `auth.password`
- whether the account can export dashboards
- the dashboard IDs or names you want compared against the checked-in JSON exports

Recommended workflow:

1. Export the live dashboard JSON before editing.
2. Save the export under `dashboard/thingsboard/` with a descriptive name.
3. Make changes in the live UI only after the current JSON baseline is captured.

### InfluxDB

You need:

- the base URL for the InfluxDB OSS v2 instance
- the organization name or ID
- the bucket name or ID that backs the dashboard queries
- a read token for schema and query inspection
- a write-capable token only if you will create checks, tasks, or dashboards in InfluxDB

If you want a local handoff file, copy `dashboard/influxdb-credentials.secret.yaml.example` to
`dashboard/influxdb-credentials.secret.yaml`, fill in the live values, and keep the populated
`.secret.yaml` file out of git.

If you only have a username and password, use them to create a session via
`POST /api/v2/signin` with HTTP Basic auth. This live instance accepted that flow for read-only
inspection; the probe helper in `tmp/influxdb_inventory.py` uses it automatically when
`token_read` is not present.

Keep tokens out of git. Use environment variables, a password manager, or the team's secret
store.

The checked-in API spec explains the request and response shapes, but it does not contain the
deployment-specific URL, org, bucket, or token values.

For the current dashboard review pass, the minimum useful fields are:

- `url`
- `org` or `org_id`
- at least one dashboard bucket name
- a read token

Helpful extras if you have them:

- bucket IDs
- measurement names used by the exported dashboards
- retention policy notes
- a write token if you expect dashboard or task changes

## Safe Usage Examples

Use placeholders or environment variables instead of hard-coded secrets:

```bash
export INFLUX_URL='https://influx.example.invalid'
export INFLUX_ORG='replace-with-org'
export INFLUX_BUCKET='replace-with-bucket'
export INFLUX_TOKEN='replace-with-token'

curl --request GET "$INFLUX_URL/api/v2/buckets?org=$INFLUX_ORG" \
  --header "Authorization: Token $INFLUX_TOKEN"

curl --request POST "$INFLUX_URL/api/v2/query?org=$INFLUX_ORG" \
  --header "Authorization: Token $INFLUX_TOKEN" \
  --header 'Content-Type: application/vnd.flux' \
  --header 'Accept: application/csv' \
  --data 'from(bucket: "'"$INFLUX_BUCKET"'" ) |> range(start: -7d) |> limit(n: 10)'
```

For Thingsboard, sign in through the live UI, confirm you can open the dashboard, and export a
fresh JSON snapshot before changing widgets, datasources, or aliases.

If you prefer not to rely on Swagger for the first hop, `tmp/thingsboard_inventory.py` reads
`dashboard/thingsboard-credentials.secret.yaml`, logs in with either API key or
username/password, confirms the current user through `/api/auth/user`, and lists dashboards via
`/api/tenant/dashboards`.

If you are using the REST API directly, prefer an API key header:

```bash
export TB_URL='https://thingsboard.example.invalid'
export TB_API_KEY='replace-with-api-key'

curl --request GET "$TB_URL/api/auth/user" \
  --header "X-Authorization: ApiKey $TB_API_KEY"
```

If you only have username/password, exchange them for a JWT first:

```bash
export TB_URL='https://thingsboard.example.invalid'

curl --request POST "$TB_URL/api/auth/login" \
  --header 'Content-Type: application/json' \
  --data '{"username":"replace-with-login", "password":"replace-with-password"}'
```

Then take the returned `token` value and use it as:

```text
X-Authorization: Bearer YOUR_JWT_TOKEN
```

If you open Swagger UI after logging into the normal Thingsboard web UI, it can also reuse that
browser session automatically.

## Current Dashboard Baselines

Earlier notes referenced `dashboard/thingsboard/sensors_map.json` and
`dashboard/thingsboard/soil_sensors.json`, but those exports are no longer checked into
`dashboard/thingsboard/`.

This pass instead used a fresh live `Soil Sensors` export at `tmp/soil_sensors_live.json` to
confirm the repeated `system.line_chart` schema, direct-device datasources, and layout state
that ThingsBoard expects.

The tracked output of that review is now `dashboard/thingsboard/device_health.json`, which
stages a compact operations dashboard for fleet battery, uplink quality, and device-health
telemetry.

## Device Block Mapping

`dashboard/device_block_map.json` is the current normalized join between vineyard block labels
and telemetry-facing device identifiers.

It is generated by `tmp/generate_device_block_map.py`, which reads `GIS/IHV Sensors.csv` for
block, label, and slope assignments and live ThingsBoard device attributes for canonical
`device_name` and `dev_eui` values. The artifact exposes:

- `by_device_name` for dashboard builders who already have ThingsBoard or InfluxDB device names
- `by_dev_eui` for joins against LoRaWAN-oriented telemetry or raw device attributes
- `by_block` for grouping widgets or labels by vineyard block when laying out dashboards
- `unresolved` for placeholder GIS rows or devices that are not currently represented in the
  live tenant

This avoids re-parsing the GIS sheet or manually reconciling short EUI suffixes every time a
dashboard needs block-aware grouping.

To add that block metadata into ThingsBoard itself, write it as `SERVER_SCOPE` device
attributes.

The repo now includes `tmp/sync_thingsboard_device_blocks.py`, which reads
`dashboard/device_block_map.json`, matches live ThingsBoard devices by canonical `device_name`,
and prepares these attributes for each matched device:

- `block`
- `block_kind`
- `label` (display name for dashboard legends; omitted if blank)
- `slope` (`upslope`/`downslope`; omitted if unset)
- `gis_device_name`
- `block_resolution`
- `block_source`

Recommended workflow:

1. Preview the write plan first:

```bash
python3 tmp/sync_thingsboard_device_blocks.py
```

2. Confirm the matched and unmatched devices look correct.

3. Apply the updates to the live tenant:

```bash
python3 tmp/sync_thingsboard_device_blocks.py --apply
```

Under the hood, the script uses the ThingsBoard Attributes API endpoint:

```text
POST /api/plugins/telemetry/DEVICE/{deviceId}/attributes/SERVER_SCOPE
```

The current dry run matches 19 devices from the GIS-backed map and leaves 7 live devices
untouched because they are not in `dashboard/device_block_map.json`.

## Gaps To Confirm With Live Access

- Which InfluxDB buckets and measurements feed the current dashboards?
- Are battery, signal-strength, or device-health metrics collected but not visualized?
- Do the live Thingsboard dashboards match the exported JSON snapshots in this repo?
- Are there thresholds, alarms, or notification flows that should be surfaced in future
  dashboard work?

Treat this README as the access and discovery runbook for the next dashboard pass.

## Live InfluxDB Findings

The live InfluxDB review on 2026-05-22 confirmed the following:

- base URL: `https://nrp-thingsboard-influxdb.nrp-nautilus.io`
- organization: `Iron Horse Vineyards`
- org ID: `ca58d1c1f7b18b27`
- auth bootstrap: username/password can create a short-lived session cookie through
  `POST /api/v2/signin`

### Buckets And Retention

- `_monitoring`: 7-day retention, currently showing the `write_errors` measurement
- `_tasks`: 3-day retention, no measurements returned in the current probe window
- `ihv`: no retention expiry, primary dashboard data bucket

### Confirmed Measurement Coverage

The exported Thingsboard dashboards align with live `ihv` measurements for:

- soil moisture: `device_frmpayload_data_water_SOIL` and `..._SOIL1` through `..._SOIL4`
- soil temperature: `device_frmpayload_data_temp_SOIL` and `..._SOIL1` through `..._SOIL4`
- soil conductivity: `device_frmpayload_data_conduct_SOIL` and `..._SOIL1` through `..._SOIL4`
- air and ambient telemetry: `device_frmpayload_data_co2`, `device_frmpayload_data_humidity`,
  `device_frmpayload_data_temperature`, and `device_frmpayload_data_pressure`

### Metrics Not Obviously Surfaced In Current Exports

The live `ihv` bucket also exposes metrics that do not appear to be primary widgets in the
current exports:

- battery and power: `device_frmpayload_data_BAT`, `device_frmpayload_data_BatV`,
  `device_frmpayload_data_battery`, `device_status_battery_level`
- uplink quality: `device_status_margin`, `device_uplink` with `rssi`, `snr`, and `f_cnt`
- device and payload metadata: firmware, hardware, payload version, node type, sensor model,
  error/status, and message-level decoded payload fields

These metrics now back `dashboard/thingsboard/device_health.json`, a new operations-focused
dashboard export with fleet-wide charts for battery level, raw battery telemetry, battery
voltage, RSSI, SNR, link margin, frame counter, and device status.

### Confirmed Dashboard Variable Keys

The current `ihv` bucket exposes stable tag-based variable dimensions that are useful for
dashboard filters and aliasing:

- `application_name`
- `dev_eui`
- `device_name`
- `f_port`
- `device_uplink` also adds `dr` and `frequency`

The full live-backed measurement-by-measurement value inventory is tracked in
`dashboard/influxdb/VARIABLES`.

### Thingsboard Probe Artifacts

The last redacted live inventory reports are stored at `tmp/influxdb_inventory.json` and
`tmp/influxdb_variables.json`. The human-readable variable inventory checked into this repo is
`dashboard/influxdb/VARIABLES`.

## Live Thingsboard Findings

The live Thingsboard review on 2026-05-22 confirmed the following:

- normalized base URL: `http://thingsboard.nrp-nautilus.io:8080`
- auth bootstrap: username/password login through `POST /api/auth/login` returns a JWT that is
  sufficient for REST inspection
- current authority: `TENANT_ADMIN`
- live dashboard count: 7

### Live Dashboards

- `Water Sensors`
- `SenseCAP CO2 Sensors`
- `SE0X Soil Sensors`
- `Sensors Map`
- `Weather Station`
- `Milesight CO2 Sensors`
- `Soil Sensors`

### Export Alignment

- the checked-in `dashboard/thingsboard/sensors_map.json` export title matches the live
  `Sensors Map` dashboard
- the checked-in `dashboard/thingsboard/soil_sensors.json` export title matches the live
  `Soil Sensors` dashboard
- the `Sensors Map` export still links to the live `Soil Sensors` dashboard ID
  `e25ef350-b06e-11f0-8a8d-81884817a768`

### Confirmed Dashboard Variables And Aliases

The live Thingsboard dashboard definitions currently expose:

- two explicit entity aliases on `Sensors Map`: `SE01-LS-1` and `SE01-LS-2`
- shared timeseries widget keys for soil, weather, CO2, and power telemetry, including
  `data_water_SOIL*`, `data_temp_SOIL*`, `data_conduct_SOIL*`, `data_co2`, `data_humidity`,
  `data_pressure`, `data_temperature`, `data_BatV`, and weather keys such as `Precipitation`,
  `Solar`, `windDirection`, and `windSpeed`
- map attribute keys `latitude`, `longitude`, and the currently misspelled live key `longitute`
- cross-dashboard links from `Sensors Map` into `Water Sensors`, `SenseCAP CO2 Sensors`,
  `SE0X Soil Sensors`, `Weather Station`, `Milesight CO2 Sensors`, and `Soil Sensors`

The full live-backed inventory is tracked in `dashboard/thingsboard/VARIABLES`.

### Probe Artifact

The last redacted live Thingsboard inventory reports are stored at
`tmp/thingsboard_inventory.json` and `tmp/thingsboard_variables.json`. The human-readable
dashboard variable inventory checked into this repo is `dashboard/thingsboard/VARIABLES`.

The remaining Thingsboard comparison work is to export fresh live JSON and diff the full
payloads against the checked-in snapshots.
