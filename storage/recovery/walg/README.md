# WAL-G archiver

We archive the WAL of a PostgreSQL primary with WAL-G from our namespace. No database restart
is necessary. The [qualification](../../../tmp/tasks/dev/walg-archiver-1222/README.md) on
December 22 covered failover, a receiver outage past the slot cap, and restores.

| Part     | What it does                                                                                                                   |
| -------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Receiver | A Deployment runs `wal-g wal-receive` on the physical slot `ihv_walg_archive` and writes each finished WAL segment to East S3. |
| Backup   | A CronJob runs a remote `wal-g backup-push` over the replication protocol.                                                     |
| Check    | A CronJob runs `walg_archive_check.py` every 15 minutes. A failed run pages through `IHVCronJobRunFailed`.                     |

The `ihv-wal-g` image (`Dockerfile.wal-g`) holds WAL-G v3.0.10, `psql`, and the check. The
archived databases are in these manifests. The backup times are UTC.

| Database             | Manifest                                                                                                                      | Backup        |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ------------- |
| CVAT PostgreSQL West | [`vision/cvat/k8s/cvat-postgres-walg.yaml`](../../../vision/cvat/k8s/cvat-postgres-walg.yaml)                                 | Sunday, 09:17 |
| TimescaleDB West     | [`sensors/influxdb/runtime/timescaledb-walg.yaml`](../../../sensors/influxdb/runtime/timescaledb-walg.yaml)                   | Sunday, 10:17 |
| ThingsBoard native   | [`sensors/thingsboard/k8s/native/postgres-walg.yaml`](../../../sensors/thingsboard/k8s/native/postgres-walg.yaml)             | Sunday, 11:17 |
| Map PostGIS West     | [`map/k8s/postgis-west-walg.yaml`](../../../map/k8s/postgis-west-walg.yaml)                                                   | Sunday, 12:17 |
| Alert audit          | [`k8s/monitoring/alert-audit-postgres-walg.yaml`](../../../k8s/monitoring/alert-audit-postgres-walg.yaml)                     | Sunday, 10:47 |
| Label Studio         | [`vision/label-studio/k8s/label-studio-postgres-walg.yaml`](../../../vision/label-studio/k8s/label-studio-postgres-walg.yaml) | Sunday, 11:47 |

## Add a database

1. Give the replication role `pg_read_all_settings`. The remote backup reads `data_directory`.
2. Set `max_slot_wal_keep_size` on the primary. It limits the WAL that the slot keeps during a
   receiver outage. Keep it at or below half of the WAL volume. On CloudNativePG, set it in
   `spec.postgresql.parameters`. The operator reloads the value with no restart.
3. Set `archive_timeout`. The receiver writes only finished segments, so this value limits how
   far the archive can fall behind a quiet primary. CloudNativePG sets 5 min by default.
4. On Patroni, declare the slot in `patroni.slots`. Patroni drops a slot that it does not
   manage. On CloudNativePG, the receiver makes the slot, and the operator copies it to the
   standbys of the same cluster. A new primary then keeps the slot after a failover. A replica
   cluster cannot hold a slot on its source, because `primary_slot_name` is a fixed parameter.
5. Copy a manifest above. Change the connection, the credentials, and `WALG_S3_PREFIX`.
6. Add the CronJobs to `k8s/monitoring/ihv-cronjob-alerts.yaml` and
   `k8s/monitoring/MONITOR_COVERAGE.md`. Add the manifest to the `targets` of
   `k8s/config/cluster-node-exclusions.json` and run `make cluster-nodes-sync`.
7. Apply the manifest. Start one backup with `kubectl create job --from=cronjob/<backup>`. Then
   start one check in the same way.

## When the check fails

Each output line names the check. A `slot` line with `active=f` means no receiver holds the
slot. Read the receiver log. After a failover, the liveness probe restarts a receiver that
holds the old primary.

A `slot` line with `wal_status=lost` means the receiver was down longer than the slot cap. The
receiver then fails with `cannot scan NULL into *string`. The archive has a gap, and only a new
base backup can start a new chain:

1. Drop the slot on the primary with `SELECT pg_drop_replication_slot('ihv_walg_archive')`.
   Patroni makes the slot again. Elsewhere the receiver makes it at its next start.
2. Restart the receiver.
3. Start a backup Job. The check verifies the WAL from the newest backup, so it passes again.

A `backup` line that fails means the newest backup is too old. Read the log of the last backup
Job. A `wal-verify` line with `MISSING_LOST` names a range of segments that the archive lacks.

## Restore

A restore runs in a Pod with the server version and the extensions of the database:

1. Run `wal-g backup-fetch <data directory> LATEST`, or give a backup name.
2. Replace the configuration that the backup holds. Set
   `restore_command = 'wal-g wal-fetch %f %p'` and `recovery_target_timeline = 'latest'`. Add
   `recovery_target_name` or `recovery_target_time` to stop at an earlier point.
3. Create `recovery.signal` and start the server.

A restore copies `/usr/local/bin/wal-g` into the image of the database. That image keeps the C
library, so the collation and the index order stay the same. The `ihv-wal-g` image runs
PostgreSQL 18 on a newer C library. On December 22 it restored CVAT PostgreSQL West for a drill
that compared row counts, with a collation version warning. The qualification
[`render.py`](../../../tmp/tasks/dev/walg-archiver-1222/qual/render.py) writes an example
restore Job.
