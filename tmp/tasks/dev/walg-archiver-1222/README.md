# Namespace WAL-G archiver, December 22

We asked on December 21 to prove our own WAL-G archiver with the production setup, and to turn
on WAL archiving for CVAT PostgreSQL West and TimescaleDB West. Times are UTC.

## Starting point

- CloudNativePG 1.31.0 removes in-tree `barmanObjectStore` archiving. The operator runs 1.29.2,
  and NRP has no Barman Cloud plugin (no `barmancloud.cnpg.io` API). Namespace access cannot
  install it.
- The [December 11 proof](../cnpg-backup-qualification-1211/walg-namespace-proof.log) ran WAL-G
  v3.0.10 in one Pod against an isolated fixture. `wal-g wal-receive` streamed WAL on a
  replication slot to East S3, a remote `wal-g backup-push` took a base backup over the
  replication protocol, and a restore stopped at a named point with the expected rows. The
  source kept `archive_mode = off`.
- That proof did not cover failover, the WAL that a slot keeps during a receiver outage, or a
  restore with the production layout.

| Database             | Layout                                                            | Archive now      |
| -------------------- | ----------------------------------------------------------------- | ---------------- |
| ThingsBoard native   | CloudNativePG, 3 instances, PostgreSQL 16.9, slot sync on         | In-tree, East S3 |
| Map PostGIS West     | CloudNativePG, 2 instances, our PostgreSQL 18.6 PostGIS image     | In-tree, East S3 |
| Alert audit          | CloudNativePG, 1 instance, our PostgreSQL 18.7 image              | In-tree, East S3 |
| Label Studio         | CloudNativePG, 1 instance, our PostgreSQL 18.7 image              | In-tree, East S3 |
| CVAT PostgreSQL West | StatefulSet `cvat-postgresql`, our Bitnami-layout PostgreSQL 18.6 | None             |
| TimescaleDB West     | Zalando Spilo, 1 instance, PostgreSQL 16, 2 permanent slots       | None             |

## Design

One archiver serves every layout, and it restarts no database:

- A Deployment runs `wal-g wal-receive` on a physical replication slot of the primary and
  writes each WAL segment to East S3. The slot keeps WAL on the primary while the receiver is
  down, up to `max_slot_wal_keep_size`.
- A CronJob runs a remote `wal-g backup-push` each day over the replication protocol.
- A check CronJob fails when the slot is not active or the archive falls behind. A failed run
  raises the existing failed-CronJob alert.
- A restore copies `wal-g` into the database's own image, which holds its server version and
  extensions.

## Steps

1. Build `ihv-wal-g` from the CloudNativePG PostgreSQL 18.7 image, with WAL-G v3.0.10 pinned by
   the SHA-256 of its release archive and binary. The binary needs only `libc` and `libm`.
2. Qualify the image on a throwaway West CloudNativePG cluster with the production layout:
   failover to a new timeline, a receiver outage up to `max_slot_wal_keep_size`, `wal-verify`,
   and a point-in-time restore across the timeline.
3. Turn on the archiver for CVAT PostgreSQL West.
4. Turn on the archiver for TimescaleDB West, with a permanent Patroni slot.

## Image

`storage/recovery/walg/Dockerfile.wal-g` runs `install_walg.py`, which checks both hashes. The
native image catalog, the CI matrix, and the build script name the `wal-g` component.

Pipeline 99346 (commit `a9aef706c`) passed every job. Publish job 213004 pushed
`ihv-wal-g@sha256:4e27f2fd432495acd2dc0f33072342f6f9a35fbb10753e48b893dc71e29de060`
([log](receipts/publish-213004.log)).

## Qualification

We made the throwaway West cluster `walg-qual-1222` from [cluster.yaml](qual/cluster.yaml) at
00:54. It has 2 instances, our PostgreSQL 18.7 alert-audit image, slot sync, and
`max_slot_wal_keep_size = 256MB`. It has no backup section. The receiver Deployment
([receiver.yaml](qual/receiver.yaml)) connects to the `-rw` Service as `streaming_replica` with
the client certificate and `verify-full`. [render.py](qual/render.py) makes the backup and
restore Jobs from the receiver spec. [step.sh](qual/step.sh) drives each SQL and WAL-G step.

