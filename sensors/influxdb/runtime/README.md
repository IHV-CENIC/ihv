# InfluxDB runtime images

**[Open InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/)** ·
[Access requirements](../../dashboard/README.md#influxdb) ·
[Anonymous readings API](../public_api/README.md).

This directory owns five programs recovered from the live `nrp-thingsboard` namespace on
2026-09-07.
[recovery-provenance.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/runtime/evidence/recovery-provenance.json)
records the original ConfigMap names and source hashes. The provenance hashes describe the
recovered source before formatting and compatibility edits. The initial recovery added two list
annotations. The watchdog accepts the existing cluster CA on Python 3.14 by disabling the new
strict certificate flag. CA trust and hostname checks remain enabled. Later changes split
regional checks and add restore cleanup.

`Dockerfile.python` contains the bridge, metadata snapshot, standby reconciliation, and
watchdog programs. It uses the repository-approved Python base and pins the observed
application dependencies. `Dockerfile.restore` contains the restore drill and pins InfluxDB
2.9.1 for hashed-token metadata compatibility. Its CLI retains the qualified 2.8.0 binary.
`image-sources.list` supplies the shared cluster builder with the files for
`Dockerfile.python`. It leaves out `historical_forward.py`, which we stream into the bridge
container through standard input. `restore-sources.list` names the restore drill for
`Dockerfile.restore`.

## Build

Run from the repository root:

```bash
FIELD_CAPTURE_COMPONENT=influx-runtime bash k8s/images/build_runtime_image_in_k8s.sh
FIELD_CAPTURE_COMPONENT=influx-restore bash k8s/images/build_runtime_image_in_k8s.sh
```

Set changed Python workloads to the emitted `INFLUX_RUNTIME_IMAGE` digest. Set both
restore-drill manifests to the emitted `INFLUX_RESTORE_IMAGE` digest. Run
`python -m pytest tests/sensors/influxdb/runtime/test_images.py` before deployment.

## Deploy

The manifests use existing Secrets, backup PVCs, and the `influx-watchdog` service account.
Regional checks have separate mounts and schedules. The bridge uses `Recreate` to prevent two
writers from running during a rollout. This causes a short bridge pause. The stored watermark
lets the new Pod resume its work.

Save the current workload manifests and verify each new image before deployment. Run the
restore drill against read-only backup mounts and temporary local database files. Run the
standby reconciler with `DRY_RUN=true` for its first check. Call watchdog checks without its
reporting functions when testing without sending alerts.

The bridge and standby-reconciliation job prefer West compute. The standby database retains its
independent regional placement. The read proxy has a separate patch for its placement and its
nginx image. The patch preserves its existing configuration, resources, and host-spread
preference.

Apply the manifests individually:

```bash
kubectl -n nrp-thingsboard patch deployment influx-read-proxy \
  --type=strategic --patch-file sensors/influxdb/influx-read-proxy-west.patch.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-timescaledb-bridge.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-metadata-snapshot.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-metadata-snapshot-central.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-restore-drill.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-restore-drill-central.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-snapshot-check-west.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-snapshot-check-central.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-standby-reconcile.yaml
kubectl -n nrp-thingsboard apply -f sensors/influxdb/runtime/influxdb-watchdog.yaml
kubectl -n nrp-thingsboard patch deployment influxdb-timescaledb-bridge \
  --type=strategic --patch-file sensors/influxdb/runtime/remove-bridge-code-mount.patch.yaml
```

The explicit patch removes the old bridge mount even when another field manager owns it. Verify
the bridge logs and stored watermark after rollout. Verify successful Jobs for the other
programs. Remove each old source ConfigMap only after all active Pods have stopped using it.
For rollback, restore the saved source ConfigMaps before applying the saved workload manifests.

## Backup tool compatibility

The full-backup manifests use the pinned official 2.9.1 image and CLI 2.8.0. The restore-drill
image inherits the same base. Keep the original operator token in the existing namespace
Secret. This token authenticates after default token hashing. A hashed-token full restore must
use CLI `--operator-token` with that original token. The engine
[rehearsal guide](../engine/README.md#restored-copy-rehearsal) describes the complete restore
checks.

The weekly drill restores metadata into temporary local files. Its server binds to Pod loopback
and disables scheduled tasks and usage reporting. The server uses the owned work directory for
temporary files, including driver caches. The drill checks metadata access with the existing
operator token. It preserves the selected snapshot files and removes its scratch files after
each pool. It does not restore time-series shards or qualify full data recovery.

Both restore-drill manifests use `gitlab-registry-pull`. This namespace Secret reuses the
existing registry credential. Preserve its reference when updating the immutable image digest.
The
[tool upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/backup-tools-2026-10-11.md)
retains native acceptance and guarded deployment evidence.

## Bridge connections and targets

`bridge.py` owns Influx queries, synchronization limits, and batch commit timing.
`bridge_mapping.py` converts Influx fields to mirrored rows and reconstructs repair points
using the primary's current field types. `bridge_store.py` owns PostgreSQL settings, schema,
row queries, watermarks, and repair checkpoints. The watchdog reads stored progress through
`bridge_store.progress_states()`. Batch writes and repair pages use the caller's cursor. Other
storage operations open and close their own transaction. The bridge still checkpoints only
acknowledged Influx writes.

The bridge connects directly to primary at `http://nrp-thingsboard-influxdb-influxdb2:80`.
Discovery, forward queries, reverse counts, field-type probes, and repair writes use this
client. A standby query can no longer trigger a repair write to a different server. The public
read proxy retains its separate standby-first routing.

`create_influx_client()` creates one client per cycle. Its context closes the client. The
bridge uses the operator token from `nrp-thingsboard-influxdb-influxdb2-auth`.
`bridge_store.timescale_connection()` opens the `timescaledb` database on
`thingsboard-timescaledb`. Credentials come from the existing Zalando PostgreSQL Secret. TLS
defaults to `require`. Each operation commits or rolls back its transaction, then closes the
connection. The watchdog uses the same PostgreSQL connection settings for read-only progress
queries.

### TimescaleDB in West

Apply the region rule through the cluster resource. The database lives on a West
`rook-ceph-block` claim, so the rule requires us-west, and a reschedule cannot move the
database away from its claim. On December 28, 2026, a West preference let `kafka-0` start in
Korea beside its West claim. The rule also avoids the `core-services` nodes. The node registry
writes that list into the patch, and the weekly review reads it in the live cluster resource.
Each change of the patch restarts the database:

```bash
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-west.patch.yaml
```

The operator owns Pod replacement. Keep the existing West claim, database identity, and
resource settings. Verify the generated rule, admitted region, database writes, and bridge
progress after reconciliation. This rule does not create a regional replica. The
[operator documentation](https://postgres-operator.readthedocs.io/en/latest/user/#use-taints-tolerations-and-node-affinity-for-dedicated-postgresql-nodes)
describes per-cluster node affinity.

The September 16 rollout preserved database identity and the existing West claim. The new Pod
passed a transactional write/read/rollback check. Operator 1.14.0 recreated the StatefulSet for
the affinity change. The new controller specification differed only by the requested West
preference. Inspect exact specifications, Pod ownership, and PVC identities before accepting
such a controller replacement. See the
[operator comparison logic](https://github.com/zalando/postgres-operator/blob/v1.14.0/pkg/cluster/cluster.go).

### TimescaleDB memory capacity

The historical replay uses the file cache as well as PostgreSQL shared memory.
`timescaledb-resources.patch.yaml` sets the database memory request and limit to 12 GiB from
December 20. It sets the database CPU request and limit to 750m. The observed 72-hour peak is
0.284 CPU. From December 11 to 18 the database used 0.022 CPU on average and 0.059 CPU at the
99th percentile. The SQL readiness sidecar requests and limits 250m CPU and 64Mi memory.

Together, the database and its readiness sidecar request one CPU. Equal requests and limits
keep the Pod Guaranteed, so the kernel kills it last under memory pressure.
`IHVPodCPUUnderutilized` judges only Pods that request more than one CPU. The deployed resource
plan preserves the database cache and both independent regional recovery copies. See the
[capacity and recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md).
Spilo can adjust its automatic PostgreSQL memory settings after restart. Apply the patch:

```bash
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-resources.patch.yaml
```

The operator can restart the single database Pod during this change. Verify Pod readiness and
advancing rows in `telemetry.bridge_targets` after the resize. Reassess memory after historical
replay finishes. Favor cache performance while replay remains active.

At the November 26 check, both bridge target watermarks were current and no repair pass was
active. Over 72 hours the West primary peaked at 7.39 GiB with cache and 0.98 GiB in working
set. The East and Pacific standbys each peaked below 1 GiB with cache. Qualify promotion and
warm-cache behavior before changing the standby memory budget. See the
[role, watermarks, and raw memory comparison](../../../tmp/tasks/dev/timescale-failover-capacity-2139-20261126-ihty68/README.md).

The November 28 rollout set the East and Pacific standby requests and limits to 12 GiB. A
native fixture on the deployed image verified WAL replay, promotion, and warm reads at the new
limit. Both regional Pods recovered on their original claims. Their effective shared buffers
are 2,457 MiB. The West writer reports two streaming receivers. See the
[qualification and rollout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/database-sizing-0121-lACr1W/README.md).

On November 29, the East and Pacific standby requests and limits fell to 10 GiB. The promotion
fixture peaked at 5.73 GiB with zero OOM events. Both restarted on their original claims and
resumed TLS replication. Their effective shared buffers are 2 GiB. The West writer kept its
original Pod and reported two streaming receivers after the rollout. See the
[10 GiB qualification and rollout](../../../tmp/tasks/dev/tb-database-sizing-20261129-noxSrr4K/README.md).

### TimescaleDB failsafe mode

Patroni keeps the leader lock of the West writer in the Kubernetes API. When the NRP etcd
refuses writes, Patroni cannot renew the lock. Without failsafe mode it then makes the database
read-only. On December 19 this lasted from 00:27 to 01:00 UTC, and the bridge wrote the delayed
points after the fault. `timescaledb-failsafe.patch.yaml` sets `failsafe_mode`. In this mode a
leader that cannot renew its lock asks each member in its failsafe topology to confirm it. The
writer has one instance, so it stays primary. The East and Pacific copies are separate standby
clusters, not members.

```bash
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-failsafe.patch.yaml
```

Operator 1.14 ignores `bootstrap.dcs` when it compares the generated StatefulSet, so this
change does not restart the Pod. The operator sets the value through the Patroni REST API. Keep
the value in the resource: the operator sets a value that only `patronictl` changed back to its
global default. Check the value with `patronictl show-config`, and check that the `failsafe`
annotation of Endpoints `thingsboard-timescaledb` names the writer.

On December 19 the operator also recreated the StatefulSet and kept the Pod. The Pod keeps the
old `controller-revision-hash`, and the new StatefulSet reports 0 updated replicas.
`KubeStatefulSetUpdateNotRolledOut` stays quiet, because the current and update revisions of
the new StatefulSet are equal. The new template differs only in `bootstrap.dcs`, which Patroni
reads only when it creates a cluster. The next restart of the Pod takes the new revision.
[Rollout record](../../../tmp/tasks/dev/timescaledb-failsafe-1219/README.md)

### Target discovery

`INFLUXDB_ORG` supplies the client's default organization. Discovery lists all organizations
visible to the token. `INFLUXDB_BUCKETS` filters bucket names across those organizations. An
empty value includes every non-internal bucket. Bridge discovery and standby reconciliation
exclude bucket names that start with an underscore. The old singular variable was unused.
`bridge_store.BucketTarget` carries the organization and bucket through every operation. Its
`label` is a log label. Database keys use separate organization and bucket columns.
`runtime_support.utc_second_stamp()` keeps UTC query boundaries at whole-second precision.
Record timestamps retain the existing mapping.

## Target-scoped storage and bootstrap

The bridge creates three new PostgreSQL tables in the existing TimescaleDB database:

| Table                             | Identity and purpose                                                 |
| --------------------------------- | -------------------------------------------------------------------- |
| `telemetry.bridge_points`         | Primary key: organization, bucket, time, device ID, measurement name |
| `telemetry.bridge_targets`        | One watermark and progress record per organization and bucket        |
| `telemetry.bridge_target_repairs` | Attempts and a resume cursor per organization, bucket, and hour      |

The original `device_telemetry`, `bridge_state`, and `bridge_repairs` tables remain untouched.
This additive cutover avoids assigning an organization to legacy rows that do not store one. No
legacy watermark is copied into the new tables. The new mirror queries each target's first
retained timestamp and replays its history in bounded windows. Empty targets start at the
current time. Restarts use the new target's persisted watermark. Other targets cannot supply
its bootstrap timestamp. Watermarks cannot move backward.

The new points table is a PostgreSQL table with a target-and-time primary-key index. The change
does not alter existing hypertables, indexes, retention policies, or consumers. Budget storage
for both mirrors during the cutover. Historical replay can take many cycles. Legacy rows
outside Influx retention remain in the old table. The new automatic repair path uses only the
new, scoped mirror. It does not infer missing organization identities or recover points that
were already absent from both sources.

A read-only audit on 2026-09-07 confirmed the legacy primary key omitted both target columns.
Discovery returned `Iron Horse Vineyards/ihv` and `Iron Horse Vineyards/ihv-lsn50`. The
one-hour source sample contained 3,808 rows, all from `ihv`, with no cross-target collisions.
This bounded sample does not rule out historical collisions or points previously dropped.
Evidence is in `tmp/task-influx-subtasks/live-collision-audit.txt`.

## Bounded reverse repair

Reverse repair counts only its own organization's bucket rows. It compares those counts with
primary and writes to primary. An hour must fall behind the forward watermark before repair.
The loss-ratio, minimum-gap, maximum-hours, and maximum-attempts limits still apply.

`REVERSE_MAX_POINTS` caps each target's repair call, including within one hour. The bridge
sends synchronous batches of at most 1,000 points and checkpoints acknowledged writes. A capped
pass resumes after its last row instead of repeating the start of the hour. An active pass
continues after the count rises above the initial loss threshold.

An attempt starts immediately before the first write for an hour. Deferred hours and zero-point
work do not consume attempts. A capped continuation remains part of the same attempt. A failed
write ends that attempt and retains the last acknowledged cursor for a bounded retry.
Successful completion clears the cursor. Client contexts close on both success and failure.

`sync_reverse` selects gap hours and owns the database and synchronous writer contexts.
`repair_hour` handles one hour's paging, attempt state, and acknowledged cursor. It receives
the remaining target budget and returns the number of acknowledged writes.

## Shared runtime support

`runtime_support.py` owns what more than one program needs: the stamped operator log line, the
whole-second UTC stamp, and the InfluxDB HTTP API client. The client sends the token the caller
gives it, encodes a JSON request body, decodes an empty response as an empty mapping, and
reports an HTTP error status with the start of the response body. An InfluxDB error explains
itself only in that body.

The module reads no environment variable. The bridge Deployment supplies `INFLUXDB_TOKEN` and
the CronJobs supply `INFLUX_TOKEN`, so each program keeps its own configuration and passes the
token it holds.

The image copies every `.py` file in this directory to its package path under `/app`, sets
`PYTHONPATH=/app`, and starts each program with `python -m`, for example
`python -m sensors.influxdb.runtime.bridge`. It also copies two shared modules to their package
paths: the sensor source contract `sensor_notebook_sources.py` and the Kubernetes
service-account client `k8s_service_account.py`. The watchdog posts its Kubernetes Event
through that client, which reads the projected token and cluster CA. Each program imports by
package path, in the image and in the repository alike. Add each new file to
`image-sources.list`.

## Independent metadata destinations

`influxdb-metadata-snapshot` mounts only the West `influx-backup` PVC and uses Nautilus
`us-west` compute. `influxdb-metadata-snapshot-central` mounts only `influx-backup-central`.
The Central job retains the existing node pin to share its RWO volume with existing consumers.
Both run every 15 minutes, retain 192 snapshots, and use the same metadata validation code.
Each job has independent failure and 45-minute last-success alerts.

A Central mount failure cannot block the West metadata job. Apply both metadata manifests when
reconciling this split. Existing Jobs retain their old mounts until they finish or expire. A
successful snapshot is a payload check, not a restore drill.

The split was deployed on September 14. West wrote `2026-09-14T231449Z` while the legacy
Central-dependent job remained blocked. A separate read-only job verified the saved 86,016-byte
Bolt payload and its completion marker. Both ran on `bw6600-02.ts.fresnostate.edu`, a Nautilus
West node. At that deployment, the new Central-only job remained blocked by the storage outage.
No Central recovery was claimed then.

The old blocked metadata Job was removed after saving its evidence so it cannot hold the West
CronJob's concurrency slot. Live Prometheus rules evaluate without errors. Both reviews passed,
as did 40 focused tests, 3,706 main tests, and 126 Dagster tests. Evidence is under
`/tmp/ihv-influx-split/`. No runtime image or database configuration changed.

## Database health and reverse count budgets

The primary resource patch requests 3,500 MiB and permits 4 GiB of memory. CPU stays at one.
The query and compaction budgets stay unchanged. A memory increase alone does not prevent the
October 12 failure. The bridge must use `http://influxdb-proxy:80` for standby-first reads. The
proxy still sends writes to the primary. The bridge manifest and resource patch retain that
route.

`hourly_counts_influx` covers the complete reverse-history range through six-hour queries. It
captures one end time and adds counts across partial-hour boundaries. A failed query raises
before reverse repair can use an incomplete count map. The weekly reconciliation range,
attempts, and point budgets stay unchanged. The bounded query removes the weekly scan's memory
fault without increasing the standby query limit or changing health probes.

Keep the primary controller stopped during writer ownership verification. Use a read-only
shared Bolt lock to verify database writer ownership. Run the verifier on the original node. A
live standby control must reject the same lock.

The pinned launcher closes engine services before releasing Bolt's writer lock. This permits
guarded resume when the final Pod exit event is unavailable. Remove the verifier before writer
resume. Preserve the claim and recovery archives. See the
[recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/primary-health-2026-10-12.md).

The November 26 check found four-day total memory peaks of 0.95 GiB on the primary and 0.85 GiB
on the standby. Both current containers have zero memory-limit events. The standby peaked at
0.81 GiB and 0.292 CPU cores during the sampled 19:13 write-timeout window. The earlier disk
measurements still show overlapping slow writes. Preserve the current limits while checking
request-level storage timing. See the
[resource and replication comparison](../../../tmp/tasks/dev/urgent-2221-20261126-uV9V3R/README.md#influxdb-resources-at-the-standby-timeout).

## Independent watchdog and restore checks

The service watchdog has no backup PVC mounts. `WATCHDOG_MODE=service` checks database health,
metadata, replication, fresh ingestion, and bridge progress. Separate
`influxdb-snapshot-check-west` and `influxdb-snapshot-check-central` jobs use
`WATCHDOG_MODE=snapshots`. Each mounts one backup PVC read-only and checks its saved metadata.
These jobs need no database credentials. All three run at minutes 7 and 37.

The weekly `influxdb-restore-drill` uses West backups. `influxdb-restore-drill-central` uses
Central backups. Each passes one root through `SNAP_POOLS` and mounts it read-only. The
restored database uses local temporary files, which the script removes on success or failure.
These drills verify metadata startup and recovered objects, not time-series shard contents.
West jobs select Nautilus `us-west`. Central jobs retain their existing RWO node placement. The
West snapshot check excludes `gpu-01.csusb.edu` while its backup RBD mount reports an existing
Ceph CSI operation. This exclusion applies only to the snapshot-check CronJob; the
[September 29 incident](../../../k8s/monitoring/incidents/2026-09-29-influx-snapshot-mount.md)
sets its recheck condition.

Each Job must set `WATCHDOG_MODE` to `service` or `snapshots`. A missing or unknown mode,
missing service credentials, and empty snapshot selections fail before checks start. Each new
CronJob has independent failed-run and stale-success alerts. Snapshot checks have a three-hour
stale-success window. Restore drills have an eight-day window.

When updating existing CronJobs, replace the complete Pod template to remove old mounts. A
merge can retain volumes owned by an earlier deployer. Verify live templates before starting
jobs. Existing Jobs retain their original templates until they finish or are removed. The split
was deployed and verified on September 14. The service watchdog passed eight checks without a
backup mount. The West snapshot job verified `2026-09-14T234514Z`. The West metadata restore
recovered one organization, three users, six tokens, and four buckets. All three jobs completed
on Nautilus West nodes while the Central snapshot Pod still reported `FailedMount`. No Central
restoration or full time-series recovery is claimed.

Both reviews found no blockers. The full check passed 3,722 main tests and 126 Dagster tests.
All five live templates match their intended mounts, placement, and image digests. Prometheus
loaded the added jobs with healthy rule evaluation. Evidence, logs, and captured manifests are
under `/tmp/ihv-watchdog-split/`. Manual verification jobs disabled webhook delivery.

## Active field freshness

The deployed service watchdog checks 105 approved source fields across all 25 active LoRaWAN
devices in the `ihv` bucket. The fixed DevEUI roster retains missing devices. Source
measurement names reuse the notebook contracts. Every source must have a current timestamp.
Generic points, battery, radio fields, and another device's samples cannot refresh a required
field.

The deployed `INGEST_MAX_AGE_MINUTES` stays at 240. The source query spans 24 hours. An age
limit must be positive and no greater than 1,440 minutes. Invalid limits and timestamps fail
the Job. ATMOS and matric checks measure their approved response source, not each decoded
scalar. Other buckets retain their general newest-point check. See the
[monitoring record](../../../k8s/monitoring/incidents/2026-10-07-application-field-monitoring.md)
for live qualification and its limits.

## Metadata and watchdog checks

`metadata_payload.py` owns multipart parsing and the raw Bolt payload checks. Both live callers
extract the `kv` part before validation. The watchdog also validates the bytes decompressed
from each saved `kv.gz`. Multipart headers and SQLite bytes cannot make a zeroed Bolt payload
pass.

The parser rejects malformed multipart responses, missing or duplicate `kv` parts, nested
parts, unsafe part names, and responses larger than 64 MiB. Raw Bolt checks require at least
4,096 bytes, magic within the first 65,536 bytes, and at least 1,024 non-zero bytes. The same
64 MiB limit bounds raw and decompressed input. These are payload sanity checks, not a complete
database integrity check or a restore drill.

Read-only checks on 2026-09-07 passed for primary and standby. Their extracted Bolt payloads
were 86,016 and 61,440 bytes. No live corruption was detected by these checks. Evidence is in
`tmp/task-influx-subtasks/live-bolt-check.txt`.

The watchdog discovers expected targets on primary and checks `bridge_targets` in PostgreSQL.
Missing target state, failed database queries, invalid timestamps, stale updates, and stalled
watermarks fail the check. The default `BRIDGE_MAX_AGE_MINUTES` is 30. A historical watermark
with recent persisted advancement reports catch-up rather than failure. `advanced_at` changes
only when the watermark increases, so repeated writes of the same watermark cannot hide a
stalled bridge. Each scheduled run now calls this check.

## Validation and release

Run the focused suite with PostgreSQL server tools available. Set `INFLUX_TEST_POSTGRES_BIN`
when the server binaries are outside `PATH`:

```bash
INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . \
  python -m pytest tests/sensors/influxdb/runtime/test_images.py tests/sensors/influxdb/runtime/test_recovery.py
```

The database tests create a private temporary PostgreSQL instance without a TCP listener. They
verify target isolation, legacy preservation, bootstrap, repair limits, retries, and persisted
watchdog state. They skip when server binaries are unavailable. The suite also checks multipart
failures, Bolt boundaries, manifest routing, and standalone imports.

Deployed on 2026-09-07 to the bridge, metadata snapshot, standby reconciler, and watchdog. All
four workloads use this pinned Python image:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-runtime@sha256:854f3fd570e479363d1eb9102e857650b0269ab755e4a64f26517ce1a95c94d4
```

The deployed Python source hashes match the reviewed files. Both target watermarks advanced in
repeated observations, and sampled stored rows matched primary timestamps, values, tags, and
identities. Historical replay remains in progress. The new mirror is not fully caught up. The
legacy tables remain present.

Fresh metadata snapshots succeeded on both backup pools. The standby reconciliation dry run
reported two buckets, two replication streams, and no drift. All ten live watchdog checks
passed without sending notifications. Primary ingest was current. The full repository gate
passed 2,981 general tests and 95 Dagster tests.

Build logs, rollback manifests, source checks, row samples, and Job results are in
`tmp/task-influx-deploy/`. For later releases, apply the bridge before the watchdog so its
schema exists first. Retain the legacy tables throughout validation and rollback. Rolling back
the image resumes the old mirror from its original state without deleting the new tables.

## Independent full backups

The deployment bundle at `sensors/influxdb/full-backup.yaml` defines three independent jobs.
Apply that bundle with `kubectl -n nrp-thingsboard apply -f sensors/influxdb/full-backup.yaml`.
The jobs share one command through a YAML anchor. Each mounts only its own backup PVC. West
retains the `influxdb-backup` name and 03:17 UTC schedule. Central uses
`influxdb-backup-central` at 03:47 UTC and retains the existing Central RWO node placement.
South-East uses `influxdb-backup-south-east` at 04:17 UTC. All three jobs use the pinned
InfluxDB 2.9.1 tools and keep the newest 14 complete backups at each destination.

Each job backs up the West primary directly at a different time. The command checks the
required metadata files, gzip integrity, and Bolt size and nonzero-byte counts. It publishes
the timestamped backup directory after those checks pass. Failed jobs preserve existing
backups. Independent alerts allow 30 hours between successes.

South-East uses the existing `influxdb-standby-data` claim on `rook-ceph-block-south-east`. The
backup job mounts the claim at `/backup` and writes only under
`/backup/south-east-archives/full`. Keep the former standby files on the claim. To verify a
South-East backup, mount the claim read-only and select its exact timestamp. Restore to scratch
storage with the original operator token. Use the isolation and row checks in the
[full restore guide](../engine/README.md#restored-copy-rehearsal).

The October 2 outage also blocked the full West backup on a node without the CephFS driver. The
recovered backup completed on another West node at 04:36:10 UTC on October 3. A separate
read-only Pod verified all 89 published files and 88 manifest references. All gzip payloads,
Bolt checks, and SQLite headers passed. Each removed-shard warning matches an empty manifest
group. The normal schedule is resumed with its source, claim, command, and retention unchanged.
Only the scoped node exclusion changed. This proves a new backup and readback, not full
application-data recovery. See the
[October 2 recovery record](../../../k8s/monitoring/incidents/2026-10-02-west-service-recovery.md).

Central schedules were suspended during reported maintenance. October 10 qualification verifies
a full restore and all 87 captured-prefix comparison windows. The daily full-backup schedule is
resumed after verified evidence capture and historical preservation. Historical full backups
remain outside retention at `historical-full-preserved-20261010` on the Central claim. Keep
that directory intact. See the
[full-backup qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

The full-backup split was deployed on September 14 with tenant permissions. The West test
completed in about six minutes during Central maintenance. It published `2026-09-14T232151Z`:
88 files totaling 226,866,820 bytes. A separate read-only Job validated Bolt metadata, parsed
the manifest, and checked the completion record. All gzip files passed validation in the backup
Job. The full gate passed 3,711 main tests and 126 Dagster tests. Both reviews found no
blockers. Live definitions match their single-PVC regional configuration.

The September 14 run reported 13 removed-shard warnings. In the September 28 West backup, 17
warnings correspond exactly to undeleted metadata groups with empty shard lists; the set
changed as retention advanced. All 85 referenced shards had archives, and an isolated full
restore read all 85 and recovered four buckets. Four of five sampled historical count windows
matched the live primary. The July 27–August 3 `ihv` window differed: the restore exposed five
measurements absent from live, totaling 89,013 extra Flux records. Counts for the 52 shared
measurements matched exactly, and the archived shard TSM file matched the live file by SHA-256.
See the
[restore drill](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/influx-full-backup-restore-2026-09-28.md).

The October 4 recovery found the cause. Damaged shard field metadata on the live primary hid
rows that the TSM files still held. A restore rebuilds that metadata, so the rows came back.
The restore was correct. An offline field-metadata rebuild with TSM hash checks repaired
production, and a full-history audit then matched all 55,515,098 valid source field records. On
December 4, live counts for the July window matched the September restore exactly. See the
[October 4 recovery record](../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md)
and the [December 4 check](../../../tmp/tasks/sensors/influx-restore-fidelity-1204/README.md).

## Central maintenance

The four Central backup, snapshot, check, and restore schedules are suspended during the known
storage outage. Their West equivalents remain enabled and have successful runs. Do not resume
Central schedules until storage recovery is verified. Existing Central claims and completed
evidence remain intact. Suspension is not proof of Central recovery.

## TimescaleDB regional recovery acceptance

The regional recovery task closes under our October 12 acceptance scope. West, East, and
Pacific copies qualify authenticated TLS, read-only rejection, replay, sampled parity, and
bounded source retention. Three-region monitoring and all ten alert evaluations qualify.
Isolated expired-history reseeding and regional handoff also pass. Production outage, reseed,
promotion, return, and routing drills are omitted requirements, not passed tests. Notification
delivery remains untested. No new notification test or drill is required for this acceptance.
See the
[closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md)
and the
[isolated handoff](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/timescaledb-handoff-drill-2026-09-30.md).

Keep West as the production writer. Before a real promotion, verify shutdown or storage
isolation of the old writer. Keep the recovery copy read-only.

Establish exclusive writer ownership before promotion. Verify current data, compatible
binaries, extension state, credentials, TLS, replay, and retention before routing clients.
Reconcile later writes or reseed onto a new claim before returning traffic. Preserve all source
claims and existing monitoring.

Production retains 128 MiB WAL and a 4 GiB slot bound. The smaller fixture settings remain
fixture-only. The dated implementation sections below retain their original results and limits.

## TimescaleDB regional TLS preparation

`timescaledb-certificates.yaml` prepares a namespace-owned CA and a server certificate for the
existing TimescaleDB service names. It follows the repository's cert-manager pattern. The
manifest does not mount certificates or change the running database.

The September 16 preflight found a generated certificate for `spilo.example.org` with no DNS
subject alternative names. Regional clients cannot use it to verify the service hostname. The
existing replication rule requires TLS and password authentication. The source also has
unlimited slot WAL retention, which must be bounded before replica slots are created.

Apply the certificate resources before the isolated TLS probe:

```sh
kubectl apply -f sensors/influxdb/runtime/timescaledb-certificates.yaml
kubectl -n nrp-thingsboard wait certificate/thingsboard-timescaledb-native-ca \
  certificate/thingsboard-timescaledb-native-server --for=condition=Ready --timeout=120s
```

Before changing production, verify the leaf chain, every service hostname, private-key access,
and certificate rotation in an isolated instance of the same Spilo image. Verify rejection of
an unrelated CA and incorrect hostname. Use the operator's per-cluster `tls` and `spiloFSGroup`
fields. Do not change shared operator settings. The
[operator TLS documentation](https://postgres-operator.readthedocs.io/en/latest/user/#custom-tls-certificates)
describes these fields and Spilo's certificate reload behavior. The full gate passed 3,938 main
tests and 145 Dagster tests. Both reviews passed. Evidence is in
`/tmp/ihv-timescale-tls-20260916/`. Production mounting, verified replication connections,
regional copies, and failover tests remain pending.

### TimescaleDB source preparation for replication

The source patch is deployed and verified. The full gate passed 3,938 main tests and 145
Dagster tests. Both reviews passed. Admission comparison preserved all unrelated source fields.
Evidence is in `/tmp/ihv-timescale-source-20260916/`. Apply the patch only after the stateful
placement rollout finishes and the isolated TLS checks pass:

```sh
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-replication-source.patch.yaml
```

The patch mounts the issued service certificate through the operator and sets the PostgreSQL
file-access group to 103. It sets `max_slot_wal_keep_size` to 4,096 MB. It preserves the
existing image, database version, resource settings, claims, and application credentials. The
operator can recreate the StatefulSet and replace the single Pod. Record the resource and claim
identities first. Account for the expected controller replacement in rollout guards. Afterward,
verify those identities, authenticated `verify-full` access, rejection cases, database writes,
and advancing bridge watermarks. Check the effective WAL setting in SQL.

The September 16 deployment passed authenticated TLS for all four service names. Wrong hostname
and unrelated CA checks failed as expected. A committed write passed a read through a separate
connection, and the canary table was removed. Database identity, extensions, claims, and
resource settings were preserved. SQL reported a 4,096 MB WAL limit. The operator recreated the
StatefulSet with the expected certificate, group, and configuration changes.

The generated Pod had no readiness probe. It reported Ready before PostgreSQL accepted
connections during this restart. SQL checks subsequently passed. Keep explicit database checks
in rollout verification alongside the tenant-controlled readiness check below.

The WAL limit takes effect at checkpoints. It is not a strict disk quota. A replica that falls
behind retained history can need a new base backup. Keep West writes available and reseed that
replica instead of retaining unlimited history. See
[PostgreSQL slot retention](https://www.postgresql.org/docs/16/runtime-config-replication.html).
The patch creates no replication slot or replica. Independent regional copies, monitoring,
expired-history recovery, and coordinated failover remain required.

### Independent East TimescaleDB standby

`timescaledb-east.yaml` defines the East standby requested on September 16. Bootstrap remains
under observation. It pins the source Spilo image and PostgreSQL major version. It uses a
separate 100 GiB `rook-ceph-block-east` volume and requires MGHPCC East placement. Its server
certificate uses the namespace-owned CA. Replication requires `verify-full` and trusts that CA
through `/tls/ca.crt`. The source replication account passed `IDENTIFY_SYSTEM` over verified
TLS. Both specifications passed admission unchanged. Full validation passed 3,955 main tests
and 145 Dagster tests. Both reviews passed. The certificate, matching credentials, source slot,
and cluster resource were created in order. See `/tmp/ihv-timescale-east-20260916/` for the
creation journal and verification evidence.

Before creating the cluster, issue its certificate and verify source WAL retention remains
bounded. Copy the source `postgres` and `standby` credential secrets to the corresponding East
cluster names. Preserve their username and password bytes without logging them. Create the
source slot `ihv_timescaledb_east` only when bootstrap is ready to start. Confirm these
prerequisites before applying the PostgreSQL resource. Do not apply both documents blindly.

After bootstrap, verify independent claim identity and East node placement. Check PostgreSQL
recovery mode, rejected writes, authenticated streaming, replay position, and data parity. Keep
the West writer active. Extended-outage catch-up, expired-history reseeding, monitoring, and
coordinated promotion remain required before regional failover is complete.

### Tenant-controlled SQL readiness

`timescaledb-readiness.patch.yaml` adds a native sidecar through the PostgreSQL resource's
`initContainers` field. Operator 1.14 preserves this container and its readiness probe. The
ordinary `sidecars` conversion drops probe fields. No operator configuration or new cluster
permissions are required. See the
[operator implementation](https://github.com/zalando/postgres-operator/blob/v1.14.0/pkg/cluster/k8sres.go)
and
[native sidecar contract](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/).

The probe executes `SELECT 1` against local PostgreSQL over TLS every five seconds. It uses the
existing postgres Secret, a two-second connection timeout, and a two-second statement timeout.
One failure marks the Pod unready. This checks SQL access, not application-schema completeness
or replication parity. The native sidecar has no startup probe, so it does not block PostgreSQL
startup while waiting for SQL. Its image is pinned to the verified Spilo digest. The probe
calls `/usr/lib/postgresql/17/bin/psql` directly. `/usr/bin/psql` is Debian's Perl
`pg_wrapper`, which tripled the CPU of each probe. A direct probe uses 13 to 19 ms of CPU. The
sidecar requests and limits 250m CPU, so its quota of 25 ms in each 100 ms CFS period fits one
probe. At 100m every probe was throttled, and `CPUThrottlingHigh` fired from December 13 to 18.

The sidecar's process waits for a signal as the container's PID 1. A PID 1 ignores each signal
that it has no handler for, so the sidecar installs a SIGTERM handler that exits. Before that
handler, each writer restart waited the full 300-second grace period for the kubelet's SIGKILL.
On December 20 PostgreSQL stopped 13 seconds after the Pod deletion, and the Pod stayed for 5
minutes. The handler goes live at the next writer restart.
[Evidence](../../../tmp/tasks/dev/restart-window-1220/README.md)

Patroni's existing primary Service has no selector and publishes its own endpoints. It can
advertise a ready endpoint while the Pod is unready. `timescaledb-ready-service.yaml` selects
only ready Pods with the existing cluster and master-role labels. The bridge and watchdog use
this Service. Patroni and regional replication retain their existing endpoints. The server
certificate includes both Service names. A replica cannot enter the application Service while
its role label remains `replica`.

Declare the East and Pacific physical slots and the WAL-G archive slot `ihv_walg_archive` in
the source patch before a writer rollout. The
[WAL-G archiver](../../../storage/recovery/walg/README.md) in `timescaledb-walg.yaml` streams
from that slot. Patroni removes unmanaged slots during reconciliation. The readiness rollout
exposed this missing declaration, and the operator-managed declarations restored both streaming
connections. The existing 4 GiB retention bound remains unchanged. See the
[permanent-slot contract](https://opensource.zalando.com/postgres-operator/docs/reference/cluster_manifest.html).

Apply the certificate and ready Service before changing the PostgreSQL resource. Confirm the
new certificate is issued before restarting the database. Apply the readiness patch through the
operator, then verify SQL access and a ready EndpointSlice. Update bridge and watchdog routing
only after these checks pass. The single-instance database restarts when this patch is applied.
Merge any future init containers into the patch instead of replacing their array.

```sh
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-replication-source.patch.yaml
kubectl apply -f sensors/influxdb/runtime/timescaledb-certificates.yaml
kubectl apply -f sensors/influxdb/runtime/timescaledb-ready-service.yaml
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file sensors/influxdb/runtime/timescaledb-readiness.patch.yaml
```

An isolated operator-managed cluster verified the full failure and recovery path. Denied SQL
login made the Pod unready and removed its ready application endpoint. Restoring login restored
both. The original selectorless endpoint remained ready during that failure, confirming why the
application Service is necessary. Initial connection-refused probe events are expected while
SQL starts. Evidence is in `/tmp/ihv-timescale-readiness-20260917/`. The production rollout
preserved the PVC UID and backing volume. SQL through the ready Service passed full hostname
and CA verification. Both replicas resumed streaming with zero measured replay lag after the
slot repair. The bridge rollout passed, and both target watermarks advanced after the routing
change. A SQL-only Job using the watchdog image passed through the new hostname without
invoking alert delivery.

At 17:35 UTC on September 16, the East PVC was Bound and independent of the source claims. The
Pod ran on `service-02.nrp.mghpcc.org`. PostgreSQL reported 16.1 GB copied out of 24.5 GB. The
operator's initial label wait expired while the base backup continued. This is not proof of a
failed copy. The backup subsequently completed, and SQL confirmed recovery mode and streaming.
Verified peer identity and sampled parity subsequently passed. Lag monitoring and recovery
drills remain pending.

### Spilo replication TLS startup filter

The first East base backup completed and the replica entered recovery mode. The live receiver
used `sslmode=prefer`, although its Pod environment requested `verify-full`. Spilo 4.0-p2
removes Patroni environment variables before launching Patroni. The configuration parser
accepts those TLS variables when they reach the process. The source reports encrypted
streaming. The replica startup script retains the peer verification settings.

East and Pacific use the `timescaledb-spilo` image. It provides `timescaledb-patroni-run.sh` at
the Spilo runit path. The script preserves `PATRONI_REPLICATION_SSLMODE` and
`PATRONI_REPLICATION_SSLROOTCERT` alongside the upstream allowlist. It removes unrelated
secrets. The filter reads environment names only. If enumeration fails, the script exits before
Patroni starts.

Use the `immutable_image` from the GitLab CI receipt for each replica's `spec.dockerImage`.
Replace the image and remove the startup mount in the same resource update. Finish the East
checks before updating Pacific. Retain `timescaledb-patroni-tls-startup.yaml` while the held
handoff clusters or rollback revisions reference the ConfigMap.

The focused shell tests check retained TLS settings, removed secrets, and failed enumeration.
Both cases also pass inside the replica image. After rollout, inspect the parsed WAL receiver
connection settings. Require `verify-full`, the expected CA file, source hostname, and slot.
Then verify rejected writes, replay progress, and data parity. Evidence is in
`/tmp/ihv-timescale-replication-tls-20260916/` and the East bootstrap directory.

At 18:25 UTC on September 16, the actual WAL receiver used `verify-full`, `/tls/ca.crt`, and
`ihv_timescaledb_east`. The mounted CA matched West. SQL confirmed recovery mode and rejected
durable writes. East replayed beyond source position `29/BD008660`. Counts and hashes matched
3,842 `ihv` records and 116 `ihv-lsn50` records in fixed one-hour windows. The `ihv` window
ended at 18:24 UTC on September 16. The latest stored `ihv-lsn50` window ended on July 31.
These are nonempty samples, not proof of whole-database parity or current delivery for the
legacy stream. Use organization and bucket predicates for `bridge_points` checks. Its index
starts with those columns. A time-only check scanned the table and reached its statement
timeout.

The replacement Pod retained database identity `7597982483823112243` and PVC UID
`947417d7-5147-4c2c-9af5-0861b312183d`. Its revision, mounts, settings, and running script hash
passed checks. West retained eight healthy stateful Pods, writable SQL, and fresh sensor data.
Both reviews and the full gate passed, with 3,957 main tests and 145 Dagster tests.

At 18:23 UTC, the operator recreated the East StatefulSet with an identical specification. It
retained the running Pod and volume. Verification passed after the new owner adopted the Pod.
This establishes recovery, not the cause of the recreation. Track natural recurrence before
changing reconciliation. No administrator action is part of the recovery path.

On November 26, two monitoring replicas recorded 23 to 24 replacements per StatefulSet over 12
hours. Each median interval was 30 minutes. A live comparison verified all three replacements.
The specs, revisions, Pod UIDs, and PVC UIDs matched. PostgreSQL kept the same start times and
one writer with two streaming standbys. The operator logs are needed to identify the comparison
that triggers replacement. See the
[replacement and database checks](../../../tmp/tasks/dev/timescale-controller-2144-20261126-sGbhQZ/README.md).

### TimescaleDB regional monitoring

`timescaledb-monitoring.yaml` discovers the West, East, and Pacific Patroni `/metrics`
endpoints on port 8008. It adds no database container, password, or restart. Services carry
`ihv_expected_role=writer` for West and `standby` for East and Pacific. A coordinated cutover
must update these labels with writer fencing and application routing. Changing a label does not
promote a database. The
[Patroni metrics reference](https://patroni.readthedocs.io/en/latest/rest_api.html#monitoring-endpoint)
describes the exposed values. The deployed image was checked for every metric used here.

`timescaledb-alerts.yaml` checks target availability, missing metrics, expected roles, multiple
writers, streaming, paused replay, WAL byte lag, timeline mismatch, and missing or low volume
space. Replay lag warns after five minutes above 64 MiB. This is an early warning below the
4,096 MB retained WAL limit, not a recovery-point guarantee. An idle source can have an old
replay timestamp without lag. The rules therefore compare source and replica WAL positions.
Timeline mismatch has a separate alert because WAL positions alone cannot establish shared
recovery history.

The three-region rules passed server admission and 30 focused checks with actual PromQL
evaluation. The cases include Pacific target and metric loss, paused replay, high lag, wrong
timeline, multiple writers, low or missing volume space, idle health, lag recovery, and a
coordinated role change. The Pacific metrics Service was deployed after confirming its
endpoint. Prometheus then reported fresh Patroni and volume series, including `up=1`,
`primary=0`, and `streaming=1`. All ten expressions evaluated empty in this healthy state
before the alert rule was created. Prometheus loaded the rule group and evaluated all ten
alerts as healthy and inactive. Notification delivery and an actual regional outage remain
untested.

Patroni does not expose source-slot invalidation, per-slot retained bytes, or the receiver TLS
policy in these metrics. Keep explicit TLS, slot, and replay checks in each actual recovery
procedure. Added SQL monitoring is outside this acceptance. Never treat these alerts as proof
that promotion or reseeding is safe.

### Short East replication-link interruption

On September 16 at 18:52 UTC, a temporary namespace-owned NetworkPolicy blocked outgoing TCP
port 5432 from the East TimescaleDB Pod only. A fresh connection probe returned no response.
The drill then terminated only the WAL sender associated with `ihv_timescaledb_east`, the East
application name, and its captured IP. West remained the asynchronous writer. The effective
slot retention limit stayed at 4,096 MB. No database, operator, or application was restarted.

Two observations 35.2 seconds apart proved that East had no receiver and replay stayed at
`29/BD11D228`. During that interval, West committed three canary rows and advanced to
`29/BD12AF20`. The latest stored `ihv` sensor timestamp advanced from 18:51:14 to 18:52:20 UTC.
This verifies actual sensor progress as well as direct database write availability.

The drill removed its policy with a UID precondition and verified API absence. At 18:53:45 UTC,
35.0 seconds after removal, East had a streaming receiver with `verify-full` and the expected
CA. It replayed through source position `29/BD12AF58` and contained all three committed canary
rows. Database Pod identities, specifications, restart counts, and PVC identities were
unchanged.

The canary carried a unique run comment and recorded table OID. Cleanup locked the table,
checked both ownership markers, and removed it in one transaction. East replayed that removal.
The policy and canary are absent. A failed drill would retain the marked canary for guarded
investigation while still attempting to remove isolation. Evidence and the reviewed operational
script are in `/tmp/ihv-timescale-outage-20260916/`.

This proves short link-interruption recovery from retained WAL. It does not establish extended
regional storage recovery, expired-history reseeding, promotion, or application failover. Those
remain the core recovery work. The prepared additional alert rules remain undeployed.

### Pacific TimescaleDB copy

`timescaledb-pacific.yaml` defines the second independent regional copy. It uses the same
pinned PostgreSQL and TimescaleDB image, verified replication TLS settings, and startup
ConfigMap as East. The target has a separate 100 GiB `rook-ceph-block-pacific` claim and slot
`ihv_timescaledb_pacific`. The primary slot-retention bound remains 4,096 MB. West and East
stay in place while this copy is built.

The [NRP storage catalog](https://nrp.ai/documentation/userdocs/storage/ceph/) identifies
Pacific RBD storage as Hawaii and Guam. Live storage-class metadata identifies Ceph cluster
`rook-pacific`. The selected node, `fiona.its.hawaii.edu`, reports region `pacific` and
architecture `amd64`. It is Ready and hosts the existing healthy Pacific ThingsBoard replica.
Namespace quota and current node requests permit the candidate's one CPU and 16 GiB memory
request. The certificate and database specifications passed server admission.

Issue the target certificate and copy matching source role credentials before creating the
replica. Verify the certificate CA, the existing startup ConfigMap, and the bounded source
slot. Keep credential bytes out of logs and evidence files. The guarded bootstrap records
created identities and refuses retained target claims or a repeated creation attempt.

The 24.5 GB copy completed on September 16. SQL confirmed the source database identity,
recovery mode, rejected writes, and an active streaming slot. The receiver used `verify-full`,
`/tls/ca.crt`, and the expected West hostname. Pacific replayed through `29/C200B6A8`. Counts
and hashes matched 3,752 `ihv` records and 116 `ihv-lsn50` records in their latest one-hour
windows. The current stream window ended at 20:14 UTC on September 16. The legacy stream window
ended on July 31. These samples do not prove whole-database parity or current delivery for the
legacy stream. The separate `device_telemetry` sample was empty on both databases.

Pacific retained its original Pod and independent claim `340007a7-914f-47c8-8628-072d58cd1d2d`.
At 19:53:51 UTC, the operator replaced the StatefulSet with an identical specification and
readopted the existing Pod. Revision, mounts, image, and startup-file hash passed checks. The
recurrence is tracked without claiming a root cause. All eight West stateful Pods remained
ready, transactional SQL passed, and sensor data was fresh. Creating this copy does not prove
promotion or failback. Evidence is in `/tmp/ihv-timescale-pacific-20260916/`.

### Isolated Timescale recovery rehearsal

The September 16 rehearsal uses `thingsboard-ts-recovery-916-west` and
`thingsboard-ts-recovery-916-east` in `nrp-thingsboard`. Each fixture requests one CPU, 2 GiB
of memory, and a separate 10 GiB regional claim. The West database identity is
`7686220105201930303`, distinct from production. Its TimescaleDB 2.17.2 hypertable initially
contained one synthetic canary row. The East bootstrap follows only this fixture source.

Installed Patroni 4.0.4 requires at least 16 MiB for `wal_keep_size`. Its source validator
replaces zero with the 128 MiB default. The fixture now uses 16 MiB with a 64 MiB slot bound.
The source fixture Pod was replaced to adopt the corrected template. Its database identity and
volume were retained. Production database settings and volumes are unchanged.

Initial fixture identity, verified TLS streaming, read-only state, and canary parity passed.
During replica isolation, West committed five additional canary rows. After five WAL switches,
the bounded slot lost required history. West contained six rows while East still contained one.
The isolation policy was removed and its absence verified. The receiver reported that required
WAL segment `000000020000000000000004` had already been removed. An evidence parser initially
mistook an empty SQL result for this error. A corrected read-only check verified the actual
error before replacement began.

Installed Patroni 4.0.4 refuses reinitialization of the member holding the cluster leader lock,
including this singleton standby leader. The rehearsal instead created
`thingsboard-ts-recovery-916-east-r1` with a fresh East claim and separate source slot. The
replacement recovered all six rows with matching content hashes. West then committed a seventh
row, and the replacement replayed through `0/B000380` with complete seven-row parity. Verified
TLS, rejected writes, the Timescale extension, and the hypertable passed checks. The original
fixture Pods and claims were retained. Production identities and specifications remained
unchanged. The separate West health check passed after the rehearsal.

Cleanup verified removal of all 45 recorded fixture objects, including all three regional
claims. UID guards limited deletion to these fixtures. Production identities and specifications
were unchanged. The borrowed namespace CA and startup ConfigMap were preserved. This test
proves recovery of expired history in the isolated fixture. It does not prove production
recovery time, promotion, application failover, or return to West. Evidence is in
`/tmp/ihv-timescale-recovery-20260916/`.

### Readiness rollout evidence

The rollout used the installed operator and existing namespace permissions. Its native sidecar
retained the declared probe after reconciliation. The source log recorded both unmanaged-slot
deletions at 06:06:06 UTC on September 17. Declaring those slots in the PostgreSQL resource
restored streaming. Patroni's dynamic configuration and both active physical slots now agree.

The expanded full gate passed 4,000 main tests and 145 Dagster tests, including the slot
regression test. Standards and Intent reviews found no blockers. The disposable cluster, claim,
and credentials were removed through normal deletion.

One certificate admission dry run returned webhook `EOF`. The next request and issuance passed.
This proves recovery, not the admission failure cause. The existing kubectl watch-cancellation
warning recurred, but direct certificate readback confirmed issuance.

OIDC discovery later timed out against the local resolver's old `137.164.28.180` address. A
public resolver returned `67.58.51.132`, where the same HTTPS endpoint passed certificate
validation. After DNS expiry and a local cache flush, normal discovery and tenant
authentication resumed. No persistent DNS, VPN, permission, or TLS setting changed.
Authentication delayed production observation, so the isolated test supplies the complete
failure-and-recovery trace.

### October 2 West snapshot recovery

The West metadata snapshot and snapshot check exclude `bw6600-01.ts.fresnostate.edu`. That node
lacks the CephFS CSI driver needed by `influx-backup`. The exclusion applies only to these two
schedules. It does not change their images, claims, credentials, or service paths.

A fresh metadata Job completed on `bw6600-02.ts.fresnostate.edu` with the original claim. A
separate Job mounted that claim read-only and verified the new snapshot. These checks prove a
usable West snapshot path. They do not prove Pacific filesystem recovery or backup restore. See
the [recovery record](../../../k8s/monitoring/incidents/2026-10-02-west-service-recovery.md).

## Central metadata resumption: October 10

The existing Central claim passes real application reads on its original pinned node. A fresh
snapshot, independent content check, and isolated metadata restore pass. The three metadata
schedules resume after validation and review. Their claim, node pin, images, credentials,
resources, schedules, retention, and alert thresholds stay unchanged. The full-backup schedule
stayed suspended during these metadata checks. Its separate full-data qualification and
resumption appear below.

The snapshot has a 900-second delayed-start window. The check has a 1,800-second window. These
cover one schedule interval each and bound missed-start counting after the long suspension.
Active execution deadlines remain unchanged. See the
[Kubernetes CronJob rules](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/#job-creation).

The preserved `meta-legacy-20261010` directory contains all 192 old metadata snapshots. The
mode-600 `meta-legacy-20261010-inventory.json` records their file hashes, permissions, owners,
and modification times. Normal retention runs only inside `meta` and leaves that directory
outside its selection. These are historical recovery files. Their credentials can be revoked.
Do not activate an old credential from a historical restore.

The isolated metadata drill reports recovered object counts and startup. It does not establish
complete metadata identity parity, time-series recovery, production outage behavior, or
unavailable-writer fencing. The separate full-backup qualification uses
`qualification-full-20261010/full` on the same Central claim. Its readback and complete
captured-prefix comparison pass. Historical full backups remain intact outside daily retention,
and the daily full-backup schedule is resumed. These results do not prove a future scheduled
backup or regional promotion readiness.

See the
[qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/influx-central-metadata-recovery-2026-10-10.md)
for identities, preservation receipts, validation, and remaining gates.

## Bounded historical forward repair

`historical_forward.py` fills a frozen historical cohort without moving the live watermark. It
uses the existing `bridge_mapping.record_to_row` and additive `bridge_store.flush` owners. It
never writes Influx, changes schema, or modifies reverse-repair state. Normal forward
synchronization only revisits its configured overlap. It does not automatically fill older
historical gaps.

The `plan` command reads an explicit organization, bucket and interval. The interval must span
at most one day. Source queries use five-minute windows by default. Values cross the Flux CSV
transport as JSON, then return to their original scalar types before mapping. This preserves
control characters in raw strings. Plans retain the existing PostgreSQL microsecond timestamp
contract. Mapping collisions, unknown devices, nonfinite numbers and existing value or tag
conflicts stop preparation.

The private plan binds the database endpoint, database and role. It includes complete mapped
source rows and the identities already present. Its SHA-256 covers the whole plan. Both `apply`
and `verify` require that exact hash. Keep plans private and preserve them through verification
and any retry.

Run the standalone entry point in the existing bridge container to reuse its configured
credentials. Streaming the qualified script through stdin leaves the running bridge program
unchanged. Set `bridge_pod` to the verified running Pod. Set `plan_sha256` to the hash printed
by preparation. First verify the Pod identity, image and installed mapping/store hashes. Save
those facts with the plan. Select a private directory before preparation:

```bash
kubectl -n nrp-thingsboard exec "$bridge_pod" -- \
  mkdir -m 700 /tmp/qualified-history-repair
kubectl -n nrp-thingsboard exec -i "$bridge_pod" -- python -u - plan \
  --organization 'Iron Horse Vineyards' --bucket ihv \
  --start 2026-10-12T08:00:00Z --stop 2026-10-12T09:00:00Z \
  --plan /tmp/qualified-history-repair/plan.json \
  < sensors/influxdb/runtime/historical_forward.py
```

Review the source, present and missing counts. Retain the complete plan and printed hash.
Qualify the exact script and plan before applying them:

```bash
kubectl -n nrp-thingsboard exec -i "$bridge_pod" -- python -u - apply \
  --plan /tmp/qualified-history-repair/plan.json --sha256 "$plan_sha256" \
  --batch-size 100 < sensors/influxdb/runtime/historical_forward.py
kubectl -n nrp-thingsboard exec -i "$bridge_pod" -- python -u - verify \
  --plan /tmp/qualified-history-repair/plan.json --sha256 "$plan_sha256" \
  < sensors/influxdb/runtime/historical_forward.py
```

Apply inserts only missing identities with `ON CONFLICT DO NOTHING`. It checks every batch's
values and tags before committing. Matching concurrent inserts are accepted. Conflicting
concurrent inserts abort the current batch without overwriting the other writer. Previously
committed, verified batches remain, and the same plan can retry safely. A disappeared baseline
row stops the repair instead of silently expanding its scope. Successful final verification
requires every frozen identity, value and tag to match.

Both read and write commands retain a five-second SQL statement limit and a 100-millisecond
lock limit. Source requests retain a thirty-second limit. Exact primary-key probes avoid the
old full-hour scan that can exceed the SQL limit. Preserve these limits when diagnosing a
failure. Check current ingestion, workload identities and the source cohort after application.
A successful bounded repair does not establish parity for unrelated historical intervals.
