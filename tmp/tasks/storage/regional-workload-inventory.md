# Regional recovery inventory

Observed September 15, 2026. These findings identify remaining rollout scope. They do not prove
failover readiness. The sanitized capture is in `/tmp/ihv-regional-workload-inventory/`. It
contains 79 Deployment, StatefulSet, CronJob, and PVC resources in `ihv-cenic`, and 77 in
`nrp-thingsboard`. It excludes environment and Secret values. CNPG resources are documented
separately in [regional PostgreSQL](../../../storage/thingsboard-regional-postgres.md).

## Existing storage dependencies

| Workload                            | Observed storage                                         | Recovery work still required                                                                                                                                    |
| ----------------------------------- | -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Map PostGIS                         | West RBD, 50 GiB                                         | Independent native replicas, bounded retention, fencing, and recovery tests                                                                                     |
| ThingsBoard TimescaleDB             | West RBD, 100 GiB                                        | Verify native replication capability and independent replicas                                                                                                   |
| ThingsBoard Kafka and ZooKeeper     | West RBD                                                 | Verify regional message durability and coordinated recovery                                                                                                     |
| ThingsBoard Valkey                  | West RBD, 2 GiB                                          | Establish authoritative versus rebuildable state and recovery behavior                                                                                          |
| InfluxDB                            | West primary RBD; South East standby RBD                 | [Standby parity and full restores passed](../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md); verify regional promotion and outage recovery |
| CVAT PostgreSQL                     | West RBD, 20 GiB                                         | Independent native replica and coordinated application recovery                                                                                                 |
| CVAT ClickHouse, Kvrocks, Redis     | West RBD                                                 | Classify persisted state and implement required independent copies                                                                                              |
| Qdrant                              | West RBD, 10 GiB; East CephFS snapshot claim, 5 GiB      | West Qdrant and MCP pairing, East-only restore passed; production handoff remains                                                                               |
| CVAT files and shared IHV files     | Pacific CephFS                                           | Versioned independent copies and West consumer migration                                                                                                        |
| Dagster workers and historical logs | West CephFS for active workers; retained Central history | Direct-ODM state recovery, historical log reconciliation, and independent object copies                                                                         |
| IHV MCP                             | West CephFS and RBD                                      | Separate database state from files and verify regional recovery                                                                                                 |
| NodeODM results                     | West RBD                                                 | Confirm publication of durable results and recoverability                                                                                                       |
| JupyterHub database                 | West RBD                                                 | Assess shared-service ownership and backup/recovery scope before mutation                                                                                       |

The table describes storage classes, not compute placement. Existing manifests often have no
regional compute selector. Verify live node labels before moving each workload. Personal
notebook claims in the shared namespace are not authorization to migrate other users' data.

## Map PostGIS preflight

The live `map-postgis-0` Pod runs on `nautilus-it-cpu16.fullerton.edu`. Its existing 50 GiB
claim uses `rook-ceph-block`. SQL reports PostgreSQL 18.6 on Alpine/musl, PostGIS 3.6.3,
enabled data checksums, and system identifier `7636818931317841955`. The database uses
10,958,960,319 bytes.

`wal_level` is `replica`. There are ten sender slots and ten replication slots available in
configuration, with zero active replication connections and zero configured slots. The current
`max_slot_wal_keep_size` is `-1`, and `wal_keep_size` is zero. No slot currently retains
unlimited history. Configure a bound before creating replication slots. TLS is off in this
instance. Prepare authenticated, encrypted regional transport without exposing credentials in
manifests.

The current image is `postgis/postgis:18-3.6-alpine`. Preserve PostgreSQL major-version,
extension, and platform compatibility when selecting replica binaries. Do not assume the
ThingsBoard CNPG image contains this PostGIS stack. Tenant RBAC permits CNPG Cluster creation
in `ihv-cenic`, but that permission alone does not prove image or bootstrap compatibility. The
preflight made no database or routing changes.

## CVAT dependency preflight

The September 15 backend check confirmed `ANALYTICS_ENABLED=False` and only the `default`
database alias. The server API returned HTTP 200. A read-only task query passed. These checks
do not prove every annotation workflow, but ClickHouse is not an active backend dependency.

ClickHouse has no ready endpoint. Its Pod has been stuck terminating since September 12 after a
node taint. The kubelet exec request timed out. Node inspection is outside tenant permissions.
Preserve `data-cvat-clickhouse-shard0-0`, an 8 GiB West RBD claim, and do not start a competing
writer. The maintained Helm values retain ClickHouse because the pinned chart cannot render
with that dependency disabled. Retirement of that chart dependency and recovery of historical
analytics data remain separate work.

The active CVAT PostgreSQL source runs PostgreSQL 15.2 on x86-64 Debian. The `cvat` database
used 13,054,767 bytes at this check. Its only extension was `plpgsql`. The 20 GiB source claim
uses West RBD. The source has no replication connections or slots. `wal_level=replica`, with 16
sender slots and 10 replication slots configured. `max_slot_wal_keep_size=-1` permits unlimited
retained history. TLS is off.

Before adding regional replicas, configure bounded WAL retention and authenticated TLS. Verify
compatible replica binaries with an isolated restore before copying production state. Use the
available tenant East and Pacific storage classes, with West as the sole writer. Keep the
current primary and all source claims until replica parity and coordinated recovery pass.
Evidence: `/tmp/ihv-cvat-clickhouse-recovery-20260915/`.

## TimescaleDB replica preflight

The September 16, 2026 preflight found PostgreSQL 16.6 with TimescaleDB 2.17.2. The database
size was 24,444,875,235 bytes. No replication slots or connected replicas were present.
`wal_level=replica` and ten slots are allowed, but `max_slot_wal_keep_size=-1` leaves retained
slot WAL unbounded. Bound retention before creating a replica slot.

TLS is enabled with `/run/certs/server.crt`; `ssl_ca_file` is empty. These settings alone do
not establish authenticated regional replication. Verify certificate trust and matching
extension binaries before bootstrap. Preserve the existing West database and use independent
regional claims. Verify parity, outage catch-up, expired-history reseeding, writer fencing, and
promotion before claiming regional recovery. Evidence is in
`/tmp/ihv-west-stateful-20260916/timescale-replica-preflight.txt`.

## October 7 inventory refresh

The current sanitized capture adds Pods and native PostgreSQL Cluster resources. It contains
787 resources in `ihv-cenic` and 161 in `nrp-thingsboard`. These totals use different kinds
from the September inventory. The original table remains a dated preflight record.

Fresh read-only queries confirm the ThingsBoard source and all five retained copies share their
system identity and sampled device IDs and names. All copies are in recovery and streaming
beyond the captured source position. This does not qualify promotion or resolve SouthEast
storage stalls. Independent recovery work uses separate fixture databases. See the
[isolated recovery record](thingsboard-isolated-recovery-2026-10-07.md).
