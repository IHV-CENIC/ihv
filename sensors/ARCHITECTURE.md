# Sensor architecture

The sensor system collects field observations, preserves source events, delivers them to
independent stores, and exposes selected views. It spans gateway hardware, Mac Studio services,
NRP workloads, and the standalone Sage application. The
[project architecture](../ARCHITECTURE.md) owns the cross-project context.

Commands and fleet procedures remain in [the sensor guide](README.md),
[ChirpStack operations](CHIRPSTACK.md), and the service runbooks. This guide describes
contracts, not current fleet health or completion of a migration.

## Topology and ownership

```mermaid
flowchart LR
    Devices[LoRaWAN devices] --> Gateway[Field gateway]
    Gateway --> Broker[Primary Mosquitto]
    Broker --> Chirp[ChirpStack]
    Chirp -->|decoded events| Broker
    Broker --> Private[Private archive broker]
    Private --> Archive[PostgreSQL archive consumer]
    Archive --> Replay[Per-sink replay ledger]
    Replay --> TB[ThingsBoard]
    Replay --> Influx[InfluxDB]
    Replay --> Receiver[Authenticated PostgreSQL receiver]
    Broker --> Sage[Sage H02A subscriber]
    Purple[PurpleAir API collector] --> TB
    Purple --> Influx
```

