# West Influx full-backup restore drill: September 28, 2026

The [October 4 recovery](../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md)
records the later production field-metadata repair, fresh rollback restores, and full-history
standby reconciliation. This document preserves the September findings and their original
limits.

## Scope and isolation

The completed `influxdb-backup-29842757` Job published `/backup/full/2026-09-28T031712Z` on the
West backup claim. A temporary read Pod mounted that claim read-only. A separate temporary
InfluxDB 2.7.12 Pod mounted the same claim read-only and used a 20 GiB `emptyDir` for its
database. Its HTTP listener bound to loopback only; it had no Service or writable production
claim. Both temporary Pods were deleted after the drill. The source database and backup objects
were not modified.

## Backup manifest and restore

The backup log contains 17 `Shard ... removed during backup` warnings, for IDs 59, 91, 100,
109, 118, 127, 136, 143, 145–152, and 154. Each warning ID is an undeleted shard group with
`shards: []` in the backup manifest. Fourteen older, deleted groups also have empty shard lists
and did not warn. The manifest references 85 shard IDs, and the directory has the corresponding
85 TSM archives. The warning set differs from the 13 IDs recorded on September 14 as retention
advanced. The warnings do not identify an omitted archive in this backup.

`influx restore --full` exited successfully after reporting 85 TSM snapshot restores. The
isolated server answered `influx ping` and listed the four source buckets: `_monitoring`,
`_tasks`, `ihv`, and `ihv-lsn50`. This proves that the current backup can start an isolated
server and read every archived shard. It does not establish exact application-data parity.

## Query comparison

Flux `group() |> count()` queries counted field records over bounded historical intervals on
both the restored server and the live primary. These are not counts of unique timestamps or
logical sensor observations. The queries completed after the backup snapshot, so later writes
or deletes remain a possible source of differences.

| Bucket      | UTC interval             | Restored records | Live records |
| ----------- | ------------------------ | ---------------: | -----------: |
| `ihv`       | 2025-08-25 to 2025-09-01 |               72 |           72 |
| `ihv`       | 2026-07-27 to 2026-08-03 |        1,914,139 |    1,825,126 |
| `ihv`       | 2026-09-21 to 2026-09-22 |           92,571 |       92,571 |
| `ihv-lsn50` | 2026-01-26 to 2026-02-02 |            1,836 |        1,836 |
| `ihv-lsn50` | 2026-07-27 to 2026-08-03 |           11,640 |       11,640 |

The July `ihv` difference is 89,013 field records. All 52 measurements present in both query
results have identical counts. Five measurements appear only in the restored server for that
interval: `device_frmpayload_data_temp_DS18B20` (9,730), `device_frmpayload_data_temp_SOIL`
(39,640), `device_frmpayload_data_water_SOIL` (39,640), `proxy_test` (1), and
`replication_test` (2). The July shard 53 TSM file in the backup archive and on the live
primary has the same SHA-256,
`d87d4794b9260049098b7145281b43b067c329120680df94f22be8b5a35ea52d`. A read-only
`influxd inspect dump-tsm` of the live shard reports 9,730 `temp_DS18B20` values in its TSM
index, while a direct loopback Flux query of the live process for that measurement and interval
returns no records. The live TSI segment contains entries marked deleted as well as entries
without that mark. The
[August 11 numeric rebuild report](../../../sensors/chirpstack/reconciliation/dragino-numeric-influx-rebuild.json)
records accepted primary and standby deletes for the three restored-only Dragino measurements
over a range that includes July. Its artifact then reloaded canonical history, but this drill
did not compare its July contents with the restored values. The two test measurements have no
matching delete record in that report. These observations support a delete/index explanation
but do not prove the complete cause. Do not call the restore an exact recovery copy until the
five-series discrepancy and delete semantics are resolved.

## July shard archive contents

