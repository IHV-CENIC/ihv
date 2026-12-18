# PurpleAir Telemetry

**[Open ThingsBoard](https://tb.nrp-nautilus.io/)** ·
[PurpleAir dashboard](http://thingsboard.nrp-nautilus.io:8080/dashboard/09f51bc0-8f75-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f).
The direct dashboard route returned HTTP 404 on October 9, 2026. The
[ThingsBoard entry page](https://tb.nrp-nautilus.io/) still loads. Anonymous dashboard access
needs route repair.

The vineyard PurpleAir sensor is a Wi-Fi device, so it cannot enter the LoRaWAN-native
ChirpStack device path. The current local diagnostic endpoint is `http://192.168.1.32/json`.
Identify it by `SensorId` `48:e7:29:7e:6a:1c` and hostname `PurpleAir-6a1c` rather than
assuming the DHCP address is permanent. The maintained integration polls the PurpleAir
real-time API every ten minutes and writes the same source-timestamped canonical record to:

- a dedicated `PurpleAir IHV` ThingsBoard device using its device-scoped access token.
- the existing InfluxDB `ihv` bucket as measurement `purpleair`, using a token restricted to
  writes on that bucket.

Both writes are idempotent at the source timestamp. If one sink is temporarily unavailable, the
collector still attempts the other and the next cycle resumes collection.

## Public ThingsBoard dashboard

The PurpleAir dashboard is a public, read-only ThingsBoard dashboard backed directly by the
dedicated `PurpleAir IHV` device and the proximal ATMOS 41 reference station. Its seven charts
show PM1.0, PM2.5, and PM10 atmospheric estimates with independent A/B channels. They also show
raw and estimated-ambient temperature and humidity beside the ATMOS 41 readings, pressure, and
current sensor confidence. The derived PurpleAir lines apply the vendor generalized simple
corrections of `temperatureF - 8°F` and `humidityPct + 4` percentage points, capped at 100%.
The default view averages into 30-minute intervals over the last seven days. That default keeps
the anonymous page responsive and retains the time-window control.

The provisioner is idempotent. Each run does four things:

- create or update the exact dashboard title
- publish the device and the dashboard separately
- export the live result to `sensors/dashboard/thingsboard/purpleair.json`
- record the anonymous route in
  [public_dashboard.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/public_dashboard.json)

Two modules split the dashboard definition:

- `dashboard_chart_specs.py` owns the immutable title, telemetry bindings, display corrections,
  and grid placement.
- `dashboard_generation.py` consumes those specifications. It owns only the mutable ThingsBoard
  widget and dashboard transformation.

```bash
./.venv/bin/python -m sensors.dashboard.purpleair.provision_dashboard
./.venv/bin/python -m sensors.dashboard.purpleair.provision_dashboard --apply
```

The live dashboard ID is `09f51bc0-8f75-11f1-8f07-39f8212df08f`. The anonymous link is:

<http://thingsboard.nrp-nautilus.io:8080/dashboard/09f51bc0-8f75-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f>

The 2026-08-03 browser proof loaded that link in a fresh Playwright session. It rendered all
seven charts and all PurpleAir/ATMOS comparison lines with live summary values. It emitted no
console errors or warnings. Public access works only because the ThingsBoard Public customer
holds the dashboard and both source devices.

### ATMOS 41 comparison

Run the aligned comparison to refresh
[atmos41_comparison.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/atmos41_comparison.json)
from the latest seven days of 30-minute ThingsBoard averages:

```bash
./.venv/bin/python -m sensors.purpleair.atmos41.compare
```

Two owners build the comparison:

- `atmos41/comparison_series.py` owns ThingsBoard row decoding, PurpleAir corrections, and
  ATMOS unit conversion. It builds on `common.io.json_helpers` object/list validation and
  `common.values.numeric_values` finite-float normalization.
- `atmos41/comparison.py` owns complete reports with private exact alignment, local-hour
  selection, error statistics, correlation, and hourly bias. Reported corrected summaries also
  supply the assessments, so each summary is calculated once.

The command imports series decoding directly without report-module forwarding exports.

The 2026-08-03 report contains 336 exactly aligned samples. The simple temperature correction
reduced mean absolute error against ATMOS 41 from 15.052°F to 7.052°F. Correlation stayed
strong at 0.9645.

It did not remove the site-dependent pattern. Corrected PurpleAir was 6.448°F warmer overnight.
It was 15.939°F warmer from 5 p.m. to 7 p.m. Its mean bias peaked at 21.261°F near 7 p.m. The
additional 14.813°F evening bias points to a siting cause. Candidates are direct or reflected
solar heating, a warm mounting surface, restricted airflow, and enclosure thermal lag.

Humidity also tracked the ATMOS pattern closely at 0.9868 correlation. The corrected PurpleAir
series still remained 28.394 percentage points lower on average. The generalized correction
therefore does not reconcile either measurement at this location.

Do not fit a site-specific offset from this short window. First inspect shade, western
exposure, mounting material, height, and airflow. Then compare a longer window after we control
the siting issue. PurpleAir measures these temperature and humidity values inside the sensor
housing. Its
[measurement documentation](https://community.purpleair.com/t/what-do-purpleair-sensors-measure-and-how-do-they-work/3499)
and
[environmental-data guidance](https://community.purpleair.com/t/environmental-data-layers/155)
describe the simple offsets.

## Field contract

Five modules own the telemetry boundary:

- `telemetry.py` directly owns local `/json` normalization.

- `api_telemetry.py` directly owns the real-time and historical API record formats.

- `telemetry_values.py` supplies strict non-negative integer validation to the cloud source,
  API record adapters, and Influx serializer. Each of those boundaries keeps its own
  diagnostics.

- `source.py` retains PurpleAir endpoint, credential, header, timeout, and response-validation
  diagnostics, including slash-date and lowercase-`z` compatibility. It reuses the repository
  strict decoded JSON and aware-timestamp validators.

- `sensors/transport/http_transport.py` owns the shared GET/JSON mechanics for live and
  historical reads. It also owns the success/HTTP-error response contract for authenticated
  Influx writes.

Both telemetry owners use `common.values.numeric_values` directly for value-preserving finite,
non-boolean numeric filtering. Neither one forwards the other APIs.

The collector image contains every Python owner that the package command uses. Those owners
cover source, shared numeric/time, telemetry, Influx write, and ThingsBoard write.

The API contract stores the documented A and B laser-counter channels separately. Channel drift
therefore stays visible instead of disappearing into a precomputed average. The primary groups
are:

- `pm1_0*`, `pm2_5*`, and `pm10_0*` mass concentrations for CF=1 and atmospheric estimates.
- six particle-count thresholds for each channel.
- the two channel-specific PM2.5 AQI readings.
- current PurpleAir confidence, channel-state, and downgrade flags.
- uncorrected temperature, humidity, dew point, and pressure.
- sensor identity, firmware, placement, Wi-Fi RSSI, uptime, sample period, and HTTP counters.

The API `last_seen` value owns the sink timestamp. The collector never uses wall-clock time.
The local `/json` endpoint remains a diagnostic only. Do not use `/json?live=true`. Its faster
fields update asynchronously and do not improve the archived two-minute source cadence.

Live and historical points share the canonical `{ts, values}` envelope, shared field names and
numeric types, and the same sink identities. Historical records add `sampleAverageMinutes` to
identify the daily, hourly, or ten-minute tier. PurpleAir history does not expose every current
sensor field. Those records therefore omit live-only confidence/channel diagnostics and device
metadata rather than invent values. Both sources include Wi-Fi RSSI, uptime, environmental
measurements, and separate A/B PM mass concentrations.

Uptime units differ by source. The live API uses minutes in the verified IHV samples, while
history returns seconds. Both adapters produce integer `uptimeSeconds`, rounding fractional
historical seconds to the nearest integer. The local diagnostic JSON also reports seconds. Keep
the live-minute conversion separate from historical replay. Retained source controls and the
unit regression fixture cover both endpoint contracts. Do not infer units from the field name
alone or multiply historical seconds by sixty. Correcting the adapter does not rewrite stored
counters or change particulate measurements.

## Provision the sinks

The provisioner uses the ignored operator credential files already maintained for dashboard
operations. It creates or reuses the ThingsBoard device and an exact bucket-write InfluxDB
authorization. It then writes a mode-`0600` environment file without printing either token.

Supply an operator token only through the transient `INFLUXDB_ADMIN_TOKEN` environment when the
dashboard login has read-only access. The provisioner uses it to mint the collector token and
never writes it to disk.

The PurpleAir InfluxDB authorization flow has three owners:

- InfluxDB authorization discovery and creation reuse the authenticated request context and
  JSON transport in `sensors.influxdb.management.influxdb_auth` and
  `sensors.influxdb.management.influxdb_api`.
- `provisioning/influxdb_authorization.py` owns first-match token reuse, token recovery, and
  least-privilege authorization creation. Its public orchestration returns only the token and a
  flag for whether it created one.
- `sensors.influxdb.management.bucket_authorization` yields the active PurpleAir copies by
  description and checks the bucket-write scope of each copy as the caller reads it. PurpleAir
  reads only the first copy. The operator-read rotation and the public API provisioner share
  the same type and require an exact single permission.

`thingsboard_device.py` owns only the PurpleAir device profile and source attributes. Exact
lookup, idempotent creation, ID/token access, attribute transport, and Public assignment use
the shared `sensors.thingsboard.thingsboard_reference_device` lifecycle directly.

```bash
./.venv/bin/python -m sensors.purpleair.provisioning.provision
./.venv/bin/python -m sensors.purpleair.provisioning.provision --apply
```

The default output is `tmp/purpleair.env`. Never commit it. The provisioner reads only the
exact `PURPLEAIR_API_KEY` assignment from `.env` and does not evaluate unrelated entries.

## Deploy the collector

Build the shared collector image in Kubernetes:

```bash
FIELD_CAPTURE_COMPONENT=collectors bash k8s/images/build_runtime_image_in_k8s.sh
```

Pin the emitted `ENVIRONMENTAL_COLLECTORS_IMAGE` digest in the manifest of each collector that
changes. Each collector can keep its own digest. The source list is
`sensors/k8s/collector-sources.list`. The image build checks both collector commands and the
PurpleAir service. Keep old source ConfigMaps until all Jobs that reference them have finished.

The collector runs as a Kubernetes Deployment in `ihv-cenic`. Its service,
`sensors.purpleair.service`, runs the one-shot sync at start and then at each 10-minute
boundary. See the checked-in manifest and deployment command below. Its Secret contains the
PurpleAir read key plus the two least-privilege sink tokens. The image contains the source
modules.

Each cycle runs in the shared Python failure wrapper, which an init container copies from the
failure runtime image. A failed cycle keeps bounded, redacted command output under
`_logs/deployment/ihv-cenic/ihv-purpleair-sync/` in S3. Command-only capture needs no
Kubernetes service-account token. It sends no alert. A cycle that runs past 300 seconds gets
`SIGTERM`, and `SIGKILL` 50 seconds later. Each cycle keeps the request timeouts, retry policy,
and resource limits.

### Monitoring and maintenance

The service serves Prometheus metrics and a liveness check on port 8080. The liveness check
fails only when the service loop stops, not when a cycle fails. The rules in the
`ihv-purpleair-sync-reliability` PrometheusRule alert in three cases. No cycle succeeded for 30
minutes, the metrics are missing for 15 minutes, or the container restarts. One failed cycle
sends no alert.

`ihv-purpleair-sync-restart` restarts the Deployment every two days at 03:17 UTC. A cycle that
starts at 03:10 UTC ends by 03:15:50 UTC at the latest. The CronJob stale and run-failed rules
cover it. A restart during a cycle stops that cycle, and its wrapper saves the log.

### Collection diagnostics

Every collection report includes an execution ID and the native Pod UID when available. The
source section records the original sample timestamp and a SHA256 hash of the normalized API
telemetry record. It stores no source payload. Each phase records UTC start and completion
times plus elapsed seconds. Source and sink failures retain only the exception class and an
HTTP status when available. Error messages and request URLs do not enter the report. Handled
HTTP error responses close before the handler returns. A cleanup failure retains its safe error
class.

The collector attempts both sinks independently. A partial failure emits the complete report
before returning failure status. The other sink's outcome remains in the report. Source failure
leaves both sinks marked `not_attempted`.

A successful request marks its sink `accepted` and records `acceptedRecords`. The legacy
`thingsboardWritten` and `influxdbWritten` keys retain those accepted counts. The report sets
`deliveryVerified` to false because it performs no independent datastore readback. Use source
timestamps, execution IDs and hashes to correlate a later delivery audit. The shared
[failure logger](../../k8s/failure_logging/run_with_python_failure_logging.py) preserves
failed-run reports after the original Pod expires.

InfluxDB writes use the direct in-cluster service. The public hostname intentionally terminates
at a read-only proxy whose write path returns HTTP 404.

The deployment command builds these PurpleAir resources. The shared `common.io.kubectl` module
captures kubectl execution and applies generated manifests only through stdin. The image
contains the shared time package and ThingsBoard JSON transport.

```bash
./.venv/bin/python -m sensors.purpleair.deployment
./.venv/bin/python -m sensors.purpleair.deployment --apply
```

For an API-only source check that does not write either sink, load the key into the environment
and use:

```bash
./.venv/bin/python -m sensors.purpleair.sync --dry-run
```

The collector fails closed when the API has no exact sensor object, indexed identity, source
timestamp, or supported measurements.

## Historical API replay

The PurpleAir API sensor index is `286076`. API replay requires the PurpleAir API key. The
project and organization identifiers are not request parameters. A private sensor or a private
requested history needs a private read key. Keep credentials outside the repository.

Seven modules own the replay path:

- `request_contract.py` owns the API base URL and ordered live and historical field sets.
  Request builders, response validation, and cache validation consume this shared contract.
- `historical/request_plan.py` owns five non-overlapping, coarse-to-fine API windows.
- `historical/source.py` validates response fields and rows over the repository object/list
  owner and waits 1.1 seconds between calls.
- `historical/cache.py` owns mode-`0600` persistence, schema validation, and operator
  summaries.
- `historical/replay.py` owns cache-to-record projection, bounded sink retries, batching, and
  the two-sink replay.
- `historical/live_tail.py` owns typed ThingsBoard readback and exact live-tail restoration to
  InfluxDB.
- `historical/backfill.py` retains preview, download, apply, restore, and report coordination
  for bounded Kubernetes Jobs.

Download the history once to the ignored, credential-free cache. Preview it by default, then
replay it idempotently through the production adapters. Production replay must not run from a
workstation or through a local InfluxDB tunnel.

The completed 2026-08-03 replay deliberately retained every API-returned A/B value at its
source timestamp. It wrote 12,983 unique observations to each sink with zero retries: 100
daily, 4,307 hourly, and 8,576 ten-minute points spanning 2025-08-28T00:00:00Z through
2026-08-03T18:20:00Z. The replay restored nine existing live points to InfluxDB after
field-type normalization. The normal ten-minute collector then succeeded in both sinks.

`historical/verify.py` compares every cached timestamp and value against authenticated
ThingsBoard and direct InfluxDB readback. Its Flux source and exact-value policy reuse the
streaming JSON-dialect transport in `sensors.influxdb.query_transport` rather than owning a
separate HTTP/CSV implementation. The completed report records exact parity for all 12,983
historical observations in both sinks at
[historical_backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/historical_backfill.json).
Verification needs a transient InfluxDB admin token in `INFLUXDB_ADMIN_TOKEN`. Do not write
that token to disk or the report. It runs in the same Kubernetes execution boundary with the
cluster-internal InfluxDB service.
