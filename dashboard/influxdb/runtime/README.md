# InfluxDB runtime images

This directory owns five programs recovered from the live `nrp-thingsboard` namespace on
2026-09-07. `recovery-provenance.json` records the original ConfigMap names and source hashes.
The provenance hashes describe the recovered source before formatting and compatibility edits.
The initial recovery added two list annotations. The watchdog accepts the existing cluster CA
on Python 3.14 by disabling the new strict certificate flag. CA trust and hostname checks
remain enabled. The restore script retains its original bytes.

`Dockerfile.python` contains the bridge, metadata snapshot, standby reconciliation, and
watchdog programs. It uses the repository-approved Python base and pins the observed
application dependencies. `Dockerfile.restore` contains the restore drill and pins InfluxDB
2.7.12 to match the database workloads. `image-sources.txt` supplies the shared cluster builder
with the required files.

## Build

Run from the repository root:

```bash
FIELD_CAPTURE_COMPONENT=influx-runtime bash scripts/build_runtime_image_in_k8s.sh
FIELD_CAPTURE_COMPONENT=influx-restore bash scripts/build_runtime_image_in_k8s.sh
```

Set the four Python workload manifests to the emitted `INFLUX_RUNTIME_IMAGE` digest. Set the
restore-drill manifest to the emitted `INFLUX_RESTORE_IMAGE` digest. Run
`python -m pytest tests/test_influx_runtime_images.py` before deployment.

## Deploy

The manifests use existing Secrets, backup PVCs, and the `influx-watchdog` service account.
They retain the recovered schedules, environment, resource limits, and storage paths. The
bridge uses `Recreate` to prevent two writers from running during a rollout. This causes a
short bridge pause. The stored watermark lets the new Pod resume its work.

Save the current workload manifests before deployment. Verify each new image before deleting
its source ConfigMap. Run the restore drill against read-only backup mounts and temporary local
database files. Run the standby reconciler with `DRY_RUN=true` for its first check. Call
watchdog checks without its reporting functions when testing without sending alerts.

Apply the manifests individually:

```bash
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-timescaledb-bridge.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-metadata-snapshot.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-restore-drill.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-standby-reconcile.yaml
kubectl -n nrp-thingsboard apply -f dashboard/influxdb/runtime/influxdb-watchdog.yaml
kubectl -n nrp-thingsboard patch deployment influxdb-timescaledb-bridge \
  --type=strategic --patch-file dashboard/influxdb/runtime/remove-bridge-code-mount.patch.yaml
```

The explicit patch removes the old bridge mount even when another field manager owns it. Verify
the bridge logs and stored watermark after rollout. Verify successful Jobs for the other
programs. Remove each old source ConfigMap only after all active Pods have stopped using it.
For rollback, restore the saved source ConfigMaps before applying the saved workload manifests.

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

### TimescaleDB memory capacity

The historical replay uses the file cache as well as PostgreSQL shared memory.
`timescaledb-resources.patch.yaml` sets the database memory request and limit to 16 GiB. It
also sets the CPU request and limit to 1 CPU, above the observed 72-hour peak of 0.284 CPU.
Spilo can adjust its automatic PostgreSQL memory settings after restart. Apply the patch:

```bash
kubectl -n nrp-thingsboard patch postgresql thingsboard-timescaledb \
  --type=merge --patch-file dashboard/influxdb/runtime/timescaledb-resources.patch.yaml
```

The operator can restart the single database Pod during this change. Verify Pod readiness and
advancing rows in `telemetry.bridge_targets` after the resize. Reassess memory after historical
replay finishes. Favor cache performance while replay remains active.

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

The image copies every `.py` file in this directory into `/app` and starts each program by
path. A runtime program can import a sibling module here, and cannot import code from the rest
of the repository. Add each new file to `image-sources.txt`.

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
  python -m pytest tests/test_influx_runtime_images.py tests/test_influx_runtime_recovery.py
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
