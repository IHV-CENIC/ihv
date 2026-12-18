# Completed cleanup and failed workload review: October 4, 2026

Three passes removed 32 completed Jobs and their 33 terminal Pods. This includes one recovered
PurpleAir Error Pod. Four unresolved failed Jobs remain. No failed workload was restarted. The
[Pacific CephFS pause](2026-10-04-pacific-cephfs-winddown.md) remains in place.

## Evidence and cleanup

The audit covers `ihv-cenic`, `nrp-thingsboard`, and `ihv-cenic-coder`. Private definitions,
logs, events, guarded action journals, and verification are in
`/tmp/ihv-completed-failed-review-20261004/`. No Secret resources were read.

The first pass removed 24 Jobs and 25 Pods. The next two passes each removed four Jobs and four
Pods. Twelve other selected Jobs expired before deletion. All selected Jobs had a true Complete
condition, no active or terminating execution, and only terminal dependent Pods. UID and
resource-version checks guarded each normal background deletion.

The first log pass obtained 30 container logs and recorded ten unavailable reads. The missing
logs include expired Pods, never-started containers, and retained containers whose runtime
could no longer retrieve their logs. An HTTP success containing only an unavailable-log message
does not count as a retrieved container log. Later passes archived the next short scheduled
runs before cleanup.

## Error and failed decisions

| Workload                                 | Evidence                                                                                                                                                                                                                                                                     | Decision                                                                                                                                                                                   |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ihv-purpleair-sync-29852690`            | The first Pod exited 1 with `urlopen error [Errno -3] Try again`. Its retry and two later schedules completed. Their logs each report one ThingsBoard write and one InfluxDB write.                                                                                          | Archive and remove the completed Job with both Pods. The observed name-resolution error recovered. These later successes do not identify why resolution failed.                            |
| `ihv-reference-ingest-nightly-29851860`  | Both payload-index init attempts exited 7. Their original container logs are unavailable. Qdrant has no Ready endpoint.                                                                                                                                                      | Retain failure records. Recover exclusive Qdrant ownership and its service before a fresh ingestion run. Do not claim document indexing completed.                                         |
| `qdrant-snapshot-east-29851423`          | The log reports connection refusal before collection inventory. A fresh collections read from the Ready Dagster daemon also refused connection.                                                                                                                              | Retain failure records. Restore Qdrant service before another snapshot. This failed run did not establish a new verified snapshot.                                                         |
| `influxdb-restore-drill-29851523`        | The Job exceeded its 3,600-second deadline. Its original Pod and logs are gone. The current template mounts West `influx-backup` read-only.                                                                                                                                  | Retain the timeout record and existing schedule. Capture Pod, events, and stage logs on the next execution. Prior metadata restore success does not explain this deadline failure.         |
| `map-h4-cog-reviewed-range-20260927`     | The Job remains failed with backoff exhausted. The [H4 recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) records an OOM kill during COG creation at its 32 GiB limit. No current Pod remains. | Retain its failure record and the unfinished product task. Review the later bounded-cache diagnostics before choosing another trial. Do not repeat the original full conversion unchanged. |
| Old `ihv-cephfs-webdav-847d7d958f-twwbv` | It exited 143 while the requested CephFS shutdown removed its replicas. The Pod is already deleting.                                                                                                                                                                         | Expected shutdown termination. Keep the Deployment at zero. Do not restart it as an independent application failure.                                                                       |

No current Pod has CrashLoopBackOff, ImagePullBackOff, or ErrImagePull. Three functional failed
Pods remain: the two ingestion attempts and the Qdrant snapshot. The fourth Failed Pod is the
already deleting WebDAV instance.

## Current Qdrant dependency

A bounded, read-only request from `map-dagster-daemon-6d9cbb6dd4-wfckd` to
`http://qdrant:6333/collections` exited 1 with `Connection refused`. Its EndpointSlice has zero
Ready endpoints. The old Qdrant writer still terminates on Sacramento's Unknown node. The last
recorded Ready heartbeat is `2026-10-03T02:40:35Z`.

These observations establish the current unavailable dependency. They do not prove the old
writer process stopped or identify a storage fault. Preserve the claims and exclusive writer
requirement before admitting a replacement. The MCP replacement also remains unscheduled under
its existing Qdrant colocation requirement.

## Verification and remaining work

The final readback confirmed every deleted Job and all 33 recorded dependent Pods absent. All
109 PVC names and UIDs match the initial inventory. CronJob, Deployment, and StatefulSet
specifications also match, including the paused Pacific file controllers. Dagster control Pods
and all four exempt Pacific block replicas remain Ready with their original identities.

Seven StatefulSet UIDs changed during the review: six ThingsBoard PostgreSQL resources and
`coder-postgres`. Their specifications stayed identical. Six creation timestamps advanced by
about 30 minutes. The Pacific TimescaleDB object advanced after its earlier pause reversal.
Each records `postgres-operator` as its creator in the `nrp.ai/username` annotation.

The cleanup journal contains no StatefulSet mutations. Repeated direct kubectl and proxy reads
agree on the current Coder identity. These are actual object replacements, not differing client
representations. Their cause remains open. The sampled database Pods and PVCs kept their
identities. Do not describe object recreation alone as a database restart.

The three completed CVAT file Pods remain in deletion from the storage pause. They are not
force-deleted. The other old file consumers remain under the same termination hold. Short
CronJobs continue to produce new completed Pods during and after each cleanup pass. This audit
does not change their history or TTL policy.

The bounded-cache H4 Job was archived and removed during the earlier Pacific winddown because
it mounted Pacific scratch. Its diagnostics and product review remain open. Keep that saved
state separate from the retained reviewed-range failure.

No runtime source changed. Validation covers the report, task corrections, and changelog.
