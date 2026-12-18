# Anonymous InfluxDB sensor API

**Public API:**
[Measurements](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements) ·
[Sample readings](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=temperature&limit=10).
No account or token is needed.

This API reads the `ihv` bucket on the InfluxDB standby. It requires no client account or
token. It has no fallback to the primary. It returns JSON through four GET endpoints:

- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements`
- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings`
- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/sensors`
- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/summaries`

## Public data contract

`sensors.influxdb.public_readings` owns the shared response fields and client validation. The
API and notebook payloads include that module and the quality vocabulary.

Each reading contains `time`, `sensor`, `measurement`, and numeric `value`. The timestamp
retains source precision. The `sensor` value is a stable alias derived with a private HMAC key.
It is not a device UID. Aliases support comparison across requests. They do not guarantee that
observations cannot be correlated with other public datasets.

The fixed measurement allowlist covers environmental, soil, UV-A, and PurpleAir readings.
Values retain the source units. The SenseCAP aliases select the verified temperature, humidity,
and CO2 measurement slots. ATMOS and matric packets are decoded into the fields below.

The default response keeps the four existing fields. Add `include_metadata=true` to publish
these eleven approved inventory fields on each reading:

- `device_name`, `dev_eui`, `block`, `label`, `slope`, and `fix`
- `description` and `application_name`
- `latitude`, `longitude`, and `altitude_asl_m`

Metadata lookup applies to every matching inventory device across all supported measurements.
The example below selects CO₂ readings from all devices that report that measurement. Select
other measurement types from `/anonymous/v1/measurements`.

```bash
curl --fail 'https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=co2&include_metadata=true&limit=100'
```

Metadata comes from `sensors/data/device_block_map.json`, matched by exact DevEUI. It describes
the inventory snapshot at API deployment, not the sensor location at the observation time.
Missing values remain `null`. Unmatched devices and PurpleAir readings return `null` for all
eleven fields. PurpleAir retains its existing provider-based alias. The existing `sensor` alias
stays unchanged. Reuse `include_metadata=true` on subsequent pages.

### Sensor list

`/anonymous/v1/sensors` gives one entry for each inventory device. Each entry has the `sensor`
alias, `device_name`, `block`, and `label`. These are the same values that
`include_metadata=true` adds to each reading of that alias. The list omits DevEUIs,
descriptions, and locations, so a device that never reports does not publish them. The list
comes from the deployed inventory, so it needs no standby query. The endpoint takes no
parameters. PurpleAir aliases are not in the list, because PurpleAir readings have no inventory
match.

A client can read the list once and then request readings without metadata. A full page of
5,000 readings then drops from about 2.5 MB to about 0.7 MB. The map sensor history uses this
method.

The Python client supports `load_public_readings(..., include_metadata=True)`. It exports the
eleven metadata columns and uses pages of 10,000 readings. The default client keeps its four
columns. Existing notebooks can continue using the default response.

Add `include_quality=true` to retain four approved provenance fields: `response_format`,
`checksum_status`, `potential_quality`, and `temperature_quality`. The Python client supports
`include_quality=True` and keeps these columns in exports. Quality and inventory metadata can
be selected together. Non-matric measurements carry `null` quality fields. The default response
still contains only the original four fields.

Add `include_depth=true` to add `depth_cm`, the installed depth of the soil probe that took
each reading. Soil and matric readings of a recorded probe get the depth in effect at the
reading's time. Other readings carry `null`. The depths come from the
[probe depth record](../../data/probe_depths.json) in the API image. The Python client supports
`include_depth=True`. A request can select depth, quality, and inventory metadata together.

Serial numbers, radio metadata, arbitrary source tags, and raw payloads remain excluded.
Upstream errors are replaced with a generic message.

Clients cannot supply Flux, SQL, bucket names, source tags, or output columns. A read token
alone cannot hide fields, because an arbitrary query can rename them. The API builds the query
and constructs a new response from approved values. The existing token-authenticated Influx
endpoints retain their existing access semantics.

## ATMOS and matric measurements

