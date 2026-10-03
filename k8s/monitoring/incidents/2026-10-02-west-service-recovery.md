# October 2 West service recovery

Cache and backup recovery passed. The later Studio replay also restored the retained readings
through ThingsBoard and both Influx databases. Map writer recovery remains open. See the
[packet recovery record](2026-10-02-studio-packet-replay.md). A fresh West block claim worked
on Calit2. The original West CephFS backup claim worked on Fresno's other node. These results
do not support a West-wide storage outage.

## Failure evidence

At 21:04 UTC, Humboldt nodes `cph-blade12.humboldt.edu` and `cph-blade16.humboldt.edu` had
unknown Ready conditions. Both stopped reporting near 17:48 UTC. Blade 12 also reported a fatal
hardware error earlier that day. Map PostGIS, Valkey, one ThingsBoard database receiver, and
one stateless Influx proxy were on these nodes. The hardware condition does not prove why their
heartbeats stopped.

West snapshot Pods on `bw6600-01.ts.fresnostate.edu` failed attachment because its CSINode
lacked `rook-system.cephfs.csi.ceph.com`. The affected claim, `influx-backup`, uses
`rook-cephfs`. Pacific directory-read stalls remain a separate fault. See the
[Pacific incident](2026-10-02-pacific-cephfs-read.md).

## Cache recovery

Valkey generation 3 started on `k8s-u200-00.calit2.optiputer.net` with a fresh 2 GiB West block
claim. It uses the same pinned image, persistence flags, probes, and resource budget. The Pod
requires West compute. Its unique expiring canary survived a normal Pod replacement. Both Pod
UIDs mounted `data-thingsboard-native-valkey-v3-0`. Append-only loading and write status
passed.

The canonical Service retains its UID and ClusterIP and selects only generation 3. Generation 2
is scaled to zero. Its original claim remains bound. No database or broker claim changed.
ThingsBoard specifies Redis cache and Kafka queues. This replacement discards cache contents,
not authoritative telemetry or queue data.

Before the switch, canonical cache PING failed and device telemetry was from 17:48 UTC. At
21:20:36 UTC, the latest device reading was 3 seconds old. Six named active devices had new
readings in the following check. Core and rule-engine logs showed successful database writes.
The unavailable stateless Influx proxy received a normal Pod deletion. Its Deployment returned
to two available replicas.

## Backup recovery

Only the metadata snapshot and West snapshot-check schedules now exclude the Fresno node
missing the driver. Their claim, images, credentials, and other placement rules are unchanged.
The stuck metadata Job reached its shortened deadline and remains as failed history.

`influx-west-recovery-20261002` completed on `bw6600-02.ts.fresnostate.edu`. It fetched three
metadata parts, verified an 86,016-byte Bolt file, and saved snapshot `2026-10-02T212116Z`. The
separate read-only Job `influx-west-readback-20261002` verified that snapshot with zero
reported problems. The next natural metadata Job completed at 21:30:27 UTC on that node. The
next natural snapshot check completed at 21:37:23 UTC and verified the new snapshot with zero
problems. The earlier intermittent failures still need classification. Neither Job proves a
database restore.

## Telemetry gap

At 21:24 UTC, ThingsBoard device history had no rows in the 15-minute bins from 18:15 to 21:15
UTC. Bounded frame-counter queries for four active devices also showed missing history. New
telemetry does not prove recovery of these older samples.

The Influx primary's `ihv` bucket had raw `device_frmpayload_data_*` value rows through the
18:30 to 18:45 UTC bin. Later bins were absent. Public standby queries for temperature, UV-A,
and atmospheric temperature returned no readings in the previous 15 minutes. Active Kafka
rule-engine consumer lag was zero. There is no proof that these samples are lost. The Mac raw
archive and its per-sink retry ledger must be checked before any loss claim or replay.

The user reports that Studio retains all received packets. Audit and replay that archive before
using derived history as the recovery source. At this checkpoint, packet replay had not
started.

Mac archive access was unavailable: hostname lookup and direct LAN SSH failed during the health
audit. At this earlier checkpoint, the current machine had no active Teleport address and no
matching Tailscale peer. Archive coverage, local replay progress, and sink verification were
unconfirmed. The later packet recovery record above contains the completed source and sink
checks.

## Map writer recovery boundary

The user has no confirmed power or fencing information for blade 12. Missing heartbeats,
unready endpoints, and connection failures do not prove that its writer stopped. Keep East and
Pacific read-only. Preserve West and the retired native claim. No writer promotion, forced Pod
deletion, forced detach, or credential bypass occurred.

Next, verify writer ownership before recovery. Restore the sensor API, Dagster, Scout, and
required notification auditing afterward. Then replay retained archive events and compare
source timestamps and identities in each sink. Do not manufacture missing samples.

## Validation and evidence

The focused native-stack and node-registry suite passed 39 tests. Both fresh backup Jobs
completed. `direnv exec . make all` passed 4,422 general and 148 Dagster tests, frontend
checks, lint, and the JavaScript and shell suites. Its 38 documented skips remain. Python
formatting uses Ruff. The initial standalone Prettier call could not parse the Python test
file, so the repository formatter supplied that check. Both independent reviews found no
current-slice blockers. The corrected schedule record passed a second Intent review. A future
shared Valkey identity source is recorded in TODO.md. Private evidence and immutable source
baselines are in `/tmp/ihv-recovery-20261002/`. The earlier health, STAC, and placement edits
remain outside this recovery slice.

## Full West Influx backup recheck

The full backup was omitted from the earlier driver exclusion. Its October 3 03:17 UTC Job
reached `bw6600-01.ts.fresnostate.edu` and remained blocked before container startup. Current
events report that the node lacks `rook-system.cephfs.csi.ceph.com`. Its last successful
scheduled backup was September 30 at 03:18:02 UTC.

The guarded patch preserved the source, backup claim, image, resource requests, command,
retention, schedule, and region selector. Central placement and suspension remain unchanged.
Normal deletion removed the never-started Job and Pod before one replacement writer started.

The replacement Job completed at 04:36:10 UTC on October 3. It started on
`bw6600-02.ts.fresnostate.edu` after a successful CSI attachment. It published
`/backup/full/2026-10-03T043338Z`. A separate read-only Pod verified all 89 files totaling
234,665,924 bytes. All 88 gzip payloads passed. Bolt content, the SQLite header, the completion
record, and all 88 manifest file references passed.

The log reported 13 removed-shard warnings. A separate read-only manifest check matched each
warning ID to one empty shard group. Every manifest file reference has an archive. These
warnings match the documented empty-group case. They do not identify an omitted archive. This
check did not start a restored database or prove application-data parity.

The first readback Pod lacked the backup Job's existing reservation toleration. It never
scheduled. Normal deletion removed it before a corrected readback Job passed. No production
placement or reservation policy changed for this diagnostic repair.

The West full-backup schedule is resumed. A complete spec comparison confirms that only the
scoped node exclusion changed permanently. The CronJob records the replacement success. The
namespace review ConfigMap now contains the Fresno profiles, evidence, and managed-file
registration. Other local registry differences remain outside this slice and need review.

The final backup, registry, and monitoring checks passed all 52 focused tests. The complete
`make all` rerun passed 4,581 Python tests with 38 skips, plus lint, type checks, frontend
validation, builds, and shell checks. The scoped live registry matches its expected contents.