| Test                                 | Result                                                                                                                                                                                                                                                                                                    | Log                                                                                                              |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| T1 stream                            | Pass. The receiver made the slot `ihv_walg_archive` itself. Segments reached East S3 in seconds.                                                                                                                                                                                                          | [t1-t2](qual/t1-t2.log)                                                                                          |
| T2 remote base backup                | Pass after a grant. The first run failed with `permission denied to examine "data_directory"`. After `GRANT pg_read_all_settings TO streaming_replica`, `base_000000010000000000000007` took 4 s.                                                                                                         | [backup-1](qual/backup-1.log), [grant](qual/grant.log), [t2](qual/t2.log)                                        |
| T3 slot sync                         | Pass. The standby got a copy of the slot at `0/9000000`.                                                                                                                                                                                                                                                  | [t3](qual/t3.log)                                                                                                |
| T4 failover, no probe                | Pass, 4 min late. We deleted the primary at 01:12:33, and `-2` became primary on timeline 2 at 01:12:42. The old primary's walsender held the receiver until its smart shutdown ended at 01:16:34. The receiver then restarted once and sent the rest. No WAL was lost.                                   | [t4](qual/t4-failover.log), [previous](qual/receiver-previous.log)                                               |
| T4b failover, liveness probe         | Pass in 79 s. The probe asks the `-rw` Service whether the slot is active. We deleted the primary at 01:31:39, and `-1` became primary on timeline 3. The kubelet killed the stale receiver at 01:32:55, and the new one sent `00000003.history` at 01:33:02.                                             | [t4b](qual/t4b-failover.log), [events](qual/t4b-receiver-events.log), [previous](qual/t4b-receiver-previous.log) |
| T5 `wal-verify`                      | Pass. Integrity and timeline are OK on timelines 1 to 3.                                                                                                                                                                                                                                                  | [t4-t5](qual/t4-t5.log), [t4b-t5](qual/t4b-t5.log)                                                               |
| T6 restore                           | Pass. The restore to the latest WAL gave rows 1 to 5 on timeline 3. The restore to `qual_rp2` stopped at the restore point with rows 1 to 4.                                                                                                                                                              | [latest](qual/t6-restore.log), [qual_rp2](qual/t6-restore-rp2.log)                                               |
| T7 receiver outage past the slot cap | Pass with manual repair. We stopped the receiver at 01:42:50 and wrote about 500 MB of WAL. The checkpoint at 01:45:10 marked the slot `lost` (`wal_removed`). The receiver then failed in a loop with `cannot scan NULL into *string`. We dropped the slot at 01:47:41, and the receiver made a new one. | [outage](qual/t7-outage.log), [back](qual/t7-receiver-back.log), [recover](qual/t7-recover.log)                  |
| T7 recovery                          | Pass. `base_00000003000000000000003D` took 30 s. A full `wal-verify` showed `FAILURE` with segments 13 to 3B missing. From backup 3 it showed `OK`. The restore from backup 3 gave rows 1 to 8 on timeline 4.                                                                                             | [verify](qual/t7-verify-from-backup-3.log), [restore](qual/t7-restore.log)                                       |

### What production needs

1. The replication role needs `pg_read_all_settings` for the remote base backup.
2. The receiver needs the liveness probe. Without it, a failover delays the archive until the
   old primary stops.
3. A lost slot stops the archive until we drop the slot and take a new base backup. The check
   CronJob must fail when the slot is not active or its `wal_status` is not `reserved`. It must
   also run `wal-verify --backup-name` from the newest backup. A full check shows the gap until
   we delete the older backups.
4. On CloudNativePG, the standby copy of a lost slot stays `reserved` at its old position until
   we drop the slot on the primary.
5. Our manifests name the pull secret `gitlab-registry-push`. The qualification named
   `gitlab-registry-pull`, which does not exist. The image pulled without it.

## Production

