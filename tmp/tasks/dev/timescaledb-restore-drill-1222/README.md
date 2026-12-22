# TimescaleDB restore drill, December 22

TODO: "Run a TimescaleDB restore drill: copy `wal-g` into the Spilo image and restore the
newest backup in a scratch Pod. Compare row counts with the live database."

## Setup

- Job `nrp-thingsboard/thingsboard-timescaledb-restore-drill-1222` (UID
  `519b3bc0-18f3-43ce-910f-cf4ed22e73d7`), Pod
  `thingsboard-timescaledb-restore-drill-1222-gs88x` (UID
  `eac6cb41-e2d4-4a77-afd6-24ee9b2621d2`) on `nautilus-it-cpu03.fullerton.edu`. Spec:
  [drill-job.yaml](drill-job.yaml).
- The Job reuses the restore step of the CronJob `thingsboard-timescaledb-walg-retention`: the
  Spilo image `ihv-timescaledb-spilo@sha256:b3a1052a`, `wal-g` from `ihv-wal-g` `51ceae1b`, the
  same environment and users, and the scratch claim
  `thingsboard-timescaledb-walg-retention-scratch`. It also keeps both Fullerton GPU 05 and 06
  off the Pod.
- It differs in two points. It restores the newest backup by name, and it keeps the restored
  server running for at most 3 hours so that we can count rows. When the server stops, the
  script removes its files from the claim. It uses the file names of `restore_check.sh`, so the
  next monthly run also removes any leftovers.

## Restore

| Item                       | Value                                                                                 |
| -------------------------- | ------------------------------------------------------------------------------------- |
| Backup                     | `base_000000530000003B00000097` (December 22, 02:27 to 02:37 UTC)                     |
| Fetch                      | 11:19:05 to 11:21:23 UTC                                                              |
| Replay                     | 21 segments, 11:21:23 to 11:21:53 UTC                                                 |
| Redo done                  | `3B/A812E228`                                                                         |
| Last transaction           | 2026-12-22 11:07:33.968617 UTC                                                        |
| Timeline                   | The restored server left recovery on the new timeline 84. `pg_is_in_recovery()` false |
| Relations in `timescaledb` | 1,914                                                                                 |

## Tables

The `timescaledb` database holds six tables in the schema `telemetry`:

- `device_telemetry` is the only hypertable (169 daily chunks). Its newest row is from
  2026-09-07, so its count must match exactly.
- `bridge_points` is a plain table of 52 million rows (20 GB). The bridge inserts with
  `ON CONFLICT DO NOTHING` and never deletes. So, for rows before a fixed time, a live count
  under the restored count means lost rows. A live count over it means rows that arrived after
  the replay end.
- `bridge_targets`, `bridge_state`, `bridge_repairs`, and `bridge_target_repairs` are small
  state tables.

Cutoff: 2026-12-22 11:00:00 UTC, the hour before both restored bridge watermarks (11:07:23 and
11:07:33 UTC).

The live counts ran on the standbys `thingsboard-timescaledb-east-0` (25 s behind the primary)
and `thingsboard-timescaledb-pacific-0`, so that the scans put no load on the West primary.

## Results

All counts match. No row before the cutoff is missing from the backup, and no row is extra.

| Table                               | Restored   | Live       | Note                                                                    |
| ----------------------------------- | ---------- | ---------- | ----------------------------------------------------------------------- |
| `device_telemetry`                  | 15,185,934 | 15,185,934 | All rows, 2026-01-22 to 2026-09-07                                      |
| `bridge_points`, bucket `ihv`       | 51,967,064 | 51,967,064 | Rows before the cutoff, 482 days, each day equal                        |
| `bridge_points`, bucket `ihv-lsn50` | 798,374    | 798,374    | Rows before the cutoff, 325 days, each day equal. Newest row 2026-07-31 |
| `bridge_state`                      | 2 rows     | 2 rows     | Same watermarks                                                         |
| `bridge_repairs`                    | 19         | 19         | Same newest attempt, 2026-08-07                                         |
| `bridge_target_repairs`             | 0          | 0          |                                                                         |
| `bridge_targets`                    | 2 rows     | 2 rows     | The live watermarks moved on to 12:55 UTC, as expected                  |

[compare.txt](compare.txt) holds the comparison output of [compare.py](compare.py).

### How we counted

1. [counts.sql](counts.sql) ran once on each side, as one scan of each table. On the restored
   server it took 45 minutes ([counts-restored.txt](counts-restored.txt)). The restored scan
   also gives 51,967,064 `ihv` rows before the cutoff, by a second path.
2. On the East standby, `device_telemetry` gave its count. After 13 minutes the standby
   canceled the `bridge_points` scan: "canceling statement due to conflict with recovery". The
   standby replays vacuum records of the primary, and a long scan can still need the old row
   versions ([counts-live-east.txt](counts-live-east.txt)). We did not change the standby
   settings, and we did not move the 20 GB scan to the primary.
3. So we counted `bridge_points` per bucket and day instead: 807 short index-only scans of the
   primary key, in [days.sql](days.sql). A recovery conflict can cancel only one short
   statement, and none did. We split the days into shares to finish sooner:
   - East standby: `ihv` 2025-08-28 to 2026-08-24 ([days-live-east.txt](days-live-east.txt)).
   - Pacific standby, 3 s behind the primary: `ihv` from 2026-08-25 and all `ihv-lsn50` days
     ([days-pacific.sql](days-pacific.sql), [days-live-pacific.txt](days-live-pacific.txt)).
   - Restored server: three sessions over the same days
     ([days-restored.txt](days-restored.txt), [days-mid.sql](days-mid.sql),
     [days-restored-mid.txt](days-restored-mid.txt),
     [days-restored-tail.txt](days-restored-tail.txt)).
4. We stopped each share run when it passed its last day and ended its leftover database
   session. Session 888 on the restored server and session 30107 on the East standby were ours.
5. The East standby gave the live state tables at 12:55 UTC
   ([state-live-east.txt](state-live-east.txt)).

The 48 "hour differs" lines and the "live 0" totals in [compare.txt](compare.txt) come from the
canceled East scan, which gave no `bridge_points` rows. They are not data differences.

## Cleanup

- At 12:55:58 UTC we stopped the restored server with `pg_ctl`. The script removed its files
  from the claim at 12:56:11 UTC, and the Job completed. Logs: [pod-drill.log](pod-drill.log),
  [pod-tools.log](pod-tools.log). YAML: [job.yaml](job.yaml), [pod.yaml](pod.yaml). The Job
  deletes itself 24 hours after it ends.
- When it started, the script also removed the small files that the qualification run
  `qual5-0729` left on the claim: `postgres.log`, `restore.conf`, the socket folder,
  `pg_hba.conf`, and `pg_ident.conf`. Its data folder was already gone. `restore_check.sh`
  removes the same files when it starts, and the `qual5` Pod log keeps that run's output.
- Nothing in S3 changed. `wal-g` only fetched.

## What we learned

- A full restore of the newest TimescaleDB backup takes under 3 minutes: 2 minutes 18 seconds
  of fetch and 30 seconds of replay for 21 segments.
- Long scans on the standbys fail with recovery conflicts. Count a large table on a standby in
  short statements.
- On the scratch claim, cold index scans of `bridge_points` run at about 3 to 5 days per minute
  for each session.
