# PurpleAir Telemetry

The vineyard PurpleAir sensor is a Wi-Fi device, so it cannot enter the LoRaWAN-native
ChirpStack device path. The current local diagnostic endpoint is `http://192.168.1.32/json`;
identify it by `SensorId` `48:e7:29:7e:6a:1c` and hostname `PurpleAir-6a1c` rather than
assuming the DHCP address is permanent. The maintained integration polls PurpleAir's real-time
API every ten minutes and writes the same source-timestamped canonical record to:

- a dedicated `PurpleAir IHV` ThingsBoard device using its device-scoped access token; and
- the existing InfluxDB `ihv` bucket as measurement `purpleair`, using a token restricted to
  writes on that bucket.

Both writes are idempotent at the source timestamp. If one sink is temporarily unavailable, the
collector still attempts the other and the next bounded CronJob run resumes collection.

## Public ThingsBoard dashboard

`PurpleAir — Iron Horse Vineyards` is a public, read-only ThingsBoard dashboard backed directly
by the dedicated `PurpleAir IHV` device and the proximal ATMOS 41 reference station. Its seven
charts show PM1.0, PM2.5, and PM10 atmospheric estimates with independent A/B channels; raw and
estimated-ambient temperature and humidity beside the ATMOS 41 readings; pressure; and current
sensor confidence. The derived PurpleAir lines apply the vendor's generalized simple
corrections of `temperatureF - 8°F` and `humidityPct + 4` percentage points, capped at 100%.
The default view averages into 30-minute intervals over the last seven days to keep the
anonymous page responsive while preserving the time-window control.

The provisioner is idempotent: it creates or updates the exact dashboard title, publishes the
device and dashboard separately, exports the live result to
`dashboard/thingsboard/purpleair.json`, and records the anonymous route in
`reconciliation/public_dashboard.json`.

`dashboard_chart_specs.py` owns the immutable title, telemetry bindings, display corrections,
and grid placement. `dashboard_generation.py` consumes those specifications while owning only
the mutable ThingsBoard widget and dashboard transformation.

```bash
./.venv/bin/python -m dashboard.purpleair.provision_dashboard
./.venv/bin/python -m dashboard.purpleair.provision_dashboard --apply
```

The live dashboard ID is `09f51bc0-8f75-11f1-8f07-39f8212df08f`. The anonymous link is:

<http://thingsboard.nrp-nautilus.io:8080/dashboard/09f51bc0-8f75-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f>

The 2026-08-03 browser proof loaded that link in a fresh Playwright session, rendered all seven
charts and all PurpleAir/ATMOS comparison lines with live summary values, and emitted no
console errors or warnings. Public access works only because the dashboard and both source
devices are assigned to ThingsBoard's Public customer.

### ATMOS 41 comparison

Run the aligned comparison to refresh `reconciliation/atmos41_comparison.json` from the latest
seven days of 30-minute ThingsBoard averages:

```bash
./.venv/bin/python -m dashboard.purpleair.compare_atmos41
```

`atmos41_comparison_series.py` directly owns ThingsBoard row decoding, PurpleAir corrections,
and ATMOS unit conversion over `scripts.json_helpers` object/list validation plus
`scripts.numeric_values` finite-float normalization. `atmos41_comparison_metrics.py` directly
owns exact timestamp alignment, local-hour selection, error statistics, correlation, and hourly
bias. The `atmos41_comparison.py` report owner privately composes those contracts with the
durable window, source, correction, and siting assessment schema; the command imports series
decoding directly without report-module forwarding exports.

The 2026-08-03 report contains 336 exactly aligned samples. The simple temperature correction
reduced mean absolute error against ATMOS 41 from 15.052°F to 7.052°F, while preserving a
strong 0.9645 correlation. It did not remove the site-dependent pattern: corrected PurpleAir
was 6.448°F warmer overnight, 15.939°F warmer from 5–7 p.m., and peaked at a 21.261°F mean bias
near 7 p.m. The additional 14.813°F evening bias strongly suggests direct or reflected solar
heating, a warm mounting surface, restricted airflow, or enclosure thermal lag.

