# Export public sensor readings

Use these scripts from an IHV checkout with Python 3.11 or later. They use the
[anonymous InfluxDB API](../influxdb/public_api/README.md) and need no account, token, or
third-party packages.

## List measurements and columns

```sh
python3 sensors/sensor-exports/export_readings.py list-measurements
python3 sensors/sensor-exports/export_readings.py list-columns
```

`list-measurements` queries the
[live catalog](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements). It
lists the keys the API supports. A key can have no readings in the selected period.
`list-columns` works offline. See the
[public field definitions](../influxdb/public_api/README.md#public-data-contract) and
[quality values](../influxdb/public_api/README.md#matric-quality-provenance).

## Export soil moisture and temperature

```sh
python3 sensors/sensor-exports/export_readings.py export \
  --start 2026-08-25T00:00:00-07:00 --stop 2026-09-01T00:00:00-07:00 \
  --block 'B North' --block P \
  --sensor-type soil-moisture --sensor-type soil-temperature \
  --format csv --output tmp/vineyard-soil.csv
```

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

| Sensor type        | Measurements                                                          |
| ------------------ | --------------------------------------------------------------------- |
| `soil-moisture`    | `soil_water` and its numbered channels                                |
| `soil-temperature` | `soil_temperature`, its numbered channels, and `matric_temperature_c` |
| `soil`             | Soil moisture, temperature, conductivity, and matric measurements     |
| `matric`           | `matric_potential_kpa` and `matric_temperature_c`                     |
| `weather`          | Observed `atmos_*` measurements from the field weather station        |
| `purpleair`        | `purpleair_*` measurements                                            |

For a single stream, use an exact key such as `--sensor-type soil_water_2`. Rows follow window,
measurement, and API page order. An export with no matches has a CSV header or an empty JSON
Lines file. For a date range with many records, use a shorter range if the API reaches its
offset limit. The API can add late readings while an export runs. Use completed historical
periods when comparing exports.

## Read the soil columns

| Column                                     | Meaning                                                                                                                                                                 |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `time`                                     | Observation time with its source precision.                                                                                                                             |
| `sensor`                                   | Stable public sensor alias. Use it with `probe_channel` to identify a probe stream.                                                                                     |
| `device_name`, `block`, `slope`            | Location from the deployed inventory. Historical device moves can affect this mapping.                                                                                  |
| `measurement`, `value`                     | Public measurement key and its numeric value. Soil water content uses volumetric percent. Soil temperature uses °C. Matric potential uses kPa when its units are known. |
| `probe_channel`                            | Channel 1–4 for numbered Dragino soil fields. Blank in CSV and null in JSON Lines for other fields.                                                                     |
| `potential_quality`, `temperature_quality` | Source quality flags for matric readings. Filter for known units or complete temperature fields before analysis.                                                        |

The vineyard inventory identifies Dragino SE01-LS single-probe and SE0X-LS four-probe nodes.
See the
[Dragino single-probe guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se01-lb/)
and the
[SE0X family guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se0x-lb/).
The matric sensors are [METER TEROS 22](https://metergroup.com/products/teros-22/) probes on
Dragino SDI-12 nodes.

The public schema has no physical installation depth. A channel number identifies a port. Use a
field record that maps each device and channel to its depth before plotting by depth. The
export keeps the source values and quality flags. It leaves irrigation thresholds for the
grower to set.

## Source and related tools

- [API capture script](api_capture.py) adapts the page requests, retries, windowing, and
  pagination checks from ECE 514 Team Iron Horse's `iron_horse/api_checkpoint.py` at
  `8153a5970667d1c94806b21c82e74f56988d0d1a`.
- [Export script](export_readings.py) adds filters, column discovery, and CSV and JSON Lines
  output. It uses the [IHV public schema](../influxdb/public_readings.py).
- [Access guide](../../ACCESS.md#anonymous-sensor-readings-api) shows direct API requests.
- [Sensor Data notebook](../../notebooks/README.md#accessing-the-shared-jupyterhub) uses the
  existing notebook export workflow.
