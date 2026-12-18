# Influx field metadata and recovery: October 4, 2026

Production field metadata is repaired on 28 primary shards and 25 standby shards. Both original
databases are healthy. The standby now matches 55,515,098 valid historical field records across
both user buckets after 264,684 source-qualified records were restored. Recent live data also
matches. Fresh full rollback restores passed for both databases. The maintained metadata
restore completed after excluding a Fresno node with a missing CephFS driver.

## Production field repair

The initial live queries still returned no rows for the five affected July measurements and the
full-month August DS18B20 query. The original shard 53 and 90 TSM hashes matched the
[September repair evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/influx-full-backup-restore-2026-09-28.md).

Job `influxdb-field-rollback-20261004` completed a verified West full backup at
`/backup/full/2026-10-05T022518Z`. An isolated InfluxDB 2.7.12 restored every archived shard
and all four buckets. Its July query returned 89,013 rows. Its August DS18B20 query returned
28,490 rows. Installing the current primary field metadata on that restored copy reproduced the
hidden July rows. Rebuilding the affected shard field metadata restored the checked rows
without changing either TSM hash.

Recovery briefly suspended five West schedules and scaled the primary StatefulSet to zero. Its
original Pod disappeared normally. An offline consumer then started on the same node and
mounted the original block claim. It verified both TSM hashes and archived the three field
files on the original claim and the West backup claim. Recovery moved the originals out of the
two shard directories for regeneration:

- Shard 53: `fields.idx` and `fields.idxl`.
- Shard 90: `fields.idxl`.

Recovery removed the offline consumer normally, then restored production. The StatefulSet
specification and all five schedule states returned to their original values. The primary
became Ready on `node-2-6.sdsc.optiputer.net`. The interval from the zero-replica request at
`2026-10-05T02:36:45Z` to Ready at `02:39:33Z` was about 2 minutes 48 seconds. UTC timestamps
fall on October 4 in Pacific time.

| Production query                | Before repair | After repair |
| ------------------------------- | ------------: | -----------: |
| July five-measurement rows      |             0 |       89,013 |
| August 16 soil temperature rows |             0 |          281 |
| August 16 soil water rows       |             0 |          281 |
| August DS18B20 rows             |             0 |       28,490 |

The standby returned 28,468 August DS18B20 rows. The 22-row difference is the known invalid
`327.6` sentinel set. The repair preserves primary records. Valid-data comparisons and standby
writes exclude that sentinel under the existing quality policy.

The post-repair watchdog reported eight passing checks and zero problems. Both databases were
healthy, both replication queues were zero bytes behind, ingestion was current, and both bridge
watermarks were current. The two TSM hashes remained unchanged after production restart.

## Extended field repair

The first full-history audit found further January rows in the restored backup that live
queries could not read. Narrow production queries also returned no soil values in that window.
Recovery stopped the read-only audit with zero writes and made fresh full backups of both
databases:

- Primary: `/backup/full/2026-10-05T033338Z`.
- Standby: `/backup/standby-field-repair-20261004/full/2026-10-05T033339Z`.

Independent restores used the matching primary and standby shard layouts. Installing each live
field-file set reproduced the hidden rows. Rebuilding only the affected field files restored
all 86 user-shard count tables. All 88 primary TSM hashes and 80 standby TSM hashes stayed
unchanged in the copies. The rehearsal found 26 additional primary shards and 25 standby shards
with missing query visibility. Their unfiltered hidden counts were 11,448,961 and 11,141,933
field records. These counts include invalid DS18B20 values; they are not valid-data totals.

Recovery then stopped each writer normally in sequence. Each offline consumer mounted its
original block claim on the original node. Live metadata hashes had to match the rehearsed
files. TSM hashes had to match before and after the move. Both original volumes and the West
backup claim retain the original metadata: 43 primary files and 42 standby files.

