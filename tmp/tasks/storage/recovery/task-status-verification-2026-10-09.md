# October 9 task status verification

Fresh checks close completed verification gates and correct stale task records. They preserve
active West cutovers, original claims, source data, deadlines, and existing node exclusions.
The [sanitized receipt](../../../../storage/recovery/task-status-verification-2026-10-09.json)
records resource identities, checksums, scheduler results, and monitoring results.

Private inventories, probe definitions, logs, and full H4 diagnostics are retained in
`/Users/josephording/Downloads/ihv-health-evidence/task-status-review-20261009T184718Z/`. The
initial working tree was clean. Its HEAD and diff were saved before record changes.

## Natural CVAT backend backups

The scheduler created all three first daily Jobs from their current CronJobs. Owner UIDs,
pinned images, source volumes, and deadlines match. Each completed with 26 archived files,
23,662,318 source bytes, and 1,826,496 ciphertext bytes. Completion times below use UTC.

| Destination | Job                                    | Completion          |
| ----------- | -------------------------------------- | ------------------- |
| West        | `cvat-backend-backup-west-29858767`    | October 9, 06:07:27 |
| Central     | `cvat-backend-backup-central-29858777` | October 9, 06:17:22 |
| East        | `cvat-backend-backup-east-29858787`    | October 9, 06:27:30 |

A separate reader fetched each published receipt and its exact ciphertext version. Receipt
fields, full byte counts, and SHA-256 values match the natural Job logs. Anonymous archive
reads return HTTP 403. These results qualify natural scheduling and independent regional
readback. The receipts still state `applicationRestoreVerified=false`. Coordinated application
restore with matching database, files, ownership, and task state remains open.

## Natural East Dagster backup

`map-dagster-artifacts-east-29858653` ran from October 9, 04:13:00 through 08:32:36 UTC. Its
full destination comparison reports 93,338 matching files and zero differences. A fresh reader
verified the matching success marker and complete published receipt. The incoming receipt is
absent. The destination has 48,125,444,096 free bytes, above its 20 GiB floor.

The receipt has 16,275,523 bytes and SHA-256
`ad1cb7d9a836628f6a45002705e6e55508742503623aff017c2f34232e5c8b1e`. The 18-hour deadline
remains unchanged. Failure, deadline, and freshness rules have healthy, inactive evaluations.
The natural-run gate is complete. The Chase07 node exclusion still needs review by October 15.
Success on another node does not qualify that excluded path.

## TimescaleDB monitoring

Prometheus reports all three regional targets up, with all eight required Patroni metric
families per region and current volume statistics. West reports the sole primary. East and
Pacific report streaming. All ten deployed alerts have healthy, inactive evaluations.

The older deferred task and monitoring coverage document incorrectly described two targets and
an undeployed alert candidate. Those records now match the deployed three-region contract.
Notification delivery, production promotion, real regional outages, and unreachable-writer
fencing remain separate recovery gates.

## Scheduled Studio checksum audit

The saved UniFi Teleport connection reached the Studio with source-bound SSH. Other VPNs stayed
active. The October 4 scheduled audit started at 11:00:04 UTC and ended successfully at October
5, 02:37:01 UTC. Fresh full-report reads confirm 506,094 raw matches and 242,892 sorted
matches. Both reports contain only `=` markers. The six July 3 photo/MRK paths match under I,
and the other 15 paths match under F.

| Report |      Bytes | SHA-256                                                            |
| ------ | ---------: | ------------------------------------------------------------------ |
| Raw    | 71,495,546 | `8c7b5616321af04510b5842ec85d8a9eddbff6d9d16e05ab777fc895367e3dbd` |
| Sorted | 22,872,522 | `a70da3dd52048912a4579f1fc416f49f4ac987385602da8ef6414573d162d03b` |

This closes the next-scheduled-audit gate. It preserves the earlier failed audit as historical
evidence.

## Pacific file access and H4 diagnostics

A fresh reader on `node-2-3.sdsc.optiputer.net` mounted four original Pacific claims read-only
as UID/GID 1000. Root directory enumeration completed on `ihv-data-cephfs`,
`cvat-backend-data`, `map-direct-odm-scratch`, and `map-dagster-data-v5`. All four CVAT backend
subdirectories enumerate, and all 25 original backend files pass complete hash reads.

A separate content reader compared a complete 23,185-byte media file with authenticated West S3
bytes. Its SHA-256 is `3d615b597a844ccf59bf96e394230cc3b89135e905915aea693d8ae8974dfa15`. These
checks verify recovered access for the tested claims. They do not prove complete source
inventory parity, mirror repair, or safe restart of an unreachable old writer. Keep West
cutovers and resume decisions separate.

The full H4 bounded-cache memory log is readable again. Its 470,120 bytes transfer with SHA-256
`6763e76e115999acebdaba183a7b2e9f0ae93667cda0b5092d0bc6c6177e6bf1`. It contains 7,580 samples
from September 28, 17:18:42 through September 29, 03:51:09 UTC. Peak memory reaches
68,717,400,064 bytes, close to the 64 GiB limit. These samples do not identify the allocation
cause or prove a completed TIFF. The retained Job result is `DeadlineExceeded`. No verified
replacement COG exists. The diagnostic-access gate is complete; conversion and publication
remain open.

## Probe corrections and scope

The first combined reader passed Pacific access but could not read East Dagster's private
receipt as UID 1000. A separate read-only reader used the receipt's recorded root owner and
passed. No claim permissions changed. The first Studio report reader used a digest API absent
from the installed Python version. A streaming SHA-256 reader then verified both full reports.
Both failed probe outputs remain in private evidence.

The ThingsBoard fixture record already shows final aggregate and both reviews passing. Its
parent task now states that completed result while retaining production recovery gates. The
dashboard schema review's required checklist is complete. Its optional metadata implementation
is now a separate pending task. YOLO's September typing failure is checked against the current
repository lint gate before completion is claimed.

October 9 monitoring still reports Chase02's remediation and out-of-service taints. Its paired
PurpleAir DNS probe remains blocked under normal admission. The original earlier PurpleAir
deadline Job and Pod are absent from both namespace inventories. Saved identities and startup
evidence remain retained. Neither observation resolves the original failure cause.
