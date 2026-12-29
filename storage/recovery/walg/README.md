# WAL-G archiver

We archive the WAL of a PostgreSQL primary with WAL-G from our namespace. No database restart
is necessary. The
[qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/walg-archiver-1222/README.md)
on December 22 covered failover, a receiver outage past the slot cap, and restores.

| Part      | What it does                                                                                                                   |
| --------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Receiver  | A Deployment runs `wal-g wal-receive` on the physical slot `ihv_walg_archive` and writes each finished WAL segment to East S3. |
| Backup    | A CronJob runs a remote `wal-g backup-push` over the replication protocol.                                                     |
| Check     | A CronJob runs `walg_archive_check.py` every 15 minutes. A failed run pages through `IHVCronJobRunFailed`.                     |
| Retention | A CronJob restores one backup each month and then deletes the backups and WAL older than 30 days. See [Retention](#retention). |

The `ihv-wal-g` image (`Dockerfile.wal-g`) holds WAL-G v3.0.10, `psql`, the check, and the
retention steps. The archived databases are in these manifests. All times are UTC.

| Database             | Manifest                                                                                                                      | Backup        | Retention    |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ------------- | ------------ |
| CVAT PostgreSQL West | [`vision/cvat/k8s/cvat-postgres-walg.yaml`](../../../vision/cvat/k8s/cvat-postgres-walg.yaml)                                 | Sunday, 09:17 | Day 2, 10:37 |
| TimescaleDB West     | [`sensors/influxdb/runtime/timescaledb-walg.yaml`](../../../sensors/influxdb/runtime/timescaledb-walg.yaml)                   | Sunday, 10:17 | Day 3, 10:37 |
| ThingsBoard native   | [`sensors/thingsboard/k8s/native/postgres-walg.yaml`](../../../sensors/thingsboard/k8s/native/postgres-walg.yaml)             | Sunday, 11:17 | Day 4, 10:37 |
| Map PostGIS West     | [`map/k8s/postgis-west-walg.yaml`](../../../map/k8s/postgis-west-walg.yaml)                                                   | Sunday, 12:17 | Day 5, 10:37 |
| Alert audit          | [`k8s/monitoring/alert-audit-postgres-walg.yaml`](../../../k8s/monitoring/alert-audit-postgres-walg.yaml)                     | Sunday, 10:47 | Day 6, 10:37 |
| Label Studio         | [`vision/label-studio/k8s/label-studio-postgres-walg.yaml`](../../../vision/label-studio/k8s/label-studio-postgres-walg.yaml) | Sunday, 11:47 | Day 7, 10:37 |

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
5. Copy a manifest above. Change the connection, the credentials, and `WALG_S3_PREFIX`. In the
   retention CronJob, set the restore image, `RESTORE_PG_BIN`, a free day of the month, and a
   scratch claim as large as the data volume. See [Retention](#retention).
6. Add the CronJobs to `k8s/monitoring/ihv-cronjob-alerts.yaml` and
   `k8s/monitoring/MONITOR_COVERAGE.md`. Add the manifest to the `targets` of
   `k8s/config/cluster-node-exclusions.json` and run `make cluster-nodes-sync`. Each Pod also
   keeps the `walg-archive` list: the nodes that cannot reach NRP S3.
7. Apply the manifest. Start one backup with `kubectl create job --from=cronjob/<backup>`. Then
   start one check in the same way.

## When the check fails

Each output line names the check. A `slot` line with `active=f` means no receiver holds the
slot. Read the receiver log. After a failover, the liveness probe restarts a receiver that
holds the old primary. The probe runs each 5 minutes, so the restart comes within 15 minutes.

In a planned switchover on CloudNativePG, the old primary stays in shutdown until that restart,
because its walsender waits for the receiver to confirm the last WAL. The operator waits up to
`switchoverDelay`, by default 1 hour. A check in that time fails on the slot, and `wal-verify`
can report `MISSING_LOST` on the new timeline. The new receiver uploads the history file of the
new timeline when it starts, and the next check passes. To end the wait sooner, restart the
receiver after the promotion with `kubectl rollout restart deployment/<receiver>`. The slot
keeps the WAL while the receiver restarts. On December 29 the switchover of the West Map
PostGIS writer waited 10 minutes for the probe.

A `slot` line with `wal_status=lost` means the receiver was down longer than the slot cap. The
receiver then fails with `cannot scan NULL into *string`. The archive has a gap, and only a new
base backup can start a new chain:

1. Drop the slot on the primary with `SELECT pg_drop_replication_slot('ihv_walg_archive')`.
   Patroni makes the slot again. Elsewhere the receiver makes it at its next start.
2. Restart the receiver.
3. Start a backup Job. The check verifies the WAL from the newest backup, so it passes again.

A `backup` line that fails means the newest backup is too old. Read the log of the last backup
Job. A `wal-verify` line with `MISSING_LOST` names a range of segments that the archive lacks.

## Retention

Our policy of December 22 keeps a weekly base backup and at least 30 days of base backups and
WAL. A restore check comes before anything goes. The CronJob `<archive>-retention` runs once a
month on its own day, in three steps:

1. `plan` lists the base backups. The boundary is the newest backup that finished 30 or more
   days ago. When no backup is that old, there is no boundary. Then `plan` picks the oldest
   backup for the restore check, and nothing goes.
2. `restore` runs `restore_check.sh`. It fetches the backup into the claim
   `<archive>-retention-scratch` and replays every archived segment after it. Then it counts
   the relations of each database and writes `restore.txt`. It fails when a database does not
   open, for example for a locale that the restore image lacks.
3. `purge` runs `wal-g delete before <boundary> --confirm`. It refuses unless all of these are
   true:
   - The restore passed.
   - The replay passed the stop point of the newest backup.
   - The boundary is still listed.
   - At least 4 backups remain from the boundary on.

`plan` and `restore` are init containers, so a failed step stops the run before `purge`. A
failed run pages through `IHVCronJobRunFailed`. A month with no successful run pages through
`IHVCronJobLastSuccessStale` after 33 days.

The scratch claim stays between runs, because NRP admission refuses the `ephemeral` volume
type. Each claim is as large as the writer's data volume, so a restore always fits. The script
first removes the files that an earlier run left, and a passed run empties the claim. Ceph
keeps the blocks that a restore wrote, and the next restore reuses them.

`restore` sets `WALG_TAR_DISABLE_FSYNC` and `WALG_S3_RANGE_BATCH_ENABLED` to `true`. On the
Ceph block claim, one fsync takes about 0.1 s. On December 22 a tar part of about 1,300 catalog
files streamed for more than two minutes, and S3 cut the read each time. PostgreSQL syncs the
data directory itself when recovery starts, and a cut read now resumes at its last byte.

The WAL-G binary needs glibc 2.34 or later. It runs in Ubuntu 22.04 and Debian 12 and 13
images. It does not run in Debian 11 images, or in Alpine images, which use musl. So `restore`
runs in these images, each with the PostgreSQL major version of its writer:

| Archive              | Restore image                                | Reason                                                               |
| -------------------- | -------------------------------------------- | -------------------------------------------------------------------- |
| CVAT PostgreSQL West | `ihv-wal-g`, PostgreSQL 18                   | The Bitnami image of the writer is Debian 11.                        |
| TimescaleDB West     | The Spilo image of the writer, PostgreSQL 16 | It has the TimescaleDB extension, on Ubuntu 22.04.                   |
| ThingsBoard native   | `cloudnative-pg/postgresql:16.9-bookworm`    | The 16.9 image of the writer is Debian 11. Both use the C collation. |
| Map PostGIS West     | `ihv-wal-g`, PostgreSQL 18                   | The image of the writer is Alpine.                                   |
| Alert audit          | `ihv-wal-g`, PostgreSQL 18                   | The same PostgreSQL 18 on Debian 13.                                 |
| Label Studio         | `ihv-wal-g`, PostgreSQL 18                   | The same PostgreSQL 18 on Debian 13.                                 |

A replay does not depend on the C library, but a query on a text index can. When we need the
data of a writer, we restore it in the image of that writer.

To check an archive now, run a drill:
`python -m storage.recovery.walg.restore_drill run --archive <archive> --out <folder>`. The
drill is a Job from the committed retention CronJob. Its `plan` and `restore` steps run as in
the monthly run. Its `purge` step only prints `plan.json` and `restore.txt`, so a drill deletes
nothing. The drill does not start while another run uses the scratch claim, or when the monthly
run can start before the drill ends. A drill reads the whole archive and fills the scratch
claim, so start it only with our approval. `render` writes the Job and starts nothing.

A manual run with `kubectl create job --from=cronjob/<archive>-retention` also deletes the
backups and WAL older than the boundary when every guard passes. Each step writes its result to
its own log: read it with `kubectl logs job/<job> -c plan`, then `-c restore` and `-c purge`.

## Restore

A restore runs in a Pod with the server version and the extensions of the database:

1. Set `WALG_TAR_DISABLE_FSYNC=true` and `WALG_S3_RANGE_BATCH_ENABLED=true`.
   [Retention](#retention) gives the reason.
2. Run `wal-g backup-fetch <data directory> LATEST`, or give a backup name.
3. Replace the configuration that the backup holds. Set
   `restore_command = 'wal-g wal-fetch %f %p'` and `recovery_target_timeline = 'latest'`. Add
   `recovery_target_name` or `recovery_target_time` to stop at an earlier point.
4. Create `recovery.signal` and start the server.

A restore copies `/usr/local/bin/wal-g` into the image of the database. That image keeps the C
library, so the collation and the index order stay the same. Where that image cannot run WAL-G,
use the image that [Retention](#retention) names for the archive. The `ihv-wal-g` image runs
PostgreSQL 18 on a newer C library. On December 22 it restored CVAT PostgreSQL West for a drill
that compared row counts, with a collation version warning. The qualification
[`render.py`](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/dev/walg-archiver-1222/qual/render.py)
writes an example restore Job.
