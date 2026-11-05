# Anonymous InfluxDB sensor API

**Public API:**
[Measurements](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements) ·
[Sample readings](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=temperature&limit=10).
No account or token is needed.

This API reads the `ihv` bucket on the InfluxDB standby. It requires no client account or
token. It has no fallback to the primary. It returns JSON through two GET endpoints:

- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements`
- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings`

## Public data contract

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

Metadata comes from `sensors/device_block_map.json`, matched by exact DevEUI. It describes the
inventory snapshot at API deployment, not the sensor location at the observation time. Missing
values remain `null`. Unmatched devices and PurpleAir readings return `null` for all eleven
fields. PurpleAir retains its existing provider-based alias. The existing `sensor` alias stays
unchanged. Reuse `include_metadata=true` on subsequent pages.

The Python client supports `load_public_readings(..., include_metadata=True)`. It exports the
eleven metadata columns and uses pages of 10,000 readings. The default client keeps its four
columns. Existing notebooks can continue using the default response.

Serial numbers, radio metadata, arbitrary source tags, and raw payloads remain excluded.
Upstream errors are replaced with a generic message.

Clients cannot supply Flux, SQL, bucket names, source tags, or output columns. A read token
alone cannot hide fields, because an arbitrary query can rename them. The API builds the query
and constructs a new response from approved values. The existing token-authenticated Influx
endpoints retain their existing access semantics.

## ATMOS and matric measurements

The API decodes retained ATMOS and TEROS response strings without exposing the raw packet. It
restricts each decoder to the matching sensor inventory. Known error values and malformed
responses produce no reading. Matric potential retains its negative sign and kPa units. The
[TEROS integrator guide](https://library.metergroup.com/Integrator%20Guide/18553%20TEROS%2022%20Integrator%20Guide.pdf)
specifies the potential and temperature response order.

The two matric fields cover all four deployed matric sensors:

- `matric_potential_kpa`
- `matric_temperature_c`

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

For decoded packets, offsets count source rows, including omitted error packets. A page can
contain fewer readings than its limit, or no readings. Continue whenever `next_offset` is not
null.

The API permits browser GET requests through `Access-Control-Allow-Origin: *`. POST, PUT,
PATCH, and DELETE return `405`. Unknown query parameters return `400`. A standby error returns
`502`. A response above 16 MiB also returns `502`; reduce the page size.

## Capacity and monitoring

Each replica requests and limits 1 CPU and 2Gi. The October 16 utilization review reduces
excess reservations while keeping both replicas and the existing query bounds. Retained
seven-day memory peaks at about 79 MiB per Pod. See the
[capacity and recovery record](../../../tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).

Each of the two replicas allows 10 requests per second with a burst of 120 requests. Each
replica permits eight concurrent standby queries with a 60-second upstream timeout. These are
shared capacity limits, not per-user quotas. A rejected request returns `429` and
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

## Provision and deploy

The dedicated Secret contains one standby bucket-read token and one private alias key. The API
has no operator credential, service-account token, or database write permission. Its
NetworkPolicy permits only standby port 8086 and DNS egress. The container uses a pinned Python
image and an immutable ConfigMap containing the source and inventory snapshot.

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

The provisioner obtains the operator token from Kubernetes without printing it. It verifies
exactly one bucket-read permission and preserves the existing alias key on reruns. Keep that
key stable to preserve aliases. A key rotation changes every public sensor alias. Use the
deploy module to bind source content to its immutable ConfigMap name. The deployment YAML alone
does not create that ConfigMap.

The shared monitoring reconcile script also applies these alert rules. Run focused validation
with:

```bash
.venv/bin/python -m pytest -q tests/test_influx_public_api.py tests/test_influx_public_monitoring.py tests/test_influx_public_decoded_measurements.py tests/test_influx_public_uv_purpleair.py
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