The check ships in the image.
[`walg_archive_check.py`](../../../../storage/recovery/walg/walg_archive_check.py) fails when
no receiver holds the slot, when the newest backup is too old, or when `wal-verify` from that
backup reports a lost segment. `wal-verify` exits 0 even when it reports `FAILURE`, so the
check reads its JSON. Against the qualification archive it passed, and it failed for a missing
slot and an old backup ([pass](qual/check-live-1.log), [fail](qual/check-live-2.log)). Pipeline
99353 published
`ihv-wal-g@sha256:b3569dd81db962dd73306c766733a12246fc10eb9ae69c3d2f87934544c08f16`
([log](receipts/publish-213018.log)).

Neither database restarted. The Pod UID and the restart count stayed the same.

| Database             | Change before the receiver                                                                                                                                                                                                                    | Record                                                                                    |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| CVAT PostgreSQL West | 02:06:54. `GRANT pg_read_all_settings TO streaming_replica`. `ALTER SYSTEM SET archive_timeout = '1800s'` and a reload, because the value was 0 and the newest segment was a day old. The values file carries the setting to the next deploy. | [cvat](cvat/live-enable.log), [before](cvat/live-before.txt)                              |
| TimescaleDB West     | 02:07:15. `GRANT pg_read_all_settings TO standby`. The server dry run of the slot patch changed only `patroni.slots.ihv_walg_archive`. Patroni made the slot at 02:09:20 with WAL reserved. Spilo already sets `archive_timeout` to 1800 s.   | [timescaledb](timescaledb/live-enable.log), [dry run](timescaledb/patch-dry-run-diff.txt) |

At 02:19:40 we applied both manifests, the CronJob alert rule, and the node review Role after
server dry runs ([apply](receipts/apply.log)). By 02:20:36 both receivers streamed with
`verify-full` ([start](receipts/receivers-start.log)). The CVAT receiver made its slot. The
TimescaleDB receiver sent `00000053.history` and segment `000000530000003B00000094`.

| Step                     | Result                                                                                                                                                                                                                                                                                                               | Record                                                                                                                                                                              |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CVAT first backup        | `base_000000010000000000000008` in 41 s.                                                                                                                                                                                                                                                                             | [backup](receipts/backup-initial.log)                                                                                                                                               |
| CVAT check               | Slot, backup, and `wal-verify` passed at 02:22.                                                                                                                                                                                                                                                                      | [check](receipts/check-initial-cvat.log)                                                                                                                                            |
| CVAT restore drill       | We switched the segment at 02:22:36 and restored the newest backup and WAL in a scratch Pod. Projects 1, tasks 26, jobs 39, users 3, and the newest task time matched the live database. The `ihv-wal-g` image warned of a collation version change (C library 2.31 to 2.41), so a real restore uses the CVAT image. | [live](cvat/restore-drill-live.log), [restore](cvat/restore-drill.log), [Job](cvat/restore-drill.yaml)                                                                              |
| TimescaleDB first backup | The node `k8s-chase-ci-07.calit2.optiputer.net` failed at 02:25:39, and its eviction failed the Job. We added the rule that ignores an evicted Pod to all four CronJobs at 02:27:07. The second run wrote `base_000000530000003B00000097` (3.05 GB in 38 objects) in 10.5 min.                                       | [node](timescaledb/backup-initial-node.txt), [Job](timescaledb/backup-initial-job-conditions.txt), [apply](receipts/apply-2.log), [backup](receipts/backup-initial-timescaledb.log) |
| TimescaleDB check        | The scheduled run at 02:26 failed, because the archive held no base backup yet. The run at 02:38 passed the slot, backup, and `wal-verify` checks.                                                                                                                                                                   | [02:26](timescaledb/check-scheduled-0226.log), [02:38](receipts/check-initial-timescaledb.log)                                                                                      |

The evicted first run left 0.31 GB in `base_000000530000003B00000096` with no sentinel, so
`backup-list` skips it. No Job deletes archive objects. A weekly TimescaleDB base backup adds
about 3 GB, and the CVAT archive holds 27 MB ([sizes](receipts/archive-sizes.txt)).

## Qualification cluster delete

We approved the delete on December 22. Before it, we saved the Cluster, claim, receiver, and
Certificate specs and the object list ([objects](qual-delete/objects-before.txt),
[Cluster](qual-delete/cluster-before-delete.yaml),
[claims](qual-delete/pvc-before-delete.yaml),
[receiver](qual-delete/receiver-before-delete.yaml),
[Certificate](qual-delete/certificate-before-delete.yaml)). The archive held only test rows.