The primary returned Ready at `03:52:11Z`, about 1 minute 49 seconds after its stop request.
The standby returned Ready at `03:58:52Z`, about 6 minutes 9 seconds after its stop request.
Both retained their original claims, controller specifications, nodes, and image digests. The
five original schedules resumed. Fresh live counts matched the corresponding full restores:
57,524,804 primary field rows and 57,260,098 standby field rows across the 86 user-shard
windows. The January 19–26 primary soil-temperature query now returns 18,103 rows, versus none
before repair. These count checks precede the complete row, value, type, and tag audit.

A fresh post-repair watchdog completed with eight passing checks and zero problems. Both
replication streams reported zero bytes behind. Ingestion and both bridge watermarks were
current.

The primary rollback also has a retained copy at
`/backup/field-repair-20261004-v2/primary/full/2026-10-05T033338Z`. Same-filesystem hard links
preserve its 91 verified files outside normal backup retention. The two extended metadata
archives are `/backup/field-repair-20261004-v2/primary/fields.tar.gz` and
`/backup/field-repair-20261004-v2/standby/fields.tar.gz`. Each original data claim also retains
`/var/lib/influxdb2/field-repair-20261004-v2/`.

## Restore placement recovery

An exact-template metadata restore rerun landed on `bw6600-01.ts.fresnostate.edu`. It never
started because its attachment event reported that the CSINode lacked
`rook-system.cephfs.csi.ceph.com`. This is a West driver-registration problem, independent of
the Pacific CephFS pause.

The maintained restore manifest and node registry now exclude that one hostname while retaining
West placement. UID and resource-version tests guarded the live affinity patch. Recovery
archived and removed the never-started probe normally. A new Job from the patched live template
completed on `bw6600-02.ts.fresnostate.edu`, recovering one org, three users, six tokens, and
four buckets. Its snapshot Bolt file had 86,016 bytes.

This fresh failure identifies a current placement defect and its mitigation. The original
weekly Pod and logs are gone. This fresh failure does not identify the cause of the old
deadline. The schedule, image, resource settings, and original backup claim stayed unchanged.

## Standby reconciliation and evidence

The complete source audit covers both user buckets through `2026-10-05T02:00:00Z` (October 4,
19:00 Pacific). Its 85 disjoint monthly or weekly windows begin before the oldest archived user
shard. It compares timestamps, measurements, fields, native value types, values, and every tag.
Canonical row hashes retain each series identity and timestamp. Strict CSV schema and
duplicate-identity checks reject malformed or incomplete query results.

All 55,515,098 valid primary field records match the isolated full primary restore. The source
also has 2,009,706 historical DS18B20 `327.6` records excluded by the existing quality policy.
These raw source records remain unchanged. The standby has 55,250,414 valid records before
backfill. Every standby window matches its separate isolated full rollback restore. There are
no extra valid standby rows or conflicting identities. The source-qualified gap is 264,684
valid field records across both buckets.

The write guard requires complete source and rollback comparisons, no extras or conflicts, and
a reviewed apply marker. It rechecks each affected source and destination window immediately
before writing. Candidates must match source hashes and have absent standby identities. Writes
preserve original tags, native field types, values, and nanosecond timestamps. Only the standby
receives data writes. After backfill, the audit checks every standby window against the
qualified primary hashes. All 85 postwrite windows passed; the standby now matches all
55,515,098 valid source field records.

The source audit completed in the second audit Job. Its disposable standby setup then failed
because the CLI configuration already existed. No backfill had started. Recovery archived that
Job and resumed its complete source evidence in `influxdb-valid-parity-v3-20261004`, with a
fresh isolated CLI configuration. The resumed Job restored the standby and matched all 85
rollback windows before enabling writes. Its native restore used only an isolated local
listener, an ephemeral engine, and a read-only West backup mount. All planned writes completed.
Its first postwrite attempt stopped on a uniqueness assertion in the July 27–August 3 window.
The original assertion log and partial report are retained. The clone exited normally; the
write Job is recorded as failed because its audit container rejected that query.