The API decodes retained ATMOS and TEROS response strings without exposing the raw packet. It
restricts each decoder to the matching sensor inventory. Known error values and malformed
responses produce no reading. Supported potential retains its negative sign and kPa scale. The
[TEROS integrator guide](https://library.metergroup.com/Integrator%20Guide/18553%20TEROS%2022%20Integrator%20Guide.pdf)
specifies the potential and temperature response order.

The two matric fields cover all four deployed matric sensors:

- `matric_potential_kpa`
- `matric_temperature_c`

Matric decoding uses `sensors.influxdb.matric_response`, the shared framing and checksum owner.
It accepts ordinary numeric pairs, signed SDI responses, historical pairs ending in `v`,
partial frames with a valid legacy checksum, and complete frames with valid legacy and CRC6
checksums. A fault in either field omits both values. Malformed frames and checksum failures
remain omitted.

Complete numeric pairs can retain trailing literal `\r` or `\n` markers. Historical
`v`-terminated pairs can retain an actual or literal carriage return before `v`. These
transport forms preserve the original values and quality flags. They do not establish a
verified checksum. A partial frame can also keep an actual or literal carriage return before
`v`, and it must still pass its legacy checksum. Firmware 1.2.0 on SDI-12-LS-US915-1 and -2
cuts each payload at 10 characters, so the checksum fits only after short fields, for example
`0.0 9.5`. Extra trailer data and checksum failures remain rejected. Reported zero potential is
retained without claiming calibrated saturation. The manufacturer's guide permits readings up
to zero kPa on a wetting path.

### Matric quality provenance

```bash
curl --fail 'https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=matric_potential_kpa&include_quality=true&include_metadata=true&limit=10000'
```

The flags describe the source response. They do not establish sensor calibration.

| Field                 | Values and meaning                                                                                                                                            |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `response_format`     | `original_pair`, `historical_v_terminated_pair`, `meter_partial_frame`, or `meter_complete_frame`                                                             |
| `checksum_status`     | `not_present` for ordinary pairs, `unavailable` for historical pairs, `legacy_verified_crc_unavailable` for partial frames, or `verified` for complete frames |
| `potential_quality`   | `reported_kpa_calibration_not_validated` or `unknown_first_field_units`                                                                                       |
| `temperature_quality` | `numeric_field_complete`, `numeric_prefix_fraction_missing`, `one_digit_prefix_unrecoverable`, or `unknown_unit_and_incomplete_response`                      |

The historical Cc form has a first field with four decimal places and an unsigned integer
second field. Its first-field units remain unresolved. The API keeps the existing reported
scalar and marks `unknown_first_field_units` for that form from `SDI-12-LS-US915-2`. The same
ambiguous form remains conservative when the inventory cannot resolve its source identity.
Other known sensors retain their reported potential. No unit conversion is invented.

Checkpoint consumers must request quality fields and exclude `unknown_first_field_units`.
Historical checksums remain `unavailable`, rather than verified. Only `numeric_field_complete`
marks a complete fractional temperature token. Other accepted numeric temperatures can be
prefixes with missing digits or unresolved units.

Keep earlier experiment results frozen. Take a new API snapshot after a source-contract change.
Refit preprocessing and models on training data, then freeze them before test scoring.

### ATMOS fields

The ATMOS fields use the existing notebook decoder and its humidity conversion:

- `atmos_solar_w_m2`, `atmos_precipitation_mm`
- `atmos_lightning_strikes`, `atmos_strike_distance_km`
- `atmos_wind_speed_m_s`, `atmos_wind_direction_degrees`, `atmos_gust_speed_m_s`
- `atmos_north_wind_speed_m_s`, `atmos_east_wind_speed_m_s`
- `atmos_air_temperature_c`, `atmos_relative_humidity_percent`
- `atmos_vapor_pressure_kpa`, `atmos_atmospheric_pressure_kpa`
- `atmos_humidity_sensor_temperature_c`
- `atmos_x_orientation_degrees`, `atmos_y_orientation_degrees`

Precipitation is the source interval amount, not a rolling total. The API retains the precision
available in stored packets. It cannot restore digits already absent from the source string.
The compatibility placeholder in the ATMOS response is not a measurement and is omitted.

Complete ATMOS responses can end with retained literal `\r` and `\n` framing markers. The API
accepts these trailing markers after all 17 signed numeric fields. It still rejects incomplete
responses, extra fields, interior framing markers, and arbitrary trailing text.

## UV-A and PurpleAir measurements

Use `uv_a_irradiance_w_m2` for Apogee SU-221 UV-A irradiance in W/m². This field selects the
deployed UV sensor and preserves its stored numeric value.

PurpleAir provides these weather fields without temperature or humidity corrections:

| Public measurement           | Unit                                     |
| ---------------------------- | ---------------------------------------- |
| `purpleair_temperature_f`    | °F                                       |
| `purpleair_humidity_percent` | %                                        |
| `purpleair_pressure_hpa`     | hPa, equivalent to the stored mbar value |

PurpleAir PM aliases follow `purpleair_pm<SIZE>_<ESTIMATE>_<CHANNEL>_ug_m3`:

- `SIZE` is `1_0`, `2_5`, or `10_0`.
- `ESTIMATE` is `atm` for atmospheric estimates or `cf1` for CF=1 estimates.
- `CHANNEL` is `a` or `b`.

All 12 PM fields report µg/m³. Channels remain separate, without averaging or additional
corrections. For example, `purpleair_pm2_5_atm_a_ug_m3` returns channel A atmospheric PM2.5.
The same stored PurpleAir sensor identity produces the same public alias across these fields.
The API excludes sensor index, device name, location, firmware, and Wi-Fi metadata.

```bash
curl --fail 'https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=uv_a_irradiance_w_m2&limit=100'
curl --fail 'https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=purpleair_pm2_5_atm_a_ug_m3&limit=100'
```

### Coverage limits

GDD and rolling rainfall are derived dashboard products, not fields in this API.

Battery, firmware, radio diagnostics, IDs, and test measurements remain excluded. Embedded
history fields are not exposed directly. This audit does not establish whether every historical
observation is already present in the canonical measurement series.

## Query and paginate

Use the [command-line exporter](../../sensor-exports/README.md) to list keys and columns or
save readings by date, block, and type. The exporter handles pagination.

```bash
curl --fail --get \
  https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings \
  --data-urlencode 'measurement=temperature' \
  --data-urlencode 'start=2026-09-16T00:00:00Z' \
  --data-urlencode 'stop=2026-09-17T00:00:00Z' \
  --data-urlencode 'limit=10000'
```

`measurement` defaults to `temperature`. Omitted dates select the last 24 hours. Explicit
timestamps require a timezone. Start is inclusive and stop is exclusive. A request can cover up
to 31 days and return up to 50,000 readings. The default limit is 10,000.

If `next_offset` is not null, repeat the request with that offset. Reuse the exact returned
`start`, `stop`, measurement, and limit for every page. Do not recalculate relative dates
between pages. Live replication can add late records, so pagination is not a database snapshot.
Use completed historical windows for reproducible exports. Offsets above 1,000,000 require a
smaller time window.

Reuse `include_metadata`, `include_quality`, and `include_depth` on every page when selected.

For decoded packets, offsets count source rows, including omitted error packets. A page can
contain fewer readings than its limit, or no readings. Continue whenever `next_offset` is not
null.

The API permits browser GET requests through `Access-Control-Allow-Origin: *`. POST, PUT,
PATCH, and DELETE return `405`. Unknown query parameters return `400`. A standby error returns
`502`. A response above 16 MiB also returns `502`; reduce the page size.

## Interval summaries

`/anonymous/v1/summaries` returns statistics of each sensor alias in fixed intervals. Use it
for windows that hold more readings than a client can page. The aliases are the same as in
`/anonymous/v1/readings`.

```bash
curl --fail --get \
  https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/summaries \
  --data-urlencode 'measurement=atmos_air_temperature_c' \
  --data-urlencode 'start=2026-11-01T00:00:00Z' \
  --data-urlencode 'stop=2026-12-01T00:00:00Z' \
  --data-urlencode 'interval_seconds=3600'
```

`measurement`, `start`, and `stop` work as for readings. `interval_seconds` defaults to 3600
and must be from 60 to 86,400. A window can hold at most 10,000 intervals. A response with more
than 100,000 non-empty intervals across all aliases returns `502`. Intervals start at `start`,
and the last interval ends at `stop`.

Each series has a `sensor` alias and its `buckets`. A bucket is present only when the interval
has a reading. Each bucket gives `start`, `count`, `mean`, `min`, `max`, `first_time`,
`last_time`, and `last_value`. The two times are source timestamps with their full precision.
The API decodes ATMOS and matric frames before it summarizes them, and it omits the same
malformed frames as the readings endpoint.

A client can merge buckets into a longer interval. Add the counts, and weight each mean by its
count. Keep the smallest minimum and the largest maximum. Keep the earliest first time, and the
latest last time with its value.

## Capacity and monitoring

Each replica requests 850 millicores and 1,728 MiB. Each replica has a limit of one CPU and 2
GiB. The November 29 review uses four days of measurements from both monitoring replicas. The
largest two-minute CPU sample was 238 millicores, and total memory peaked at 83 MiB. See the
[capacity and rollout record](../../../tmp/tasks/dev/readings-api-requests-1938-20261129/README.md).

Each of the two replicas allows 10 requests per second with a burst of 120 requests. Each
replica permits eight concurrent reading queries and two concurrent summary queries, with a
60-second timeout for each upstream read. A summary streams the standby response. Each of its
reads waits at most 15 seconds, and it stops 50 seconds after the request starts. It then
returns `502`, before the 70-second Ingress server timeout. It also returns `502` above 64 MiB.
These are shared capacity limits, not per-user quotas. A rejected request returns `429` and
`Retry-After: 5`. Retry after that delay and reduce parallel requests if rejection continues.

The private `/metrics` endpoint exports status counters without client addresses or sensor IDs.
The Ingress exposes only `/anonymous/`. The ServiceMonitor scrapes both replicas every 30
seconds.

| Alert                                   | Condition                                                                           |
| --------------------------------------- | ----------------------------------------------------------------------------------- |
| `IHVInfluxPublicAPISustainedThrottling` | At least 30 rejections in each five-minute window, sustained for ten minutes        |
| `IHVInfluxPublicAPIQueryFailures`       | At least five query failures in each five-minute window, sustained for five minutes |
| `IHVInfluxPublicAPIMetricsMissing`      | No successful replica scrape for five minutes                                       |

These rules use the existing IHV email bridge labels and delivery path. A single burst does not
trigger the sustained-throttling alert. Review request rates, standby latency, replica health,
and upstream errors before raising limits. Do not add primary fallback to clear a standby
alert.

### Upstream failure evidence

Private metrics distinguish failure phases without retaining query text or returned values:

- `ihv_influx_public_upstream_failures_total` uses fixed `stage` and `reason` labels.
- Stages are `headers`, `body` and `decode`.
- Reasons are `http`, `timeout`, `transport`, `response_limit`, `invalid_response` and
  `unexpected`.
- `ihv_influx_public_upstream_in_flight` counts active upstream attempts.
- `ihv_influx_public_upstream_duration_seconds_sum` and `_count` measure complete attempts,
  including response decoding and failures.

These fields do not change public responses, admission limits or timeouts. HTTP 502 remains a
sanitized public response. Compare failure phases with standby health, liveness failures,
runtime heap and GC data, and request-duration counters. Do not infer OOM from a probe timeout.

`IHVInfluxStandbyProbeFailures` warns after three failed standby liveness probes within five
minutes. It does not change the restart threshold. The standby scrape retains bounded runtime
and timing families without histogram buckets. Preserve Pod identity, previous-container logs
and the event timeline before a later restart removes evidence. A healthy short read does not
prove that a longer bulk workload is repaired.

## Provision and deploy

The dedicated Secret contains one standby bucket-read token and one private alias key. The API
has no operator credential, service-account token, or database write permission. Its
NetworkPolicy permits only standby port 8086 and DNS egress. The pinned API image includes the
source, inventory snapshot, matric parser, public quality contract, and shared ATMOS decoder.

Forward the standby Service in a separate terminal:

```bash
kubectl -n nrp-thingsboard port-forward svc/influxdb-standby 18086:80
```

From the repository root, provision and deploy:

```bash
.venv/bin/python -m sensors.influxdb.public_api.provision
.venv/bin/python -m sensors.influxdb.public_api.deploy
kubectl apply -f k8s/monitoring/influx-public-api.yaml
kubectl -n nrp-thingsboard rollout status deployment/ihv-influx-public-api
```

The provisioner obtains the operator token from Kubernetes without printing it. It calls the
standby through the shared InfluxDB API owner. It verifies exactly one bucket-read permission
and preserves the existing alias key on reruns. Keep that key stable to preserve aliases. A key
rotation changes every public sensor alias. Build the `influx-public-api` image after a source
or inventory change. Update the digest in `deployment.yaml` before we run the deploy module.

The shared monitoring reconcile script also applies these alert rules. Run focused validation
with:

```bash
.venv/bin/python -m pytest -q tests/sensors/influxdb/public_api/test_api.py tests/sensors/influxdb/public_api/test_monitoring.py tests/sensors/influxdb/public_api/test_decoded_measurements.py tests/sensors/influxdb/public_api/test_uv_purpleair.py
```

The monitoring test uses `promtool` to verify burst suppression, sustained firing, and
recovery.

## Public credential boundary

This API is the only supported anonymous sensor-data interface. Public clients receive no
Influx bucket-read token. The former shared notebook authorization is inactive and
`/public/api/v2/query` is blocked. The default Sensor Data notebook uses this API and exports
the same four public fields by default. Approved named-device metadata is available with
`include_metadata=true`. Raw queries and raw exports require a personal token on an
authenticated query route. Backend operator and ingestion credentials remain private.
