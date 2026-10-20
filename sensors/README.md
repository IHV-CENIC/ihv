# Sensors

This directory owns IHV sensor integrations, telemetry storage, dashboards, inventories, and
recovery tools. Current requirements live in [TODO.md](TODO.md). Project history lives in the
[root changelog](../CHANGELOG.md).

## Service access

Use [the project access guide](../ACCESS.md) for account requirements and public dashboard
links. The linked service guides retain setup and operational procedures.

| Service             | Entry point                                                                                          | Guide                                                             |
| ------------------- | ---------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| ThingsBoard         | [Open ThingsBoard](https://tb.nrp-nautilus.io/)                                                      | [Tenant and dashboard access](thingsboard/README.md)              |
| InfluxDB            | [Open InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/)                                   | [Queries, exports, and runtime](influxdb/README.md)               |
| Sensor readings API | [Anonymous measurements](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements) | [Approved fields and query limits](influxdb/public_api/README.md) |
| ChirpStack          | [Open ChirpStack](http://137.164.38.253:8080/)                                                       | [Network, archive, and recovery](CHIRPSTACK.md)                   |
| TimescaleDB         | [In-cluster SQL workflow](dashboard/README.md#in-cluster-sensor-store-reconciliation)                | [Runtime, bridges, and recovery](influxdb/runtime/README.md)      |

## Directory contents

Paths below are relative to `sensors/`.

| Path                                                                | Responsibility and maintained guide                                                                                                                                                                 |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `chirpstack/`                                                       | Device codecs, local MQTT/PostgreSQL archive, replay, and sensor-store reconciliation. See [CHIRPSTACK.md](CHIRPSTACK.md).                                                                          |
| `thingsboard/`                                                      | Tenant queries, telemetry transport, device metadata, weather collectors, and native deployment. See the [service guide](thingsboard/README.md) and [upgrade runbook](thingsboard/UPGRADE.md).      |
| `influxdb/`                                                         | Inventory and exports, telemetry writes, fleet backfill, runtime images, Timescale bridges, and the anonymous API. See the [service guide](influxdb/README.md).                                     |
| `dashboard/`                                                        | ThingsBoard exports and generators, PurpleAir dashboard provisioning, credential templates, and access notes. See the [dashboard guide](dashboard/README.md).                                       |
| `purpleair/`                                                        | Wi-Fi PurpleAir collection and writes to ThingsBoard and InfluxDB. See the [collector guide](purpleair/README.md).                                                                                  |
| `la66/`                                                             | Adapter identity, firmware files, hashes, and image-selection limits. See the [adapter guide](la66/README.md).                                                                                      |
| `dragino-gateway/`                                                  | Gateway hardware, power references and [DLOS8N/LA66 repeater requirements](dragino-gateway/REPEATER.md).                                                                                            |
| `kona/`                                                             | Existing gateway access, captured radio/software configuration and the unchanged-Kona constraint. See [the Kona guide](kona/README.md).                                                             |
| `diagnostics/`                                                      | Fleet, packet, RF, and storage investigations. Read the [packet defect](diagnostics/packet_defects/README.md) and [storage verification](diagnostics/packet_permanent/README.md) limits before use. |
| `k8s/`                                                              | Collector image recipe and explicit source list. Shared build guidance lives in [the developer guide](../dev/README.md#review-image-pipeline).                                                      |
| `runtime-images.env`                                                | Released image references used by deployment and reconciliation workflows.                                                                                                                          |
| `device_block_map.json`                                             | Normalized device identity, block, and coordinate lookups. See [device block mapping](dashboard/README.md#device-block-mapping).                                                                    |
| `sensor-data.csv`                                                   | Checked-in sensor data snapshot. Use the GIS inventory and service readback for inventory updates.                                                                                                  |
| `generate_dragino_device_list.py`                                   | Creates a credential-free Dragino desktop selection file from the GIS inventory. See [FIRMWARE.md](FIRMWARE.md).                                                                                    |
| `compare_sensor_locations.py`, `sensor_location_comparison.py`      | Compare dashboard device coordinates with the canonical GIS sensor sheet.                                                                                                                           |
| `http_transport.py`, `kubectl_transport.py`, `inventory_command.py` | Shared sensor HTTP, cluster transport, and inventory-command helpers.                                                                                                                               |

Local vendor downloads under `reference/` are ignored. They are unavailable in a fresh
checkout. The [Dragino development index](DRAGINO_DEVELOPMENT.md) links maintained component
source, instructions, and published validation records.

## Telemetry flow

LoRaWAN devices send uplinks through the field gateway to ChirpStack on the Mac Studio. The
local PostgreSQL/MQTT archive retains application events and gateway streams. Its replay worker
delivers application uplinks to ThingsBoard, InfluxDB v2, and the Postgres-backed HTTPS sensor
sink. See [archive ownership and recovery](CHIRPSTACK.md#durable-local-archive-live).

PurpleAir uses Wi-Fi. Its collector polls the PurpleAir real-time API every ten minutes and
attempts both ThingsBoard and InfluxDB writes at the source timestamp. See
[PurpleAir telemetry](purpleair/README.md).

InfluxDB/Timescale bridges and cross-store reconciliation have separate runtime and repair
guards. Use the [runtime guide](influxdb/runtime/README.md) and
[reconciliation workflow](dashboard/README.md#in-cluster-sensor-store-reconciliation). A
successful sampled comparison does not prove complete historical parity.

The Sage H02A forwarder consumes decoded ChirpStack MQTT events. Its maintained source lives in
the standalone repository linked by the
[Sage guide](CHIRPSTACK.md#sage-h02a-forwarder-deployed).

## Inventory and field work

[GIS/IHV Sensors.csv](../GIS/IHV%20Sensors.csv) owns the sensor inventory.
[GIS guidance](../GIS/README.md) and
[device block mapping](dashboard/README.md#device-block-mapping) describe the joins to
ThingsBoard identities and vineyard blocks. Preserve DevEUI identity when a device name
changes. Verify device readback before changing inventory firmware fields.

Use [FIRMWARE.md](FIRMWARE.md) for firmware checks, configuration backup, OTA preparation,
updates, and rollback. Use the [LA66 guide](la66/README.md) for adapter-specific details. The
[sensor tracker](TODO.md#firmware-and-fleet-recovery) retains incomplete fleet and bench
qualification. Component tests alone do not qualify fleet upgrades.

## Development and records

Run commands from the repository root. Use the
[common setup and validation commands](../README.md#common-commands) and discover repository
checks with `make help`. Sensor tests live in [tests/](../tests/README.md). Store credentials
in the local environment or the service-specific ignored credential files. Use the examples in
[dashboard/](dashboard/README.md#access-checklist) without committing secrets.

Keep current requirements in [TODO.md](TODO.md) and reusable procedures with their owner. Keep
task records, captures, and logs under `tmp/tasks/sensors/`. Keep health evidence under
`tmp/ihv-health-evidence/`. These paths are relative to the repository root, local, and
untracked. Follow the [temporary-file policy](../dev/TEMPORARY_FILES.md).
