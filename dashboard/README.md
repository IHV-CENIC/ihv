# Dashboard

This directory tracks the current dashboard assets for the IHV telemetry stack:

- Thingsboard dashboard exports under `dashboard/thingsboard/`
- the InfluxDB OSS v2 API reference under `dashboard/influxdb/`
- dashboard-specific planning in `dashboard/DASHBOARD.md`

The repository stores dashboard definitions and access notes, but it does not store live
credentials.

## Current Assets

- `dashboard/thingsboard/sensors_map.json`: a Thingsboard map dashboard that plots sensor
  entities by latitude and longitude, shows hover tooltips, and drills into a detail dashboard
- `dashboard/thingsboard/soil_sensors.json`: a Thingsboard dashboard with per-sensor widgets
  for soil telemetry time series
- `dashboard/influxdb/influxdb-oss-v2-api.yml`: the upstream InfluxDB OSS v2 API reference for
  bucket, query, auth, and dashboard endpoints

## Access Checklist

Request access through the current dashboard or platform administrator. Prefer dedicated
service accounts for automation or scripted inspection.

### Thingsboard

You need:

- the base URL for the Thingsboard tenant
- a tenant or customer login with dashboard view or edit rights
- permission to export and import dashboards if you will modify JSON definitions
- access to device, asset, and entity aliases used by the live dashboards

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

## Static Review Of Exported Dashboards

The current exported dashboards show a narrow but useful telemetry slice:

- `sensors_map.json` visualizes sensor locations and hover tooltips for soil temperature, soil
  moisture, and conductivity. Marker clicks open a secondary dashboard.
- `soil_sensors.json` contains per-device time-series widgets for at least soil moisture, soil
  temperature, and conductivity readings.

These exports are enough to understand the current presentation layer, but they do not prove
which InfluxDB buckets, measurements, retention policies, or alerting rules are active in the
live environment.

## Gaps To Confirm With Live Access

- Which InfluxDB buckets and measurements feed the current dashboards?
- Are battery, signal-strength, or device-health metrics collected but not visualized?
- Do the live Thingsboard dashboards match the exported JSON snapshots in this repo?
- Are there thresholds, alarms, or notification flows that should be surfaced in future
  dashboard work?

Treat this README as the access and discovery runbook for the next dashboard pass.
