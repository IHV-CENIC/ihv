# Export public IHV sensor data

Export readings from any measurement in the IHV public catalog. Use these scripts from the root
of an IHV checkout with Python 3.11 or later. They need no account, token, or third-party
packages. See the
[anonymous InfluxDB API coverage](../influxdb/public_api/README.md#coverage-limits).

## Export readings

```sh
python3 sensors/sensor-exports/export_readings.py export \
  --start 2026-08-25 --stop 2026-08-26 \
  --format csv --output tmp/sensor-data.csv
```

This example includes all public measurements and blocks for one UTC day. Use the filters below
to narrow the export.

- Supply UTC dates (`YYYY-MM-DD`) or timestamps with a UTC offset. Query timestamps allow up to
  six fractional digits. Start is inclusive. Stop is exclusive. The script divides long ranges
  into seven-day UTC windows.
- Repeat `--block` to select more than one block. Use labels from the
  [device block map](../data/device_block_map.json), such as `B North`, `Ca`, `Cc`, `F` or `P`.
  Matching ignores letter case. Omit the flag to include all blocks and readings with no block
  in the public inventory.
- Repeat `--sensor-type` to select more than one family or exact measurement key. Omit the flag
  to export every key in the live catalog.
- Use `--format csv` for CSV. The default is JSON Lines (`jsonl`). Each line is a JSON object.
  The script writes a row per reading and replaces the output file on success.

For example, add `--sensor-type weather --sensor-type sensecap_co2` to export data from the
field weather station and the SenseCAP CO₂ units.

Rows follow window, measurement, and API page order. An export with no matches has a CSV header
or an empty JSON Lines file. For a date range with many records, use a shorter range if the API
reaches its offset limit. The API can add late readings while an export runs. Use completed
historical periods when comparing exports.

## List measurements and columns

```sh
python3 sensors/sensor-exports/export_readings.py list-measurements
python3 sensors/sensor-exports/export_readings.py list-columns
```

`list-measurements` queries the
[live catalog](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements). It
lists the keys the API supports. A key can have no readings in the selected period.
`list-columns` works offline. See the
[public field definitions](../influxdb/public_api/README.md#public-data-contract).

## Public sensor types and selectors

Pass an exact key from `list-measurements` or one of the shortcuts below to `--sensor-type`. A
pattern such as `atmos_*` describes a set of public keys. Use an exact key or the shortcut when
entering the command.

| Sensor or stream                                    | Public measurement keys                                                                | Shortcut                                                |
| --------------------------------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Dragino SE01-LS and SE0X-LS soil moisture           | `soil_water` and `soil_water_1` through `soil_water_4`                                 | `soil-moisture`                                         |
| Dragino SE01-LS and SE0X-LS soil temperature        | `soil_temperature` and `soil_temperature_1` through `soil_temperature_4`               | `soil-temperature` also includes `matric_temperature_c` |
| Dragino SE01-LS and SE0X-LS soil conductivity       | `soil_conductivity` and `soil_conductivity_1` through `soil_conductivity_4`            | `soil` includes all `soil_*` and `matric_*` keys        |
| METER TEROS 22 soil water potential and temperature | `matric_potential_kpa`, `matric_temperature_c`                                         | `matric`                                                |
| METER ATMOS 41 weather station                      | [`atmos_*` keys](../influxdb/public_api/README.md#atmos-fields)                        | `weather`                                               |
| Milesight EM500-CO2                                 | `co2`, `humidity`, `temperature`, `pressure`                                           |                                                         |
| Milesight EM500-PP pipe pressure                    | `pressure`                                                                             |                                                         |
| SenseCAP S2103 CO₂, humidity, and temperature       | `sensecap_co2`, `sensecap_humidity`, `sensecap_temperature`                            |                                                         |
| DS18B20 temperature probe                           | `probe_temperature`                                                                    |                                                         |
| Apogee SU-221 UV-A irradiance                       | `uv_a_irradiance_w_m2`                                                                 |                                                         |
| PurpleAir particulate matter and weather            | [`purpleair_*` keys](../influxdb/public_api/README.md#uv-a-and-purpleair-measurements) | `purpleair`                                             |

For example, use `--sensor-type sensecap_co2` for SenseCAP CO₂ or `--sensor-type pressure` for
the shared pressure key. Use `device_name` in the export to distinguish Milesight CO₂ units
from the pipe-pressure sensor. The public API supplies no block for PurpleAir readings. Omit
`--block` to include those readings.

The [field inventory](../../gis/data/IHV%20Sensors.csv) also lists devices outside the public
catalog, such as the RAK12027 seismic sensor. Until its next regeneration, it also lists the
Milesight EM300-DI pulse counter, which has no IHV deployment. See the
[API coverage limits](../influxdb/public_api/README.md#coverage-limits) and
[authenticated export guidance](../influxdb/public_api/README.md#public-credential-boundary)
for data outside the public catalog.

## Build the JSON map and readings CSV

```sh
python3 sensors/sensor-exports/export_readings.py snapshot --output-dir tmp/sensor-snapshot
```

This command reads the last 24 hours across all public measurement keys. It writes both files
to a new directory. Choose a different path for each run.

- `device_block_map.json` lists observed sensors and their measurement keys. Look up a sensor
  by its public alias in `by_sensor`. The map also indexes named devices by name, DevEUI, and
  block when the API supplies their identity. Records with no name or DevEUI go in
  `unresolved`. The `probe_locations` list gives one entry per matched probe in the CSV. Find
  it by `sensor` and `probe_channel`. The `sources` section records the dates and filters.
- `sensor-data.csv` contains one row per public reading from the same query. It starts with the
  checked-in CSV's columns, including `timestamp` and `sensor_type`. Extra columns include the
  public alias, DevEUI, quality flags, probe channel, surveyed probe coordinates, and probe
  depth. `measurement` uses public API keys. Blank cells indicate missing metadata.
  `sensor_type` uses the public application name when available. SE01-LS and PurpleAir readings
  use their family names.

Use the same date and selection filters as for the readings export. If you omit `--stop`, the
command uses the current time. If you omit `--start`, it starts 24 hours before the stop. Both
files use the readings API metadata and the published probe coordinates when available.

The checked-in [device map](../dashboard/README.md#device-block-mapping) comes from the field
inventory and authenticated sources. The public map covers sensors that returned readings in
your selection. The API also limits which measurements appear in the CSV. See the
[public API coverage limits](../influxdb/public_api/README.md#coverage-limits).

## Export the device map and quad-probe locations

```sh
python3 sensors/sensor-exports/export_readings.py device-map --output tmp/device_block_map.json
```

`device-map` reads the published field inventory through the
[public GitLab repository files API](https://gitlab.nrp-nautilus.io/api/v4/projects/ihv-cenic1%2Fihv/repository/files/sensors%2Fdata%2Fdevice_block_map.json/raw?ref=main).
The JSON keeps the checked-in map's structure and the surveyed fields for each numbered SE0X
probe. The export removes the EM300-DI pulse counter, which has no IHV deployment, and the
RAK12027 seismic sensor. It then updates the counts.

Readings exports join this inventory on `dev_eui` and `probe_channel`. The CSV and JSON Lines
include `probe_latitude`, `probe_longitude`, and `probe_altitude_asl_m` on matched quad-probe
readings. The original location columns describe the transmitter. Probe coordinates describe
the published survey, which can differ from the location at the time of an older reading. Probe
fields are blank in CSV and null in JSON Lines when there is no match. Elevation uses meters
above sea level.

Use the resolved `dev_eui` for device joins and `probe_channel` for individual probes.

Readings exports also give each soil and matric reading of a recorded probe its installed depth
in `depth_cm`. The export requests the depth from the public API, which reads the
[probe depth record](../data/probe_depths.json) in its image. A recorded redeployment reaches
the export after the next API image deploy. Each reading gets the depth in effect at its
observation time. A redeployed probe keeps its old depth on readings from before the
redeployment. The record keys the SE0X-LS four-probe nodes by channel 1–4, and the SE01-LS and
TEROS 22 single probes by channel 0. The export leaves `probe_channel` blank for single probes.
To record a redeployment, follow the steps in
[Probe Depth History](../../map/SCHEMA.md#probe-depth-history).

## Read the export columns

| Column                                     | Meaning                                                                                                            |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| `time` or `timestamp`                      | Observation time with the precision supplied by the reading.                                                       |
| `sensor` and `dev_eui`                     | Stable public sensor alias and the LoRaWAN device ID when available.                                               |
| `device_name`, `block`, `slope`            | Identity and location from the deployed inventory. Historical device moves can affect this mapping.                |
| `measurement` and `value`                  | Public measurement key and numeric reading. Units depend on the key.                                               |
| `probe_channel`                            | Channel 1–4 for numbered Dragino soil fields. Blank in CSV and null in JSON Lines for other fields.                |
| `depth_cm`                                 | Installed probe depth in cm at the observation time. Blank in CSV and null in JSON Lines for other readings.       |
| `potential_quality`, `temperature_quality` | Source flags for matric readings. Filter for known potential units or complete temperature fields before analysis. |

See the [API field definitions](../influxdb/public_api/README.md#public-data-contract) for
metadata and quality flags.

### Soil readings

Add `--sensor-type soil-moisture --sensor-type soil-temperature` to export these streams. Soil
water content uses volumetric percent. Soil temperature uses °C. Matric potential uses kPa when
the source identifies its units.

The vineyard inventory identifies Dragino SE01-LS single-probe and SE0X-LS four-probe nodes.
See the
[Dragino single-probe guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se01-lb/)
and the
[SE0X family guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se0x-lb/).
The matric sensors are [METER TEROS 22](https://metergroup.com/products/teros-22/) probes on
Dragino SDI-12 nodes.

The public schema has no physical installation depth. A channel number identifies a port. Use a
field record that maps each device and channel to its depth before plotting by depth.

## Source and related tools

- [API capture script](api_capture.py) adapts the windowing from ECE 514 Team Iron Horse's
  `iron_horse/api_checkpoint.py` at `8153a5970667d1c94806b21c82e74f56988d0d1a`. The
  [public page reader](../influxdb/public_pages.py) now owns the page requests, retries, and
  pagination checks that came from the same script. The notebook client and the reporting
  snapshot use it too.
- [Export script](export_readings.py) adds filters, column discovery, and CSV and JSON Lines
  output. It uses the [IHV public schema](../influxdb/public_readings.py).
- [Access guide](../../ACCESS.md#anonymous-sensor-readings-api) shows direct API requests.
- [Sensor Data notebook](../../notebooks/README.md#accessing-the-shared-jupyterhub) uses the
  existing notebook export workflow.
