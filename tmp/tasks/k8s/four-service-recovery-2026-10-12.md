# Four service recovery

Date: 2026-10-12. Intent: fix Map regional lag, stale backups, Mac archive reports, and
alert-email processing. The completed Influx primary repair remains a separate preserved slice.

## Email processing

The native email worker fails with HTTP 422 when its CronJob annotation exceeds 256 KiB. The
preserved state contains 254 resources. Its JSON occupies 256,532 bytes, plus 5,385 bytes for
the deployment annotation. A regression test reproduces that shared size failure.

The backend retains small JSON states and reads existing JSON. For states above 32 KiB, it
stores lossless zlib data with a base64 prefix. Its decoded limit is 4 MiB. It rejects corrupt,
truncated, oversized, and trailing compressed data. No transition history is trimmed. The
published runtime qualifies all 254 records through an independent native read-only roundtrip.
Its source hash matches the repository. The final runtime digest is recorded in private
evidence. Only the email worker's installer image changes. Its schedule, credentials, state
owner, and delivery settings stay intact. Natural scheduled runs complete and send recovery
notifications. The stored state drops to about 27 KiB.

The first image passes the native control but has a source formatting violation. A corrected
image is published once under a separate tag. Its bounded observer expires before publication
finishes. Readbacks reconcile that same successful native Job. Preparation is not repeated
because of a missing acknowledgment. Local diagnostic uploads fail against a cluster-only S3
address. The local bundle and native build records remain preserved.

## Mac reports

The Mac archive and replay containers are healthy. Today's encrypted backup has already
completed. The watchdog stops before reporting because it checks the old PostgreSQL data path.
The running PostgreSQL image uses `/var/lib/postgresql/18/docker` through `PGDATA`.

The corrected check measures the active container path. A subprocess regression exercises both
older and PostgreSQL 18 layouts. The remote deployment changes only that function and its path
entry. It preserves the remote module's other functions, unrelated checkout changes,
containers, credentials, queues, and data. Repeated natural observations report every check
healthy. Both cluster heartbeats receive HTTP 204, and both dead-man schedules succeed.

## Backups

One owned recovery Job runs from each unchanged deployed CronJob template, with no automatic
retry. West and Central full Influx backups finish at 22:56 UTC. Separate read-only Pods verify
all manifest files, compressed payloads, and complete file hashes. A full restore starts on
scratch storage with its HTTP listener restricted to loopback. Its egress policy permits source
reads and DNS while blocking restored replication destinations.

The first restore completes, but its CSV control misreads CRLF values as zero. Its positive
count guard correctly rejects that result. The corrected control runs only after the first
fixture has a verified terminal failure. It restores the same retained backup and matches four
independent native hourly queries: 3,738, 3,907, 4,018, and 4,016 fields. This qualifies those
query controls and the full restore. It does not claim exhaustive historical parity.

The CLI reports ten removed-shard warnings. All ten IDs lack native data and WAL directories.
The restored query controls pass. These captured empty-shard warnings are not suppressed or
used to claim missing data is repaired. The original database claims remain intact.

Central S3 copies and independently compares 29,235 Dagster objects and both ODM state files.
Its full download comparisons find zero differences. The qualified successful Jobs return to
their original CronJob owners through UID and resource-version guarded patches. The controller
updates actual last-success times. No schedule, status timestamp, or alert threshold is faked.
The deployed templates, endpoints, secrets, and retention settings remain unchanged.

## Map copies

Both old regional copies follow timeline 5. The current primary's timeline 6 branches before
positions they have already replayed. Repeated logs and native SQL confirm that normal
streaming cannot advance them. The writer and its local standby continue on timeline 6.

Each old region is fenced before retirement. `pg_ctl` reports no server, and `postmaster.pid`
is absent. Guarded patches detach both original claims without changing their UIDs, volumes, or
specifications. Normal guarded Pod deletion follows. No original claim is overwritten, deleted,
or reused. The old controllers remain fenced and paused for history reconciliation.

The operator cannot replace its last designated instance on preserved detached storage. The
recovery creates separate regional Clusters on new data and WAL claims. They retain the images,
regions, credentials, TLS checks, resource budgets, and WAL settings. Their stable regional
aliases transfer only after native qualification. CNPG then owns and maintains those aliases.
Metrics select the active copies while retaining their standby role labels. New peer aliases
preserve future topology references without changing the active writer.

Unused disruption budgets for the stopped old Clusters are removed. Their retained manifests
disable PDB creation. Active replacement Clusters retain enabled disruption budgets. No active
protection is weakened. A broad count query is canceled by PostgreSQL recovery protection. No
recovery delay or feedback setting changes. Qualification uses fresh WAL replay, identity,
read-only mode, TLS, and bounded data observations.

East completes its 12.3 GB bootstrap and replays a fresh primary restore-point marker. Its
system ID and timeline match the primary. Its receiver streams and its transactions remain
read-only. Pacific also completes its bootstrap and replays a fresh marker. Indexed samples
from both application tables match the primary. Its system ID, timeline 6, streaming receiver,
and read-only mode pass. The existing Pacific aliases retain their service identities and
verify full TLS after guarded transfer. Both active metrics report zero replay lag.

## Current status

All four requested service issues pass native verification. Both regions stream current WAL.
Both Influx backups pass readback, and the scratch restore passes its query controls. Central
S3 comparisons match all 29,237 objects. Mac reports are current, and natural email runs
succeed. The stopped original Map histories remain on their four intact claims for later
reconciliation. Unrelated cluster alerts remain open; this record does not claim full cluster
health.

## Validation and records

Focused checks pass 73 alert/watchdog tests, 72 Map tests, and 10 backup/runtime tests. The
first aggregate stops because a YAML rewrite removed exclusion comments. The correction
preserves those comments and registers the new active manifests with the exclusion registry.
The next full gate exits zero: 5,221 main tests pass with eight environment skips, and 148
isolated Dagster tests pass. The final aggregate includes the later topology, retirement, and
decoder tests. It exits zero: 5,225 main tests and 148 isolated Dagster tests pass, with the
same eight environment skips.

Native traces and immutable source baselines are retained privately under:
`/Users/josephording/Downloads/ihv-health-evidence/four-service-recovery-20261012T224906Z/`.
The existing first-stage Influx archives and original dirty files remain outside this slice.
