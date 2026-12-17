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

| Path                                                                               | Responsibility and maintained guide                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ---------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `chirpstack/`                                                                      | Device codecs, the local MQTT/PostgreSQL archive, the application integration syncs in `integrations/`, and the Milesight history, status, DR2 pilot, and profile workflows in `milesight/`. See [CHIRPSTACK.md](CHIRPSTACK.md).                                                                                                                                                                                                                                                                                                 |
| `reconciliation/`                                                                  | Compares ThingsBoard with the map PostgreSQL sensor store and plans or applies reviewed repairs. `sensor_store/` reads and compares the two stores, and `thingsboard_repair/` plans, reads back, and writes ThingsBoard repairs. `k8s/` holds its image and [Jobs](dashboard/README.md#in-cluster-sensor-store-reconciliation).                                                                                                                                                                                                  |
| `replay/`                                                                          | History repair that reads one store and writes another: the ThingsBoard fleet backfill in `fleet/`, the Dragino numeric rebuild in `dragino_numeric/`, the SE01 history replay in `se01/`, the ATMOS 41 payload backfill in `atmos41/`, and the primary-device window replay. See [InfluxDB recovery](CHIRPSTACK.md#influxdb-type-and-replica-recovery).                                                                                                                                                                         |
| `thingsboard/`                                                                     | Tenant queries, telemetry transport, device metadata, weather collectors, and native deployment. The `gdd/` folder holds growing degree days and the KSTS reference station, `rainfall/` holds the rolling-rainfall fields, and `apogee_uv/` holds the Apogee SU-221 UV replay. The `rule_chains/`, `upgrade_backup/`, and `kafka/` folders hold the rule-chain updates, the upgrade backup, and the Kafka topic durability check. See the [service guide](thingsboard/README.md) and [upgrade runbook](thingsboard/UPGRADE.md). |
| `influxdb/`                                                                        | Telemetry writes, notebook exports, runtime images, Timescale bridges, and the anonymous API. The management API tools for tokens, buckets, inventory, and variables are in `management/`. See the [service guide](influxdb/README.md).                                                                                                                                                                                                                                                                                          |
| `sensor-exports/`                                                                  | Command-line exports of public readings by date, block, and sensor type. See the [export guide](sensor-exports/README.md).                                                                                                                                                                                                                                                                                                                                                                                                       |
| `dashboard/`                                                                       | ThingsBoard exports and generators, PurpleAir dashboard provisioning, credential templates, and access notes. See the [dashboard guide](dashboard/README.md).                                                                                                                                                                                                                                                                                                                                                                    |
| `purpleair/`                                                                       | Wi-Fi PurpleAir collection and writes to ThingsBoard and InfluxDB. See the [collector guide](purpleair/README.md).                                                                                                                                                                                                                                                                                                                                                                                                               |
| `la66/`                                                                            | Adapter identity, firmware files, hashes, and image-selection limits. See the [adapter guide](la66/README.md).                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `dragino-gateway/`                                                                 | Gateway hardware, power references and [DLOS8N/LA66 repeater requirements](dragino-gateway/REPEATER.md).                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `kona/`                                                                            | Existing gateway access, captured radio/software configuration and the unchanged-Kona constraint. See [the Kona guide](kona/README.md).                                                                                                                                                                                                                                                                                                                                                                                          |
| `diagnostics/`                                                                     | Fleet, packet, RF, and storage investigations. Read the [packet defect](diagnostics/packet_defects/README.md) and [storage verification](diagnostics/packet_permanent/README.md) limits before use.                                                                                                                                                                                                                                                                                                                              |
| `k8s/`                                                                             | Collector image recipe and explicit source list. Shared build guidance lives in [the Kubernetes guide](../k8s/README.md#review-image-pipeline).                                                                                                                                                                                                                                                                                                                                                                                  |
| `config/runtime-images.env`                                                        | Released image references used by deployment and reconciliation workflows.                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `data/device_block_map.json`                                                       | Device identity, block, and coordinates from the [GIS inventory and authenticated sources](dashboard/README.md#device-block-mapping).                                                                                                                                                                                                                                                                                                                                                                                            |
| `data/sensor-data.csv`                                                             | Checked-in raw telemetry sample. Generate a readings CSV and device map with the [public snapshot command](sensor-exports/README.md#build-the-json-map-and-readings-csv).                                                                                                                                                                                                                                                                                                                                                        |
| `inventory/generate_dragino_device_list.py`                                        | Creates a credential-free Dragino desktop selection file from the GIS inventory. See [FIRMWARE.md](FIRMWARE.md).                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `inventory/compare_sensor_locations.py`, `inventory/sensor_location_comparison.py` | Compare dashboard device coordinates with the canonical GIS sensor sheet.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `inventory/sensor_inventory_policy.py`                                             | Excludes devices without an IHV deployment, by name or DevEUI, from GIS, catalog, dashboard, and sync outputs.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `inventory/sensor_altitude_policy.py`                                              | Names the sensors whose altitude comes from a co-mounted or shared reference device, with the provenance that the sensor catalog records.                                                                                                                                                                                                                                                                                                                                                                                        |
| `inventory/probe_depths.py`, `inventory/probe_depth_record.py`                     | Answer each soil probe's installed depth at an observation time from `data/probe_depths.json`, and record a redeployment in that file. The public API, the readings export, and the catalog read it.                                                                                                                                                                                                                                                                                                                             |
| `transport/http_transport.py`, `inventory/inventory_command.py`                    | Shared sensor HTTP and inventory-command helpers. The repository module `common.io.kubectl` runs kubectl for the collector deployments.                                                                                                                                                                                                                                                                                                                                                                                          |

Local vendor downloads under `reference/` are ignored. They are unavailable in a fresh
checkout. The [Dragino development index](DRAGINO_DEVELOPMENT.md) links maintained component
source, instructions, and published validation records.

## Telemetry flow

[The sensor architecture](ARCHITECTURE.md) owns end-to-end telemetry topology, archive/replay
guarantees, store reconciliation, and public read boundaries. Use
[ChirpStack operations](CHIRPSTACK.md#durable-local-archive-live) for installation and
recovery, [PurpleAir guidance](purpleair/README.md) for collector operations, and
[the runtime guide](influxdb/runtime/README.md) for bridges and store recovery.

## Inventory and field work

[gis/data/IHV Sensors.csv](../gis/data/IHV%20Sensors.csv) owns the sensor inventory.
[GIS guidance](../gis/README.md) and
[device block mapping](dashboard/README.md#device-block-mapping) describe the joins to
ThingsBoard identities and vineyard blocks. Preserve DevEUI identity when a device name
changes. Verify device readback before changing inventory firmware fields.

Use [FIRMWARE.md](FIRMWARE.md) for firmware checks, configuration backup, OTA preparation,
updates, and rollback. Use the [LA66 guide](la66/README.md) for adapter-specific details. The
[sensor tracker](TODO.md#firmware-and-fleet-recovery) retains incomplete fleet and bench
qualification. Component tests alone do not qualify fleet upgrades.

## Temperature analysis

The [solar-temperature assessment](SOLAR_TEMPERATURE.md) compares EM500-CO2 air readings with
ATMOS radiation, wind and temperature. It records the measured associations and the field
reference needed before operational correction. Keep source readings unchanged during that
qualification.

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

## Archive implementation contracts

[The architecture](ARCHITECTURE.md#durable-archive-and-replay) describes the delivery contract.
The following owner map supports archive changes and packaging.

`sensors.chirpstack.local_archive.installation_config` owns the installation path contract,
environment rendering, and least-privilege PostgreSQL setup shared by the installer and
cutover. `installation_runtime` owns checked Compose and PostgreSQL execution, effective
gateway MQTT configuration validation, credential-free status reads, and bounded live rollout
waits. Installer and cutover consume it directly, while `install` retains filesystem
validation, backup, mutation, rollback, and CLI ownership. Installer dry runs, completed
installs, and cutovers use the repository JSON emitter for sorted stdout and optional artifacts
while preserving their existing report-parent requirement.

`sensors.chirpstack.local_archive.delivery_contracts` owns leased replay items, device sink
configuration, and pure database-row normalization shared by persistence, replay, and payload
renderers. `delivery_sinks` owns ThingsBoard, InfluxDB, and PostgreSQL HTTP configuration
validation, payloads, URLs, and accepted-status policy while `sensors.transport.http_transport`
owns bounded request execution and complete success/HTTP-error response evidence. `replay`
retains settings, integration caching, lease outcomes, and loop timing. `postgres_connection`
owns bounded UUID-aware connections for both local databases, while `schema` owns additive
database initialization. `receipt_repository` owns exact application and gateway MQTT commits.

`delivery_repository` owns replay leases, attempts, outcomes, frozen-boundary verification, and
credential-free status reads, and `integration_repository` owns credential snapshots plus
guarded direct-integration backup, deletion, and rollback. MQTT, replay, cutover, and status
compose only their direct owners without aggregate-repository or command-module compatibility
surfaces. Failed sink deliveries use exponential backoff capped at 300 seconds, matching the
watchdog's maximum backlog-age contract so a recovered endpoint cannot leave otherwise healthy
rows delayed for another hour.

## Receiver node restriction

The sensor receiver excludes `bak-hpc2.csub.edu`. Kubelet stalls on that node caused repeated
heartbeat API liveness failures. Remove that quarantine only after independent node health
verification. The [node registry](../k8s/config/cluster-node-exclusions.json) and
[receiver manifest](../ingestion/deploy/sensors/k8s/sensor-ingestion.yaml) retain the
exclusion.

## Analysis reports

Use the [reporting workflow](reporting/README.md) to export a frozen public dataset and compare
rain, soil response, blocks, and slopes. It supports CLI figures and Markdown reports, plus
native Google Sheets formulas and charts embedded in Google Docs.