A fresh read-only `influxdb-parity-final-20261004` Job rechecked all 85 windows. It added an
explicit per-row check that the series columns stay constant within each CSV table, and rejects
unexpected column defaults. Its complete postwrite comparison passed with no duplicate
identities or hash mismatches. These parsing guards follow the
[Flux CSV specification](https://github.com/influxdata/flux/blob/master/docs/SPEC.md#csv).

A separate check computes every identity from the full row without the series cache. One
primary and three standby queries of the affected week each return 1,904,409 valid field
records and the same source hash. The first restored-copy probe replays the 19,615 missing rows
three times with accelerated cache snapshots. All three clone queries also match. This probe
uses the documented
[cache snapshot interval](https://docs.influxdata.com/influxdb/v2/reference/config-options/#storage-cache-snapshot-write-cold-duration)
set to ten seconds only in the disposable copy. It makes no production writes.

The second snapshot probe captured an exact duplicate `device_uplink/f_cnt` field row while
reading this week after replay. The cached identity matches the identity computed from the full
row, which rules out an identity-cache calculation error for this capture. The native log
records a cache snapshot in shard 53. After cache use reached zero, the affected identity
returned once and a complete native CSV export matched all 1,904,409 valid source records with
zero duplicate identities. The private capture retains the exact row, annotations, native log,
zero-cache metrics, and settled full export.

Waiting for the affected historical cache to drain before full acceptance is the verified
operational mitigation. Production full-history and recent parity have passed. The native query
defect during bulk replay remains a prevention item. The live assertion did not capture its
conflicting rows, so the clone reproduces the symptom and supports this mechanism without
proving an identical internal fault in both runs. A
[similar upstream report](https://github.com/influxdata/influxdb/issues/24127) describes
duplicate Flux rows after historical writes; it is supporting context, not proof of our
internal cause. An engine patch or upgrade must pass the isolated reproduction before changing
production.

A separate read-only Job compared recent data from `2026-10-05T02:00:00Z` through
`2026-10-05T05:34:00Z`. The end is five minutes behind query startup to allow replication lag.
All 13,847 valid field records matched across both buckets, with no missing or extra rows and
no identity conflicts. The
[parity receipt](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-04-influx-valid-parity.json)
retains per-window counts, quality exclusions, and hashes, plus the recent comparison and final
controller checks. It contains no raw field values or tag payloads.

The original primary claim retains initial field metadata at
`/var/lib/influxdb2/field-repair-20261004/`. The West backup claim holds a second copy at
`/backup/field-repair-20261004/`. Both databases retain the extended metadata archives
described above. Private local definitions, logs, probes, and the guarded action journal are in
`/tmp/ihv-influx-repair-20261004/`. The recovery read no Secret resource. The in-cluster audit
stores its private report, source rows, missing-row plans, applied line protocol, and exact
harness definitions under `/backup/field-repair-audit-20261004-v2/`. The first stopped
read-only audit retains its separate `/backup/field-repair-audit-20261004/` record.

The `snapshot-query-diagnosis/` subdirectory under the current audit root holds 25 private
evidence files. All passed SHA256 readback against its checksum receipt. This archive includes
the native duplicate capture, snapshot log, cache metrics, settled CSV export, and exact probe
definitions.

## Validation

The node registry and server dry-run passed for the maintained restore manifest. Targeted
runtime checks passed with 23 tests and 17 platform skips. The repository lint, type, build,
and test gates passed: 4,502 tests with 38 skips, plus 148 isolated Dagster tests. The current
Markdown checks passed. Runtime checks include both full backup restores, scoped repair
rehearsals, production queries, TSM hashes, historical and recent valid-data parity, and the
post-repair watchdog. Final checks confirm all 59 original namespace PVC identities, unchanged
database controller specifications, two Ready database Pods with zero restarts, and all five
original schedules active. The post-backfill watchdog also passed eight checks with zero
problems, both replication streams caught up, and ingestion current. Available logs and
definitions were saved before temporary recovery Jobs and Pods were removed normally after
completion. The Pacific file pause remains in place.