| Time (UTC) | Step                                                                                                                                                                                                                 |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 03:45:54   | We scaled the receiver to 0, so no stream wrote to the prefix.                                                                                                                                                       |
| 03:46:00   | The Job [s3-delete](qual-delete/s3-delete-job.yaml) ran `wal-g delete everything FORCE --confirm` on `IHV/BACKUPS/walg-qualification/walg-qual-1222`. The prefix held 35 objects (18,268,528 bytes) before, 0 after. |
| 03:46:28   | We deleted the six qualification Jobs and the receiver Deployment.                                                                                                                                                   |
| 03:46:30   | We deleted the Cluster with its UID as a precondition ([options](qual-delete/delete-options.json)). Its four 2 Gi claims were gone at 03:46:45.                                                                      |
| 03:46:45   | We deleted the Certificate and its server Secret. No `walg-qual` object is left.                                                                                                                                     |

[Delete log](qual-delete/delete.log)

## CloudNativePG archives

We approved the move on December 22, because CloudNativePG 1.31.0 removes the in-tree barman
archive. In phase 1, WAL-G runs next to barman on the four clusters. No database restarted.
[`enable.sh`](cnpg/enable.sh) gives the replication role `pg_read_all_settings` and applies
each manifest after a server dry run. It waits until the receiver holds the slot, and it runs
the first base backup. It applies the check CronJob only after that backup, because the check
fails on an archive with no base backup.

Label Studio had no slot cap. At 03:58:22 we set `max_slot_wal_keep_size` to 2GB in the Cluster
spec. The operator reloaded the value, and the postmaster start time stayed at December 21
04:31 UTC. The other three clusters already capped the slot at 4GB or 2GB. Each cluster keeps
the operator's default `archive_timeout` of 5 min.

| Database           | Grant    | Slot active | First base backup                                                      | Check            |
| ------------------ | -------- | ----------- | ---------------------------------------------------------------------- | ---------------- |
| ThingsBoard native | 03:58:24 | 03:58:50    | `base_0000000B0000008D000000F0`, 14.58 GB (3.54 GB stored) in 10.7 min | Passed, 04:10:06 |
| Label Studio       | 03:58:26 | 03:58:52    | `base_000000010000000000000023`, 0.04 GB in 11 s                       | Passed, 04:10:11 |
| Map PostGIS West   | 04:14:00 | 04:14:18    | `base_000000100000007500000014`, 15.96 GB (2.35 GB stored) in 35.7 min | Passed, 04:50:28 |
| Alert audit        | 04:14:02 | 04:14:19    | `base_000000050000001600000093`, 0.04 GB in 25 s                       | Passed, 04:50:30 |

The Map PostGIS West and alert audit receivers started after the rolling restarts of
[node-restarts-1222](../../k8s/node-restarts-1222/README.md) ended at 04:13:21. Records:
[first run](cnpg/enable-1.log), [second run](cnpg/enable-2.log), state
[before](cnpg/live-before-0358.txt) and [after](cnpg/live-after-0358.txt) the first run, and
[before](cnpg/live-before-0413.txt) and [after](cnpg/live-after-0413.txt) the second run. The
Pod start times, restart counts, and postmaster start times did not change.

### Slots and replica clusters

The operator copies the slot `ihv_walg_archive` to the standbys of the same cluster. There the
slot is inactive and reserved, so a new primary keeps it after a failover
([standbys](cnpg/standby-slots.txt)). A replica cluster in another region cannot hold a slot on
its source. CloudNativePG fixes `primary_slot_name`, and a server dry run that set it failed
with "Can't set fixed configuration parameter". Such a copy streams with no slot. When its
source no longer keeps the WAL that it needs, it catches up only from the barman archive
([clusters](cnpg/replica-sources.txt)):

| Archive            | Copies that read it                                                                                      |
| ------------------ | -------------------------------------------------------------------------------------------------------- |
| ThingsBoard native | `thingsboard-postgres-pacific` and `thingsboard-postgres-south-east`, both hibernated                    |
| Map PostGIS West   | `map-postgis-east-recovery-20261116`, running                                                            |
| Alert audit        | The drill cluster `ihv-alert-audit-wal-restore-1211-r2` restored from it once, and it no longer reads it |
| Label Studio       | None                                                                                                     |