Humidity also tracked the ATMOS pattern closely at 0.9868 correlation, but the corrected
PurpleAir series remained 28.394 percentage points lower on average. The generalized correction
therefore does not reconcile either measurement at this location. Do not fit a site-specific
offset from this short window: first inspect shade, western exposure, mounting material,
height, and airflow, then compare a longer window after the siting issue is controlled.
PurpleAir notes that these temperature and humidity values are measured inside the sensor
housing and describes the simple offsets in its
[measurement documentation](https://community.purpleair.com/t/what-do-purpleair-sensors-measure-and-how-do-they-work/3499)
and
[environmental-data guidance](https://community.purpleair.com/t/environmental-data-layers/155).

## Field contract

`telemetry.py` directly owns local `/json` normalization, while `api_telemetry.py` directly
owns the real-time and historical API record formats. Both use `scripts.numeric_values`
directly for value-preserving finite, non-boolean numeric filtering; neither telemetry owner
forwards the other's APIs. The focused `telemetry_values.py` owner supplies strict non-negative
integer validation to the cloud source, API record adapters, and Influx serializer while
retaining their boundary-specific diagnostics. `source.py` retains PurpleAir endpoint,
credential, header, timeout, slash-date/lowercase-`z` compatibility, and response-validation
diagnostics while reusing the repository's strict decoded JSON and aware-timestamp validators.
`dashboard/http_transport.py` owns the shared GET/JSON mechanics used by live and historical
reads plus the success/HTTP-error response contract used by authenticated Influx writes. The
deployed ConfigMap stages every transitive source, shared numeric/time, telemetry, Influx
write, and ThingsBoard write owner used by the namespace-package command. The API contract
stores the documented A and B laser-counter channels separately so channel drift can be
detected instead of being hidden by a precomputed average. The primary groups are:

- `pm1_0*`, `pm2_5*`, and `pm10_0*` mass concentrations for CF=1 and atmospheric estimates;
- six particle-count thresholds for each channel;
- the two channel-specific PM2.5 AQI readings;
- current PurpleAir confidence, channel-state, and downgrade flags;
- uncorrected temperature, humidity, dew point, and pressure; and
- sensor identity, firmware, placement, Wi-Fi RSSI, uptime, sample period, and HTTP counters.

The API's `last_seen` value owns the sink timestamp; collector wall-clock time is never used.
The local `/json` endpoint remains a diagnostic only. Do not use `/json?live=true`: its faster
fields update asynchronously and do not improve the archived two-minute source cadence.

Live and historical points share the canonical `{ts, values}` envelope, shared field names and
numeric types, and the same sink identities. Historical records add `sampleAverageMinutes` to
identify the daily, hourly, or ten-minute tier. PurpleAir history does not expose every current
sensor field, so those records omit live-only confidence/channel diagnostics and device
metadata instead of inventing values. Both sources include Wi-Fi RSSI, uptime, environmental
measurements, and separate A/B PM mass concentrations.

## Provision the sinks

The provisioner uses the ignored operator credential files already maintained for dashboard
operations. It creates or reuses the ThingsBoard device and an exact bucket-write InfluxDB
authorization, then writes a mode-`0600` environment file without printing either token. When
the dashboard login is read-only, provide an operator token only through the transient
`INFLUXDB_ADMIN_TOKEN` environment; it is used to mint the collector token and is never
written. InfluxDB authorization discovery and creation reuse the authenticated request context
and JSON transport in `dashboard.influxdb.influxdb_auth` and `dashboard.influxdb.influxdb_api`;
`influxdb_authorization.py` separately owns active-candidate selection and token recovery,
least-privilege authorization creation, required bucket-write validation, and
authorization-specific error policy. It reuses the neutral bucket-permission matcher while the
operator-read rotation independently requires an exact single permission. Its public
orchestration returns only the token and whether it was created.

`thingsboard_device.py` owns only the PurpleAir device profile and source attributes. Exact
lookup, idempotent creation, ID/token access, attribute transport, and Public assignment use
the shared `dashboard.thingsboard.thingsboard_reference_device` lifecycle directly.

```bash
./.venv/bin/python -m dashboard.purpleair.provision
./.venv/bin/python -m dashboard.purpleair.provision --apply
```

The default output is `tmp/purpleair.env`; never commit it. The provisioner reads only the
exact `PURPLEAIR_API_KEY` assignment from `.env` and does not evaluate unrelated entries.

## Deploy the collector

The collector runs as a bounded Kubernetes CronJob in `ihv-cenic`; see the checked-in manifest
and deployment command below. Its Secret contains the PurpleAir read key plus the two
least-privilege sink tokens, while source modules are staged in a ConfigMap. InfluxDB writes
use the direct in-cluster service because the public hostname intentionally terminates at a
read-only proxy whose write path returns HTTP 404. The deployment command builds these
PurpleAir resources while shared `dashboard.kubectl_transport` owns captured kubectl execution
and stdin-only application of generated manifests. The collector ConfigMap stages both the
shared time package used by source validation and the ThingsBoard JSON transport used by its
device-token sink instead of carrying local copies.

```bash
./.venv/bin/python -m dashboard.purpleair.deployment
./.venv/bin/python -m dashboard.purpleair.deployment --apply
```

For an API-only source check that does not write either sink, load the key into the environment
and use:

```bash
./.venv/bin/python -m dashboard.purpleair.sync --dry-run
```

The collector fails closed when the API has no exact sensor object, indexed identity, source
timestamp, or supported measurements.

## Historical API replay

The PurpleAir API sensor index is `286076`. API replay requires the PurpleAir API key; the
project and organization identifiers are not request parameters. A private read key is needed
only if the sensor or requested history is private. Keep credentials outside the repository.
`historical_request_plan.py` owns the canonical fields and five non-overlapping, coarse-to-fine
API windows. `historical_source.py` validates response fields and rows over the repository
object/list owner and waits 1.1 seconds between calls, while `historical_cache.py` owns
mode-`0600` persistence, schema validation, and operator summaries. Download once to the
ignored, credential-free cache, preview it by default, and then replay it idempotently through
the production adapters. `historical_replay.py` owns cache-to-record projection, bounded sink
retries, batching, and the two-sink replay. `historical_live_tail.py` owns typed ThingsBoard
readback and exact live-tail restoration to InfluxDB. `backfill_historical.py` retains preview,
download, apply, restore, and report coordination for bounded Kubernetes Jobs. Production
replay must not run from a workstation or through a local InfluxDB tunnel.

The completed 2026-08-03 replay deliberately retained every API-returned A/B value at its
source timestamp. It wrote 12,983 unique observations to each sink with zero retries: 100
daily, 4,307 hourly, and 8,576 ten-minute points spanning 2025-08-28T00:00:00Z through
2026-08-03T18:20:00Z. Nine existing live points were restored to InfluxDB after field-type
normalization, and the normal ten-minute collector then succeeded in both sinks.

`verify_historical.py` compares every cached timestamp and value against authenticated
ThingsBoard and direct InfluxDB readback. Its Flux source and exact-value policy reuse the
streaming JSON-dialect transport in `dashboard.influxdb.query_transport` rather than owning a
separate HTTP/CSV implementation. The completed report records exact parity for all 12,983
historical observations in both sinks at `reconciliation/historical_backfill.json`.
Verification needs a transient InfluxDB admin token in `INFLUXDB_ADMIN_TOKEN`; do not write
that token to disk or the report. It runs in the same Kubernetes execution boundary with the
cluster-internal InfluxDB service.