| Layer                | Responsibility                                                                              | Maintained source                                                                              |
| -------------------- | ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Devices and gateways | Capture measurements and forward radio events. Gateway/device storage has its own limits.   | [Firmware](FIRMWARE.md), [Kona](kona/README.md), [Dragino development](DRAGINO_DEVELOPMENT.md) |
| Network and archive  | Decode uplinks, retain source events, and track replay independently for each sink.         | `chirpstack/local_archive/`, [ChirpStack operations](CHIRPSTACK.md)                            |
| Telemetry stores     | Dashboard/fleet access, time-series queries, and independently queryable PostgreSQL copies. | [ThingsBoard](thingsboard/README.md), [InfluxDB](influxdb/README.md)                           |
| Collectors           | Read non-LoRaWAN sources and project them into the configured stores.                       | [PurpleAir](purpleair/README.md) and the collector image                                       |
| Views and analysis   | Generate dashboards, inventories, exports, and notebook datasets.                           | [Dashboards](dashboard/README.md), [notebooks](../notebooks/README.md)                         |
| Public projection    | Expose only approved fields through bounded anonymous reads.                                | [Public API](influxdb/public_api/README.md)                                                    |
| Sage integration     | Adapt decoded MQTT observations to Sage measurements and inventory.                         | [Standalone Sage relationship](CHIRPSTACK.md#sage-h02a-forwarder-deployed)                     |

The media workflow does not own sensor delivery. The authenticated receiver's source happens to
live in `ingestion/sensors/`. Map owns its ingress route and database infrastructure.

## Durable archive and replay

The archive has complementary receipt and delivery layers:

- ChirpStack's global PostgreSQL integration writes decoded application events into the
  separate `chirpstack_integration` database in the existing local Postgres container. The
  database retains the native `event_up` identity, raw FRMPayload bytes, decoded object, and RX
  and TX metadata without exposing PostgreSQL outside the Compose network.
- The Kona Enterprise gateway runs ChirpStack MQTT Forwarder 4.4.0 directly against the primary
  Mosquitto broker, bypassing the two Compose Gateway Bridge services, and publishes at QoS 0.
  The primary broker now durably queues these accepted messages and bridges application and
  gateway uplink topics at QoS 1 into a private `mosquitto-archive` broker. This preserves
  every matching publish accepted by the primary broker across either the subscriber or
  private-broker restart without exposing another listener.
- ChirpStack's gateway subscribers use fixed persistent MQTT 5 sessions and QoS 1 in each
  enabled region. The server processes queued data frames in per-address MQTT receipt order.
  Concurrent deduplication preserves the earliest reservation for duplicate source copies. MIC
  validation and frame-counter checks remain active. This protects broker-accepted source
  messages during subscriber outages and preserves ordering during backlog processing. Explicit
  BAD_CRC receptions remain available to the independent raw archive and are excluded from
  application processing. See [the repair owner](chirpstack/server-patches/README.md).
- `chirpstack-local-archive` holds a fixed persistent MQTT session and acknowledges QoS-1
  messages only after the local PostgreSQL transaction commits. It stores the exact JSON
  application envelope, including the nanosecond timestamp that PostgreSQL `timestamptz` alone
  cannot preserve, and separately stores opaque `+/gateway/+/event/up` Protobuf payloads. The
  gateway table therefore records every gateway uplink event accepted by the primary broker
  before ChirpStack's application-level gateway deduplication. Gateway rows are append-only:
  even a byte-identical MQTT retransmission remains a separate row, with its packet ID,
  duplicate bit, and payload hash available to distinguish delivery behavior without discarding
  a possible RF receipt. RF receptions filtered or lost on the gateway before MQTT publication
  remain outside this server-side guarantee.
- `chirpstack-local-replay` owns a per-uplink, per-sink delivery row plus an append-only
  attempt history for ThingsBoard, InfluxDB, and the authenticated Postgres HTTP endpoint. It
  also snapshots the required per-device tokens and application integration settings into the
  separate local database, so the replay configuration survives removal of direct outbound
  integrations at cutover. Its writes use the original observation timestamp and stable
  device/event identities, making retries idempotent at each destination.

Replay batches give each selected sink a turn before selecting its next delivery. The batch
limit counts claimed deliveries. A sink with no due deliveries waits until the next batch. This
prevents an unavailable sink from consuming the batch before healthy sinks receive data. The
existing leases, attempt history, retry delays, and storage checks still apply.

Each replay log result has a `batch` object with `claimed`, `delivered`, `failed`, and
`blocked` counts for that invocation. Its `ledger` object holds the cumulative archive summary
after the batch. Disabled replay reports zero batch outcomes and still refreshes configuration
snapshots. The top-level fields report `enabled` and `configuration_snapshots_refreshed`. Use
`batch.delivered` and `batch.blocked` for per-batch outcomes. Use `ledger.delivered` and
`ledger.blocked` for cumulative counts. The status command and watchdog metrics retain their
existing database-summary schema.

ThingsBoard removes leading zeroes from ASCII decimal strings before storing telemetry, even
when the JSON request holds a string. Replay keeps the original telemetry key for existing
consumers. For a decimal string with leading zeroes, it also writes `ihv_archive_exact_<key>`
as `s:<original text>` at the source timestamp. The nonnumeric prefix preserves the exact
string. Storage verification requires both the original key and the exact companion before it
settles delivery. The raw local archive always retains the original envelope.

Both brokers use disk persistence and named data volumes. The primary broker upgrades delivery
to its fixed, persistent archive bridge and queues QoS-0 source messages while that bridge is
disconnected. The private broker delivers to the fixed archive subscriber at QoS 1. The unused
Compose Gateway Bridge publishers are also configured for QoS 1 if either becomes the active
gateway path later. This protects messages accepted by the primary broker. It does not cover a
gateway that cannot reach the Mac Studio or a stopped Mac. Those cases still require gateway-
or device-side storage.

Replay is a per-sink state machine. A delivery lease, an attempt, an accepted request, and
verified stored data are distinct states. A healthy sink can advance while another sink backs
off. Failed deliveries use exponential backoff capped at 300 seconds, matching the watchdog's
maximum backlog-age contract.

Archive payloads preserve exact source timestamps and device identity. Device names can change
without changing DevEUI identity. Fleet and GIS joins use that stable identity before display
names. Dashboard milliseconds cannot replace the exact source event identity.

## PostgreSQL receiver

`ingestion/sensors/api.py` exposes the token-authenticated `/chirpstack-integration` machine
endpoint. It retains raw events and projects query-facing uplinks into the `chirpstack` schema.
It does not expose a general PostgreSQL socket to the Mac Studio. The same route hierarchy
accepts bounded watchdog heartbeats and reports receipt age for independent cluster monitoring.

`event_records` owns event projection, replay reconstruction, and historical identity rules.
`repository_writes` owns raw-event and bulk-uplink writes. `repository` owns transactions,
connection recovery, and reads. Historical rows retain exact nanosecond identities and explicit
`influxdb` or `thingsboard_reconciled` provenance. Historical readers reuse bounded half-open
windows without merging their source policies.

The [Map architecture](../map/ARCHITECTURE.md) owns ingress and shared PostgreSQL
infrastructure. The
[schema deployment procedure](../ingestion/README.md#sensor-schema-deployment) owns migration
commands. Workload node exclusions remain in the shared [node policy](../k8s/config/README.md).

## Store reconciliation and identity

InfluxDB, ThingsBoard, the local archive, the PostgreSQL receiver, and TimescaleDB retain
separate state. A sampled comparison cannot establish complete historical parity. Compare the
same device, fields, source provenance, and half-open time window before drawing a conclusion.

The Influx/Timescale bridge uses bounded queries, transactional writes, and persisted
watermarks. Repair source selection remains separate from the public read proxy's standby
routing. [Runtime guidance](influxdb/runtime/README.md#bridge-connections-and-targets) owns
exact target selection, progress, and regional recovery behavior.

Cross-store packet reconciliation matches frame counters, reset-aware timing, and payload
identity. Device lookup uses DevEUI before name. Audit reports retain fingerprints and scope
without exposing source values or credentials. Apply requires the approved report identity and
live drift checks. Repairs cannot overwrite conflicting values or infer missing scalar data
from nested packets. The
[reconciliation runbook](dashboard/README.md#in-cluster-sensor-store-reconciliation) owns
commands and exact approval requirements for each repair direction.

## Read and trust boundaries

Dashboards and notebooks use their service-specific authenticated read paths. The anonymous API
reads the `ihv` bucket on the InfluxDB standby, with no primary fallback. It constructs
responses from approved numeric measurements and source timestamps. It exposes stable
HMAC-derived aliases by default. With `include_metadata=true`, it also exposes eleven approved
identity, description, and location fields from the deployed sensor inventory. Its sensor list
gives only the device name, block, and label once for each inventory alias. Exact DevEUI
matches own this projection. Missing matches and values remain null. Raw packets and radio
metadata remain private.

Public clients cannot supply Flux, SQL, bucket names, source tags, or output columns. A read
token alone cannot enforce field privacy. The API owns query construction and response
projection. Its [public contract](influxdb/public_api/README.md) owns units, allowlists,
pagination, and request limits. Map sensor charts consume this public projection.

| Failure boundary                                           | Consequence                                                                                           |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Gateway cannot reach the Mac Studio, or the Mac is stopped | Server-side broker/archive persistence cannot preserve observations it never receives.                |
| Archive subscriber or private broker restarts              | Persistent sessions and broker queues protect accepted matching messages within the documented scope. |
| One replay sink fails                                      | Retain its ledger and attempt history while other sinks continue.                                     |
| A sink accepts a request                                   | Storage verification remains distinct from transport acceptance.                                      |
| Watchdog heartbeat stops                                   | Monitor local delivery, cluster receipt, and external dead-man observations independently.            |
| Backup metadata restores successfully                      | Full time-series and cross-store completeness still need their own evidence.                          |

## Packages and deployment

ChirpStack and Mosquitto run through the Mac Studio Compose deployment. The archive uses
`paho-mqtt` and `psycopg2` from its [requirements](chirpstack/local_archive/requirements.txt).
Collectors, store bridges, dashboard tools, the anonymous API, and the PostgreSQL receiver have
separate NRP manifests and image inputs. Their shared language does not imply one deployable
unit.

The receiver uses FastAPI and psycopg2. Influx workflows use `influxdb-client`, pandas/Polars,
and openpyxl where required. Dashboard exports are ThingsBoard artifacts. The root
[development requirements](../requirements-dev.txt) support testing across those boundaries.
Component Dockerfiles and [runtime requirements](influxdb/runtime/requirements.txt) own
deployed package sets. The runtime image and the sensor JupyterHub image take `influxdb-client`
from one [constraints file](../dev/install/constraints/influxdb.txt). Secrets remain outside
source, reports, and public responses.

## Related guides

- [Sensor entry points and implementation contracts](README.md)
- [ChirpStack installation, fleet operations, and recovery](CHIRPSTACK.md)
- [Dashboard and store-repair operations](dashboard/README.md)
- [InfluxDB runtime and regional recovery](influxdb/runtime/README.md)
- [Map catalog, ingress, and application architecture](../map/ARCHITECTURE.md)

Sensor analysis preparation uses three owners. `sensor_csv_analysis_cache.py` owns data stages
and reuse checks. `sensor_analysis_cache_files.py` owns artifact identities and table formats.
`sensor_analysis_worker.py` owns detached preparation, source locks and worker receipts. The
notebook image packages all three owners.