A later read-only inspection listed the members of the backup archive for shard 53. It contains
only `68146e83879c56c4/autogen/53/000000053-000000002.tsm`. It contains no TSI index,
series-file, field-index, or tombstone member. The live shard has that same TSM file and a
separate TSI index. Read-only TSM index scans found keys for all five restored-only
measurements, including the single `proxy_test` value and both `replication_test` values. The
earlier direct Flux comparison shows that the live server hides those records while the restore
exposes them.
[InfluxDB's TSI documentation](https://docs.influxdata.com/influxdb/v2/reference/cli/influxd/inspect/build-tsi/)
says an index can be rebuilt from TSM and WAL data. The archive contents and query results are
consistent with lost delete or index state during restore. They do not prove which live index
entry or delete range hides each series, nor whether a different backup mode preserves it. Keep
the fidelity issue open. A recovery copy must pass query-level parity checks before use.

## Disposable delete check

A separate, isolated InfluxDB 2.7.12 fixture wrote one `deleted_fixture` value and one
`kept_fixture` value into a July shard. The fixture waited for a TSM file, deleted the first
measurement through the Influx CLI, and verified that the source query returned only
`kept_fixture`. In this small case, the TSM file was compacted and no longer indexed the
deleted value. A native backup and full restore returned the same single query record. This
simple delete did not reproduce the live discrepancy; the live shard still physically contains
the values its query excludes. The fixture and its backup existed only in a temporary Pod and
were deleted after comparison.

A second isolated fixture wrote three values in one series, then deleted only the first
30-second range. The source query fell from three values to two. Its TSM file was rewritten
from generation 1 to generation 2, and a read-only index scan of the new file found only the
two surviving values. This partial-range delete also failed to leave hidden values in TSM, so
it did not reproduce the production condition. No backup or restore was run for this negative
test. The temporary Pod was deleted. Preserve the live shard and investigate the actual delete
and index history before choosing a recovery procedure.

A third isolated fixture tested deletion followed by a new write to the same series key. It
wrote July values for `recreated_fixture` and `kept_fixture` into a TSM file, deleted only the
July `recreated_fixture` range, then wrote that series again in August. The source query hid
the July value.

Deletion rewrote the July TSM file from generation 1 to generation 2, and its index no longer
contained the deleted key. The August write went to a later shard. This did not reproduce the
live state, where the July TSM still contains hidden values. The fixture Pod was deleted. No
backup or restore was run because its source TSM lacked the target old value.

## Live standby comparison on September 29

Read-only loopback Flux queries of the running primary and standby used the same July 27 to
August 3 UTC window. The primary returned no records for the five restored-only measurements.
The standby returned these field records:

| Measurement                           | Standby records |
| ------------------------------------- | --------------: |
| `device_frmpayload_data_temp_DS18B20` |           9,730 |
| `device_frmpayload_data_temp_SOIL`    |          39,640 |
| `device_frmpayload_data_water_SOIL`   |          39,640 |
| `proxy_test`                          |               1 |
| `replication_test`                    |               2 |

The 89,013 extra records match the isolated restore's excess counts. The standby is not an
exact query-level recovery copy for this window. Do not promote it as an exact replacement
until the difference is resolved and broader parity passes.

The August 11 numeric rebuild artifact reports accepted delete responses on both servers for
the three Dragino measurements. It also reports equal post-replay counts for its checked
history. Those records do not explain why the standby exposes these July values now. InfluxDB's
[replication design discussion](https://github.com/influxdata/influxdb/issues/21918) says
replication streams carry future writes and do not propagate deletes. This observation does not
establish which delete, replay, or index event created the current difference.

The source of the standby's extra values remains under investigation. The raw primary and
standby query CSV files are in the evidence bundle.

## Additional range checks on September 29

Two disjoint parts of the July 27–August 3 window returned the same total 89,013 standby-only
field records for the five measurements. The primary returned no rows in either part. This
supports the original July comparison for those query ranges.

We then queried the three Dragino measurements over four disjoint August windows. Summing those
bounded results gives:

| Measurement                           | Primary records | Standby records | Difference |
| ------------------------------------- | --------------: | --------------: | ---------: |
| `device_frmpayload_data_temp_DS18B20` |          25,684 |          28,468 |      2,784 |
| `device_frmpayload_data_temp_SOIL`    |          13,645 |          35,506 |     21,861 |
| `device_frmpayload_data_water_SOIL`   |          13,645 |          35,506 |     21,861 |
| Total                                 |          52,974 |          99,480 |     46,506 |

The August 22–September 1 part matched on both servers. Separate September 1–29 counts also
matched for all five measurements. The August difference is therefore concentrated in the
earlier parts of that month, but its exact point-level cause is not established.

Daily counts place most of the August 15–22 gap before August 17. On August 15 and 16, the
primary returned no records for the three Dragino measurements. The standby returned 522 and
521 `temp_DS18B20` records, plus 284 and 272 records for each soil measurement. On August 17,
the primary returned 530 `temp_DS18B20` records and the standby returned 526. A full row
comparison for that day found four primary-only DS18B20 points between 00:19 and 00:21 UTC and
no standby-only point. Both soil measurements matched by full row on August 17. The four
missing standby points mean that a delete-only repair would not restore exact parity. Their
replication history remains unknown.

A full row comparison for all three Dragino measurements from August 17 through September 1
found 52,974 primary records and 52,970 standby records. The only difference was those four
August 17 DS18B20 points; the standby had no extra row in that interval. This is a bounded
comparison, not whole-bucket parity.

The four primary-only August 17 points are each `327.6`, the disconnected-probe sentinel: one
from each SE0X device between 00:19 and 00:21 UTC. They carry FPort 2 tags. This value is no
longer emitted by the live decoder and sink policy. The selected quality policy excludes these
four points from standby writes and valid-data parity.

The primary's single August 1–September 1 query returned no `temp_DS18B20` rows, even though
shorter August queries returned 25,684 rows in disjoint intervals. Starting the query on August
8 or August 15 returned 25,684, while an August 1–22 query returned none. A separate `first()`
query also returned no row for August 1–September 1 but returned rows when started on
August 15. The backup manifest places shard 53 from July 27 through the August 3 boundary.
Starting the primary query on August 2, which includes shard 53, returned no rows. Starting it
on August 3, which excludes shard 53, returned 25,684. The standby returned 28,468 with either
start. The boundary correlation narrows the investigation; it does not prove how the older
shard affects primary reads. All those queries exited zero without an error. A broad
June–September query timed out after 180 seconds and produced no usable count. These
range-dependent results make the single full-month August count unsuitable for parity. The
cause of that query behavior is unknown. Use bounded, disjoint windows and verify their
consistency before drawing a recovery conclusion. Do not promote the standby or treat the
backup as exact while this remains unresolved.

A smaller read-only repro stops at August 17 00:19:07 UTC. For `temp_DS18B20`, a primary query
starting August 2 returns zero rows, while the same query starting August 3 returns six. Both
commands exit zero. The check in the local evidence bundle reproduces this on repeated runs.
The live August 3 shard 58 TSI contains both deleted and unmarked entries for the same soil
sensor series. This is evidence of series index history, but it does not identify which entry
the current query uses or establish the cause of the missing rows.

The same query on a fresh, unmodified September 29 restore returned 2,812 DS18B20 rows with
either start date. Both servers used the same pinned InfluxDB 2.7.12 image. Their shard 58 TSM
files had the same SHA-256, `f38074368d1693b1bd8235afe81dc4db9417b7e93ea9667cf06d25ac3e109f8a`.
A read-only TSI dump of the restored shard showed four active `temp_SOIL` device series. The
live shard dump showed deleted and unmarked entries for those same four series. These
differences make the live index state a plausible explanation. They do not prove that the index
alone causes the query result, because the full restored database also differs in its other
metadata and runtime state. Preserve the live index until a controlled, isolated reproduction
or supported repair confirms the cause.

## September 29 isolated recovery experiment

The September 29 West backup at `/backup/full/2026-09-29T031710Z` restored successfully into
another disposable InfluxDB 2.7.12 Pod. Its only database storage was an `emptyDir`; its backup
claim was read-only and its listener was bound to loopback. The restored copy contained all
four August 17 DS18B20 points missing from the standby. Its August 17 DS18B20 rows matched the
primary exactly. The restored copy also exposed additional August 15 and 16 rows that the
standby did not return, so a backup restore alone did not produce standby parity.

As a destructive **isolated-copy-only** experiment, we deleted the five disputed measurements
from July 27 through the exclusive August 17 boundary. Queries of the clone then returned no
rows for those measurements in the July 27–August 3 and August 3–17 windows. Its August
17–September 1 result contained 52,974 Dragino rows and matched the primary row for row. The
disposable Pod was deleted after evidence capture. Neither live database was changed.

This reproduces the **current primary query result**. It does not identify the copy with the
correct history. The
[August 11 numeric rebuild report](../../../sensors/chirpstack/reconciliation/dragino-numeric-influx-rebuild.json)
records 14,212,738 canonical lines loaded into the primary and replayed to the standby through
August 11. Its history verification reported equal primary and standby counts. Therefore,
deleting the standby's July and early-August rows now could discard valid recovered readings.
The primary's range-dependent query behavior makes that especially unsafe. Preserve both live
copies and determine whether the primary hides canonical data before choosing a repair. The
isolated delete is not a recommended live procedure.

## Canonical July source check on September 29

A read-only comparison selected all eight SE01 and SE0X devices and the three disputed Dragino
measurements from July 27 through the exclusive August 3 boundary. It read raw rows from the
running standby and the matching numeric keys in ThingsBoard PostgreSQL. The comparison used
measurement key, device name, Unix-millisecond timestamp, and numeric value; it kept duplicate
counts. The standby and ThingsBoard each returned 9,730 DS18B20 temperature, 39,640 soil
temperature, and 39,640 soil water rows. **All 89,010 tuples matched exactly, with zero rows on
either side left unmatched.** The primary returned no rows for these three measurements in a
read-only July 27–28 query. The other three July records are test measurements and were not
part of the ThingsBoard comparison.

Deleting the standby's three July Dragino measurements would discard rows that still match the
stored canonical source. This does not prove sensor quality, explain the primary index
behavior, or establish parity for the rest of the bucket. Preserve those rows and repair the
primary query path before deciding how to reconcile the replicas.

A read-only `influxd inspect export-lp` then extracted the same three measurements from the
primary's July 27–August 3 TSM/WAL data. It returned exactly 89,010 rows, all at millisecond
precision. A multiset comparison of key, device, timestamp, and numeric value matched all rows
in both ThingsBoard and the running standby. There were no extra, missing, or duplicate tuples.
The physical export's SHA-256 is
`1e5a4d4d48f998bd9b10f8b6bf322345a455774458f0e3880132a5216df5939c`. This establishes that the
primary stores the canonical July rows that its Flux query does not return. It does not settle
whether a past delete intentionally hid them or establish sensor quality. Preserve both live
databases while testing the query/index state in isolation.

A separate August 3–17 read returned 23,710 standby rows and 23,746 ThingsBoard rows for the
same three keys. Only 16,817 tuples matched exactly; 6,916 standby timestamps carried
submillisecond precision. The frame-level check below resolves that timestamp comparison and
identifies the bounded missing-frame set. Do not extend the exact July timestamp finding to
August.

## August 3–17 frame-level source check

The read-only follow-up queried `device_uplink` frame counters from the running standby and
`f_cnt` from ThingsBoard for the same eight devices and UTC window. ThingsBoard returned 20,005
device and frame-counter pairs. The standby returned 19,987. No pair repeated within a source,
and every standby pair appeared in ThingsBoard. The 18 missing standby pairs belong to nine
SE01 uplinks and nine SE0X uplinks.

Both exports also retained each measurement's source event time. We joined each value to its
frame counter at that exact event time in its own sink, then compared device, frame counter,
measurement key, and numeric value as multisets. All 23,710 standby measurement rows matched
ThingsBoard. ThingsBoard had 36 additional rows: one DS18B20 value for each of those 18
uplinks, plus soil water and soil temperature for the nine SE01 uplinks. No checked measurement
row lacked a frame counter in either export.

This frame-level check separates missing checked values from the sinks' different timestamps.
It accounts for the 6,916 submillisecond standby timestamps that prevented an exact timestamp
join. It identifies 18 absent frame-counter pairs and their 36 checked sensor values in this
bounded window, but does not establish why those writes were missed or settle the primary's
index and query behavior. Keep standby promotion blocked and reconcile those values only with a
guarded source artifact and post-write parity check.

The
[review artifact](../../../sensors/chirpstack/reconciliation/influx-standby-missing-frames-2026-08-03_17.json)
lists the 18 ThingsBoard FPort 2 pairs, their timestamps, and 36 values. It records hashes for
five source exports and the compared counts. Its SHA-256 is
`2b9d9fdce94d1b9f0da3a99e56142c3e0a20b569a6f8dd96eba3ad7edf0c730a`. The artifact has
`apply: false`. It has no destination tags or write commands. Before repair, confirm both live
databases, select the destination time and tags, and review a guarded write plan.

All 18 historical `data_temp_DS18B20` values in the artifact are `327.6`, the documented
disconnected-probe sentinel. They are source rows for a parity check, not physical
temperatures. The live decoder and sink policy now omit this value. Decide whether the
historical repair should retain the old source rows or follow the current quality policy before
writing.

For each of the 18 absent frame counters, the ThingsBoard millisecond event time has no standby
`device_uplink` collision for that device in the checked window. The nearest retained
same-device standby frame is about 1,200 seconds away, consistent with a single missing uplink
on the 20-minute cadence. This was a preliminary timestamp check; the primary's exact
nanosecond frame times below are the better repair candidates.

A read-only standby query grouped the August 3–17 `device_uplink` records by device, DevEUI,
application, and FPort. Each of the eight devices had one FPort 2 tag group. None of the 18
proposed ThingsBoard millisecond times collides with a same-device timestamp in the exported
standby frame-counter or three checked sensor series, even after rounding retained times to a
millisecond. These checks support a concrete write plan, but they do not replace live pre-write
guards or the unresolved sentinel-policy choice.

## Primary frame-counter cross-check

A fresh primary query bounded to August 15–17 returned 1,079 `device_uplink` frame-counter
rows. All 18 device and counter pairs absent from the standby were present once in that primary
result. Their primary timestamps are 0.2–162.3 milliseconds later than the matching ThingsBoard
source times. A separate primary query for the three sensor measurements over the same window
returned no rows, consistent with the range-dependent primary read issue above. Therefore the
primary frame-counter rows prove these uplinks reached Influx, but the sensor query does not
establish whether their values are physically absent there.

The 18 primary frame-counter rows have original `application_name`, `dev_eui`, `device_name`,
`dr`, and `frequency` tags. They do not have an `f_port` tag. A neighboring standby frame
counter uses the same tag shape, while its soil sensor fields use `f_port=2`. The
[read-only primary metadata artifact](../../../sensors/chirpstack/reconciliation/influx-standby-primary-fcnt-2026-08-15_16.json)
records the 18 exact nanosecond times and tags, with `apply: false`. Its SHA-256 is
`525f9c6e752f9dad3fd7289025002431b388234d370457d79ff021d9c359e594` and its primary CSV source
hash is `a0c22c65f663fb75c814c2b94b96fd8709b3160d5b8b729c0791717894901c3e`. Use these frame
times and metadata tags as candidates for a guarded standby repair, and pair the ThingsBoard
sensor values with those times and the existing FPort 2 sensor tag shape. Recheck both live
copies and target identities immediately before writing. The exact cause of the standby gaps
and the primary sensor read failure remains open.

The bounded repair has 18 absent `device_uplink` frame counters and 18 valid SE01 soil values
(nine water and nine temperature). Those 36 candidate points do not depend on the DS18B20
policy. Physical historical parity would add the 18 source sentinel values in the artifact and
the four August 17 primary-only sentinel points. The selected sensor-quality policy omits those
22 invalid temperatures and compares parity with the sentinel filtered out. This does not
change the decision to preserve the 89,010 July rows that match ThingsBoard.

A fresh read-only standby query on September 29 returned 1,061 frame counters for the eight
devices in the August 15–17 window. None of the 18 missing device and counter pairs appeared.
No selected primary timestamp had a standby row for the same device, even within one second.
The 556 retained SE01 soil-temperature rows and 556 water rows used `f_port=2` and had no `dr`
or `frequency` tags. The retained frame counters used `dr` and `frequency` but no `f_port`. A
[review-only valid-point plan](../../../sensors/chirpstack/reconciliation/influx-standby-valid-repair-plan-2026-08-15_16.json)
now combines the two source artifacts into 18 frame-counter points and 18 valid soil points
with the original nanosecond frame times and the observed tag shapes. Its SHA-256 is
`41073aa395ca9e219e62e1a0a430160768a6e65551501e0f90f91316af3cfbaa`. It excludes all DS18B20
sentinel values and has `apply: false`. This is a plan, not a live repair. Repeat source,
destination, and conflict checks immediately before any write. Set the historical sentinel
policy before writing excluded sentinel values or claiming full parity.

A three-second primary Flux query around the first SE01 gap returned its frame counter but no
soil values. A read-only `influxd inspect export-lp` of the primary's August 15–17 engine data
then returned 2,191 records across the three checked sensor measurements. At all 18 selected
primary frame times, its 36 sensor values matched the ThingsBoard source by device, frame
counter, field, and numeric value. Their tags also matched the expected FPort 2 sensor series.
The 36 sensor values comprise 18 DS18B20 sentinels and 18 valid SE01 soil values. The review
plan's 36 points include 18 frame counters instead of the sentinels. The export's SHA-256 is
`378b9c0b1160cf326cb84589167f1be9dc1885eadf22921c1a6228b2b2bd6695`. This direct storage read
shows the 36 values exist in the primary's TSM or WAL data even though Flux hides them. It does
not identify which index or delete state hides them, or prove that every stored value should be
query-visible. Do not rebuild the production index without an isolated proof.

The 18 missing frame counters and 18 valid SE01 soil values are independent of the historical
DS18B20 sentinel policy. Treat a guarded write of only those 36 points as a separate, partial
standby repair. Keep the review artifact at `apply: false`; use a derived, checked write set
and record a separate execution receipt. Do not write any of the 22 invalid `327.6` values or
claim valid-data parity from this bounded write. Before this partial write, verify the source
and destination physical rows, check live destination collisions, and restore a fresh standby
backup in isolation.

## Isolated live-file index test

A private copy used the running primary engine files and the pinned InfluxDB 2.7.12 image.
Docker had no network. Two queries reproduced the missing reads. A narrow August 16 query
returned one frame counter and no soil values. A bounded July query returned no soil rows.
Repeated live August queries gave the same result before and after this test.

I stopped the copy and rebuilt the TSI index for shard 90. The August query did not change. I
rebuilt the shard 53 index. The July query did not change. I then rebuilt the copied `ihv`
series file and all 58 shard indexes. Both queries still hid the rows.

Each rebuild exited zero. The shard 53 and 90 TSM hashes matched the live files before and
after. A simple TSI or series-file rebuild is therefore not a verified repair for this copied
state. The copy came from a running primary, so it is not a consistent snapshot. This test does
not identify the remaining cause. No production file, index, or database record changed. The
private clone, saved indexes, and copied token were removed after the test.

## Isolated shard field-file test

InfluxDB [issue #25965](https://github.com/influxdata/influxdb/issues/25965) reports hidden TSM
values alongside missing shard field metadata. I tested a new private copy of the running
primary with the same InfluxDB 2.7.12 image and no network. The transfer warned that one active
queue file changed, so this was not a consistent snapshot.

I stopped the copy and saved its field files. I removed `fields.idx` and `fields.idxl` from
shard 53 and `fields.idxl` from shard 90. InfluxDB rebuilt a `fields.idx` in each shard on
restart. Separate queries then gave these results:

| Field files in copy | July five-measurement count | August 16 soil values | August 1–September 1 DS18B20 count |
| ------------------- | --------------------------: | --------------------: | ---------------------------------: |
| Original            |                           0 |                     0 |                                  0 |
| Rebuilt 53 only     |                      89,013 |                     0 |                                  0 |
| Rebuilt 90 only     |                           0 |                     2 |                                  0 |
| Rebuilt both        |                      89,013 |                     2 |                             28,490 |
| Original restored   |                           0 |                     0 |                       Not retested |

The July count with shard 53 rebuilt was 9,730 DS18B20, 39,640 soil temperature, 39,640 soil
water, one `proxy_test`, and two `replication_test` records. It matches the full restore and
standby. The August soil values were 27.17 and 10.33 at the original nanosecond time. A
separate query still returned frame counter 39038. The August DS18B20 count was 28,490 with
both files rebuilt, versus 28,468 on standby. The 22-row difference equals the known sentinel
gaps, but a count alone does not prove full row parity. Starting the same count on August 3
returned 25,684 with the original files and 28,490 after both rebuilds. The shard 53 and 90 TSM
SHA-256 values remained `d87d4794b9260049098b7145281b43b067c329120680df94f22be8b5a35ea52d` and
`1dcb85c3e3bfaeb994cdd6dbe8850d0f66979cda66bb39167c8f2143a7a4450f`.

This reversible test shows that the copied field files hide the checked rows. TSI rebuilds did
not restore them. The test does not show when the files changed or whether every hidden value
should appear in live queries. A fresh read of the unchanged production server still returned
frame counter 39038, no July five-measurement rows, and no August 16 soil values. Before a
production repair, take a consistent rollback copy, check the affected shards and source rows,
and rehearse the offline field-file change and rollback. Then verify reads and parity after a
scoped maintenance change. I removed the private clone and copied token. The query results and
saved field files remain in `/tmp/ihv-sections-1-2-20260929/field-index-review/`.

## Consistent restore field-file rehearsal

I restored the verified September 29 West full backup into a disposable InfluxDB 2.7.12 Pod.
The backup claim was read-only. The server used only an `emptyDir` and a loopback listener.
Before changing files, the July five-measurement query returned 89,013 records. The August 16
soil query returned 27.17 and 10.33, the August 1–September 1 DS18B20 query returned 28,490,
and the adjacent frame-counter query returned 39038.

I stopped the disposable server and installed the three saved **live-primary** field files:
`fields.idx` and `fields.idxl` in shard 53, and `fields.idxl` in shard 90. After restart, the
July, soil, and DS18B20 queries each returned no rows. The frame-counter query still
returned 39038. I then stopped the server, restored its original field files, and restarted it.
All four query CSVs matched their initial results byte for byte.

For a repair rehearsal, I installed the saved live field files again and confirmed the July
query returned no rows. I stopped the server, removed those three field files, and restarted
it. InfluxDB created a new `fields.idx` in each shard. All four query CSVs again matched the
initial restored results byte for byte. The shard 53 and 90 TSM SHA-256 values matched before
the swap, after the live-file swap, and after the rebuild:
`d87d4794b9260049098b7145281b43b067c329120680df94f22be8b5a35ea52d` and
`1dcb85c3e3bfaeb994cdd6dbe8850d0f66979cda66bb39167c8f2143a7a4450f`. The disposable Pod was
removed. The manifest, restore log, hashes, and query CSVs are under
`/tmp/ihv-sections-1-2-20260929/field-index-review/`.

This test isolates the live field files as the cause of these four query results on a
consistent restored data set. It also rehearses a reversible offline repair on a copy. It does
not establish that every newly visible reading meets the current quality policy or that all
replica rows match. Keep the production repair gated on a current, consistent rollback copy,
source and replica parity checks, and a maintenance window with post-change verification.

## Fresh rollback backup on September 29

At 15:47 UTC, a one-off Job from the live West full-backup CronJob captured
`/backup/full/2026-09-29T154741Z`. A read-only claim check found 28,768,731,136 bytes free
before the run. The Job used a retention value of 1,000 for this run so it did not prune the 14
existing snapshots. It completed at 15:48:38 UTC and published a verified backup. The backup
claim remains in West; this is a rollback copy, not an independent regional copy. The normal
daily job still retains 14 snapshots and will eventually remove this one.

A new isolated Pod mounted the backup claim read-only and restored this snapshot into a 20 GiB
`emptyDir`. The Pod ran the same InfluxDB 2.7.12 image as the primary and bound HTTP to
loopback. The full restore completed, loaded 85 shard archives, and listed four buckets. The
July five-measurement query returned 9,730 DS18B20, 39,640 soil-temperature, 39,640 soil-water,
and three test records. The narrow August 16 query returned soil values 27.17 and 10.33
alongside frame counter 39038. The August 1–September 1 DS18B20 count was 28,490. Fresh
live-primary queries still returned no July or narrow August soil rows. These checks confirm
the new backup can restore the affected data; they do not prove whole-bucket parity.

The three affected live field files have the same SHA-256 values as the copies used in the
earlier isolated repair rehearsal. The temporary restore Pod was removed. Evidence is under
`/tmp/ihv-sections-1-2-20260929/influx-rollback-backup/`. Before changing production, take
another current rollback backup, verify its restore, settle historical sentinel handling, check
broader source and standby parity, and arrange a maintenance window. No production field file
was changed in this check.

## Valid-only standby repair on September 29

The standby had 18 missing `device_uplink` frame counters and 18 valid SE01 soil values in the
August 15–17 window. Their review artifact remains `apply: false`. A separate 36-line write set
used the exact source timestamps, field types, and tags. It contains no disconnected-probe
sentinel. A fresh primary TSM/WAL export contained all 36 lines. The standby's query returned
3,216 checked rows, while its physical TSM/WAL export had no target point, matching frame
counter, or same-device measurement within one second of a target time.

Before the write, `influxdb-standby-valid-prewrite-20260929` backed up the standby to the West
backup claim at `/backup/standby-valid-prewrite-20260929/full/2026-09-29T160259Z`. The Job
completed at 16:04:55 UTC. An isolated full restore listed four buckets. Its 3,216-row query
CSV matched the live standby byte for byte after separating the bucket-count output line. A
physical export from that restore also had no target collision. In an isolated write rehearsal,
the 36-line set added exactly 36 rows and removed none. The temporary restore Pod was removed
after the live write.

At 16:13 UTC, fresh primary and live standby physical exports and a new standby query passed
the source and collision guards. The write used the standby Pod's loopback host, the verified
`ihv` bucket ID, and nanosecond precision. The live query then rose from 3,216 to 3,252 rows.
Its multiset gained exactly the 36 planned rows and lost none. A second physical export rose
from 18,972 to 19,008 lines, with exactly those 36 new lines and no other difference. Both
InfluxDB Pods remained Ready. The
[execution receipt](../../../sensors/chirpstack/reconciliation/influx-standby-valid-repair-2026-09-29.json)
records hashes, backup identity, guards, and row counts. Local working evidence is under
`/tmp/ihv-sections-1-2-20260929/standby-valid-write/`.

This is a partial historical repair. The chosen quality policy excludes the 22 known `327.6`
disconnected-probe values from standby writes and valid-data parity. Keep the source evidence
and do not erase primary records to force physical equality. No sentinel was written. This
bounded result does not prove whole-bucket valid-data parity or make the standby ready for
promotion. The West primary was not changed.

The September 29 CSVs and comparison summaries are in
`/tmp/ihv-sections-1-2-20260929/influx-snapshot-mount/` and
`/tmp/ihv-sections-1-2-20260929/standby-repair/`. They are local working evidence, not a
durable backup.

The local evidence bundle is `/tmp/ihv-sections-1-2-20260928/influx-shard-audit/`. It includes
the manifest, backup log audit, restore log, bucket list, shard hashes, and archive member
list. It also includes TSM and TSI inspections, fixture definitions and transcripts, raw query
CSVs, and partition summary CSVs. The bundle is local working evidence, not a durable backup or
key escrow.