Phase 2 removes `barmanObjectStore`. For alert audit and Label Studio, no running copy needs
the barman archive. For ThingsBoard native and Map PostGIS West, the copies lose their catch-up
path, so phase 2 waits for our choice. On December 22 we chose to remove it from all four at
once. [Barman removal](#barman-removal)

## Retention

We chose the policy on December 22: a weekly base backup, at least 30 days of base backups and
WAL, and a monthly check that restores the backups before it deletes older ones. At 04:59:31
the CVAT backup moved from daily at 10:17 to Sunday at 09:17, and its check allows a backup age
of 170 hours. The CronJob alert gives it the 8-day window of the other weekly backups. A server
dry run changed only the two CronJobs and the alert rule
([apply](retention/cvat-weekly-apply.log)).

### Monthly restore and purge

Each archive manifest now ends with the CronJob `<archive>-retention`. It runs on day 2 to 7 of
each month at 10:37 UTC, one archive each day. The steps and the restore images are in the
[runbook](../../../../storage/recovery/walg/README.md#retention).

- Pipeline 99380 published
  `ihv-wal-g@sha256:563ebf5ccee37cd8838c68e072bf7d3ec52878e7b2f481f1a076211027365466` from
  `5be0de26d`. Against `b3569dd8`, it adds only `walg_retention.py` and `restore_check.sh`. The
  base image, WAL-G v3.0.10, and `psql` 18.7 stay the same. `image_pins update` moved the 18
  receiver, backup, and check references to it, so each archive runs one image.
  [Pins](retention/pins-update.txt)
- Every container sets `GOMAXPROCS=1` and has requests equal to its limits, with
  `ephemeral-storage`. The restore step has 1200m CPU and 1200Mi of memory.
- Each scratch claim is as large as the data volume of its writer: 20Gi for CVAT, 100Gi for
  TimescaleDB, 40Gi for ThingsBoard native, 50Gi for Map, and 10Gi each for the alert audit and
  Label Studio. Ceph allocates only the blocks that a restore writes.
- `make cluster-nodes-sync` added the six CronJobs to the node consumer index, the node review
  Role, and the placement rule. The index now has 87 consumers. At 20 s for each read, the
  review Job needs 87 × 20 + 120 = 1860 s when all reads time out, so its deadline went from
  1800 s to 2400 s.
- `IHVCronJobRunFailed` and `IHVCronJobRunNearDeadline` watch the six CronJobs. The stale rule
  gives them 33 days: the longest month, plus 6 hours of run time and 2 days of margin.

## Receiver CPU

From 05:57:14 to 05:58:10 UTC, a script applied the six manifests as committed at `9b94da13e`
between two scheduled checks. Each receiver got `GOMAXPROCS=1`, and the ThingsBoard native
CronJobs got requests equal to their limits. Each receiver restarted once. At 05:58 one check
Job for each archive passed: the slot was active and `reserved`, and `wal-verify` found no gap.
At 05:58 all six receivers ran on `nautilus-it-cpu17.fullerton.edu`.
[Script](receivers/apply.sh) [Log](receivers/apply.log) [Diffs](receivers/)

### Admission refused the scratch volume

At 06:12 UTC a script applied the six manifests at `4a9ba4c9a`. Each receiver restarted once on
`563ebf5c`, and at 06:14 the six checks passed. [Apply](retention/apply.log)

At 06:14 the six qualification Jobs could not create a Pod. The NRP Gatekeeper policy
`psp-volume-types` refuses the `ephemeral` volume type. It admits `persistentVolumeClaim`,
`emptyDir`, `configMap`, `secret`, `projected`, `downwardAPI`, `image`, and `nfs`. We deleted
the six Jobs, which had no Pod and no claim. [Events](retention/qual-0613-admission-denied.txt)
[Delete](retention/qual-0613-delete.txt)

So each archive now has a standing claim `<archive>-retention-scratch` of the same size, and
the Pod sets `fsGroupChangePolicy: OnRootMismatch`. A standing claim keeps the files of a
failed run, so `restore_check.sh` now removes them before the fetch. It also fails when a
database does not open, and it stops the restored server when it ends early. A test gives one
database a locale that the system lacks, and the script now fails on it.

### Qualification of the monthly run

We started Jobs from the six retention CronJobs in five rounds. No backup is 30 days old yet,
so each run restored the newest backup and deleted nothing (`purge: none`). The first run with
a boundary comes in February. [Jobs](retention/) [Watch logs](retention/watch.log)

Round 1 started at 06:31 UTC on `563ebf5c`. CVAT, Map, alert audit, and Label Studio passed.
The TimescaleDB plan stopped with `user: unknown userid 101`, because `ihv-wal-g` knows only
UID 26. Commit `b7314d4f7` runs the Pod as UID 26 and only the Spilo restore step as 101:103.
The run at 06:33 then passed its plan. Round 2 started at 06:44 on `51ceae1b`, and the four
small archives passed again.

### The restore stalled on the first tar part

The ThingsBoard native and TimescaleDB restores read `part_001` five times each from 06:32, and
each read ended with `read object content from "default": unexpected EOF`. The 17 other parts
of ThingsBoard native, 3.3 GiB in all, finished within one minute. Map read `part_001` again
once in round 1 and twice in round 2, and then passed.

`part_001` holds the start of the data directory: `base/1`, `base/4`, `base/5`, and the catalog
of the database. For ThingsBoard native, that is about 1,300 files and 39 MiB. WAL-G wrote one
file each 0.1 s, because it calls fsync after each file on the Ceph block claim. So the part
streamed for 2 min 15 s to 2 min 30 s, and S3 cut the read each time. WAL-G then reads the
whole part again, so no attempt could finish.

Commit `7f9c0f619` sets `WALG_TAR_DISABLE_FSYNC` and `WALG_S3_RANGE_BATCH_ENABLED` to `true` in
each restore step. Both are WAL-G v3.0.10 settings. PostgreSQL syncs the data directory itself
when recovery starts, and a cut read now resumes at its last byte. The runbook's Restore steps
set the same two settings, because a real restore of these archives would stall in the same
way. At 06:57 we stopped the two stalled Jobs. Their claims stay, and the next run removes the
partial files. [Logs](retention/stalled-0631/) [Stop](retention/stalled-0631/delete.txt)

Round 3 started at 06:59 on `7f9c0f619`. Five archives passed with no second read of any part:

| Archive            | Run   | Replay end    | Timeline | Relations of the database |
| ------------------ | ----- | ------------- | -------- | ------------------------- |
| CVAT               | 57 s  | `0/A000168`   | 2        | `cvat` 873                |
| Alert audit        | 52 s  | `16/95007AE8` | 6        | `ihv_alert_audit` 432     |
| Label Studio       | 62 s  | `0/2500C440`  | 2        | `label_studio` 997        |
| Map PostGIS West   | 101 s | `75/3517CA18` | 17       | `ihv-cenic` 1002          |
| ThingsBoard native | 111 s | `8E/140A2388` | 12       | `thingsboard` 1755        |

In round 2 the four small archives took 153 s to 584 s.

### A node that cannot reach NRP S3

The TimescaleDB runs of round 3 (06:59) and round 4 (07:06) both ran on
`nautilus-it-gpu06.fullerton.edu`. In each, `wal-g backup-list` did not answer, and the plan
stopped at its 300 s limit. At 07:06 the same command answered in 2 s from the receiver. From
the plan container on gpu06, the TCP connection to `s3-east` opened in 0.14 s, but the TLS
handshake timed out. TLS to `s3-west` and `gitlab-registry.nrp-nautilus.io` also timed out, and
TLS to `github.com` took 0.07 s. [Probes](retention/gpu06-tls-probe.txt)

The registry already kept gpu06 out of the CVAT backups after three failures on November 19. No
list of the WAL-G workloads held it. The new profile `walg-archive` holds gpu06, and each
receiver and CronJob of the six archives now reads it. A test checks that each Pod avoids every
node of the profile.

At 07:05:00 the ThingsBoard native receiver lost its replication stream with
`receive message failed: unexpected EOF`. The container restarted at 07:05:01 and resumed from
its slot. The primary `thingsboard-native-postgres-5` did not change, and the check at 07:11
passed.

From 07:27:08 to 07:28:00 a script applied the six manifests at `bd14909ad` between two
scheduled checks. Each receiver restarted once, and at 07:28 the six checks passed.
[Apply](retention/apply-profile.log) Round 5 started at 07:29 on
`nautilus-it-cpu07.fullerton.edu`, on the same site as gpu06. TimescaleDB passed in 230 s with
no second read of any part: replay to `3B/A011BDA0` on timeline 84, and `timescaledb` opened
with 1914 relations. So the fault belongs to gpu06, not to its site.

At 09:56 UTC five WAL-G checks ran on `nautilus-it-gpu05.fullerton.edu` and failed with the
same time-out. All six checks passed again at 10:11 UTC on other nodes. A probe at 10:24 UTC
found the same TLS fault from gpu05 and gpu06, while a control Pod on
`nautilus-it-cpu12.fullerton.edu` reached all three hosts.
[Evidence](../data-protection-check-1222/README.md#tls-from-fullerton-gpu-05) So the profile
`walg-archive` now holds gpu05 too.

At 11:16:24 UTC `make cluster-nodes-deploy` published the registry at `f787f32be`. From
11:16:53 to 11:17:40 a script applied the six manifests between two scheduled checks. Each
receiver restarted once, and the six checks passed from 11:18:26 to 11:19:02.
[Apply](retention/apply-gpu05.log)

## Barman removal

On December 22 we chose to remove the barman archive from all four clusters at once, before
CloudNativePG 1.31.0 removes it. The copies keep streaming from their source with no slot. A
copy that falls behind the WAL that its source keeps needs a new base backup. Commit
`a36593b39` holds the change, and `ca1aa39f8` wraps one docstring line for lint. The test
`test_no_cloudnativepg_manifest_uses_the_barman_archive` fails when a tracked Cluster, external
cluster, or ScheduledBackup uses barman.
[Test](../../../../tests/storage/recovery/walg/test_walg_manifests.py)

CloudNativePG 1.29.2 keeps `/controller/manager wal-archive` as the archive command. With no
`barmanObjectStore` and no plugin, the command returns success and stores nothing
([archiver.go](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/pkg/management/postgres/archiver/archiver.go#L179-L187)).
So PostgreSQL keeps recycling WAL, and WAL-G gets the WAL from the slot.

| Time (UTC)           | Step                                                                                                                                                                                                                                                      |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 11:34:08 to 11:34:12 | Deleted the four ScheduledBackups `*-base-daily`, 11 minutes before the alert-audit run. Their owner reference was `none`, so the 26 Backup records in `ihv-cenic` and the 12 in `nrp-thingsboard` stay. [Saved](cnpg-phase2/delete-scheduledbackups.txt) |
| 11:35:16             | Applied Label Studio first, as the canary. [Apply](cnpg-phase2/apply-label-studio.txt)                                                                                                                                                                    |
| 11:36:05 to 11:36:08 | Applied alert audit and Map PostGIS West. [Apply](cnpg-phase2/apply-alert-audit-map-west.txt)                                                                                                                                                             |
| 11:36:43             | Applied ThingsBoard native, with `wal_keep_size` 4GB. [Apply](cnpg-phase2/apply-thingsboard-native.txt)                                                                                                                                                   |
| 11:38:01 to 11:38:05 | Applied the Map and ThingsBoard copies. [Apply](cnpg-phase2/apply-copies.txt)                                                                                                                                                                             |
| 11:39:18             | Deleted the CronJob `ihv-wal-archive-receipt-check`, after we saved it and its last logs. [Delete](cnpg-phase2/delete-receipt-check.txt)                                                                                                                  |
| 11:39:24 to 11:39:31 | Applied the mirror refresh schedule `40 4,16 * * *` and the CronJob alert rule. [Apply](cnpg-phase2/apply-refresh-alerts.txt)                                                                                                                             |
| 11:39:41 to 11:39:52 | Ran `make cluster-nodes-deploy` at `a36593b39`: ConfigMaps, review Role, and placement rule. [Deploy](cnpg-phase2/cluster-nodes-deploy.txt)                                                                                                               |
| 11:41                | The six scheduled WAL-G checks passed. [Checks](cnpg-phase2/checks-1141.txt)                                                                                                                                                                              |

Before each apply, a client-side `kubectl diff` showed only the removed `backup` block, and for
ThingsBoard native also `wal_keep_size` 2048MB to 4GB. After each apply we wrote a checkpoint
and switched the WAL segment. The archive command succeeded, the failed count stayed at its
earlier value, and the receiver stored the segment within 2 s:

| Database           | Postmaster start | Switched segment           | Archived | Receiver stored |
| ------------------ | ---------------- | -------------------------- | -------- | --------------- |
| Label Studio       | Dec 21 04:31:24  | `000000010000000000000026` | 11:35:37 | 11:35:38        |
| Alert audit        | Dec 22 04:12:58  | `0000000500000016000000A2` | 11:36:16 | 11:36:18        |
| Map PostGIS West   | Dec 22 04:07:32  | `00000010000000750000006F` | 11:36:20 | 11:36:21        |
| ThingsBoard native | Oct 12 17:47:14  | `0000000B0000008E0000004C` | 11:36:53 | 11:36:54        |

The Pod UIDs, restart counts, and postmaster start times did not change. The only cluster event
was "Updating Cluster Role", which drops the instance's access to the barman S3 Secret.
ThingsBoard native reloaded `wal_keep_size`, no setting waited for a restart, and its WAL
volume held 2.3 GB of 10 GB. [Before](cnpg-phase2/state-before.txt),
[Label Studio](cnpg-phase2/after-label-studio.txt),
[alert audit and Map PostGIS West](cnpg-phase2/after-alert-audit-map-west.txt),
[ThingsBoard native](cnpg-phase2/after-thingsboard-native.txt)

### Copies

`restore_command` has the `sighup` context on PostgreSQL 18 and 16, so a copy reloads it when
its barman source goes. The ThingsBoard East diff also changed `cpu: "1"` to `cpu: 1000m`. The
operator compares container resources with `equality.Semantic.DeepEqual`
([podspec_diff.go](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/pkg/specs/podspec_diff.go#L238)),
which compares quantities by value, so no rollout followed. ThingsBoard East had no
`last-applied` annotation, so kubectl merged the manifest into it and removed no field. The
three running copies kept their Pods and postmaster start times, and they streamed with 2 to 10
s of replay lag. The hibernated copies stayed hibernated.
[Copies](cnpg-phase2/after-copies.txt)

ThingsBoard native wrote 2017 segments in 7 days, about 288 a day or 4.6 GB. The runbook caps
the kept WAL at half of the 10 GB WAL volume. So the primary keeps 4 GB, about 21 hours, and
`thingsboard-mirror-refresh` runs at 04:40 and 16:40 UTC. Each refresh needs about 12 hours of
that WAL.

### Retired checks

The receipt check read barman receipts for alert audit, Map PostGIS West, and ThingsBoard
native, so it had nothing left to check. Its last failed run, at 07:36 UTC, ran on
`nautilus-it-gpu06.fullerton.edu` and timed out in the TLS handshake to NRP S3. The profile
`walg-archive` did not cover it. [Log](cnpg-phase2/receipt-check-29965416.log)
[CronJob](cnpg-phase2/receipt-check-cronjob.yaml) The module `wal_archive_receipt_check.py`
stays in the alert-audit-backup image until its next rebuild.

The old barman objects stay under `IHV/BACKUPS/cnpg-wal/` and `IHV/BACKUPS/cnpg-wal-trial/`.
The database images keep the barman-cloud tools for a restore to a point before December 22.

### Drill cluster delete

With our approval we deleted `ihv-alert-audit-wal-restore-1211-r2` at 11:43:18 UTC. A barman
restore made it on December 11 from backup `20261211T182656` of the alert-audit trial archive.
It held an 18 MB `ihv_alert_audit` database and had no checkpoint after 18:42 UTC that day, so
it held no new data. Its claims, 10 Gi of data and 5 Gi of WAL on `rook-ceph-block-east`, were
gone at 11:43:35. No tracked manifest created it. [Cluster](drill-cluster-delete/cluster.yaml)
[Claims](drill-cluster-delete/pvcs.txt) [Databases](drill-cluster-delete/databases.txt)
[Delete](drill-cluster-delete/delete.txt)
