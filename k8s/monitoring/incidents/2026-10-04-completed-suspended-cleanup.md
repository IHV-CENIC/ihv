# Completed and suspended workload cleanup: October 4, 2026

This follow-up removes completed Jobs and obsolete paused controllers. It retains the two H4
failures and scheduled workloads whose dependencies still need repair. It supersedes the
retention decisions for those removed Jobs in the
[earlier October 4 triage](2026-10-04-pod-job-triage.md).

## Evidence and completed cleanup

Private evidence is in `/tmp/ihv-pod-cleanup-review-20261004/`. Definitions, Pod logs, events,
object identities, S3 readbacks, and action journals were saved before deletion. No Secrets
were read. The scripts used normal background deletion with Job UID and resource-version
guards. Every selected completed Job had no active or terminating Pods.

The first pass removed 84 completed Jobs and their 65 retained Pods. Five selected Jobs had
already disappeared before deletion. The audit obtained 66 of 70 selected Pod logs and recorded
four unavailable reads. Short scheduled runs continued to create new completed Pods during the
review. The second pass removed eight more completed Jobs and their eight Pods. In total, the
audit removed 92 completed Jobs and their 73 Pods.

## Suspended and failed Job decisions

All 15 suspended Jobs were obsolete one-shot executions. The audit removed them after saving
fresh definitions and checking that no Pods or active executions remained. Six paused CronJobs
remain paused. No source files, S3 objects, PVCs, or controller ConfigMaps were removed.

| Jobs                                                                                                                                                          | Decision and evidence                                                                                                                                                                                                                                                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `may27-big2-controller-v2-20260925`, `v3-20260925`, `v7-20260927`, and `v8-20260928`                                                                          | Remove two suspended and two failed controllers. Current approval is `completed`. The v9 archive and physical-source report hashes match the recorded evidence. The live catalog item has its data asset, which returned HTTP 206 for a 16-byte read.                                                                                                       |
| `ortho-completion-controller-v6-20260918`, `v7-20260919`, `v10-20260920`, `v12-20260920`, and `v13-20260920`                                                  | Remove five superseded suspended controllers. Current S3 approval has 50 completed and 12 failed execution states, with nothing queued or active. The batch summary separately reports three excluded oblique datasets. Preserve each remaining dataset task.                                                                                               |
| `storage-layout-migration-20260921`, `storage-layout-migration-v2-20260921`, `storage-layout-migration-v3-20260921`, and `storage-layout-retirement-20260921` | Remove four suspended executions. The completion record states `migration_complete_processing_resumed`, with 323,821 retired sources, retained originals, and canonical destinations. It reports zero active retired references and a released lease. The older copy record still says `copied_not_cut_over`. Do not restart it after the recorded cutover. |
| `map-odm-july27-1308-opensfm-20260925`                                                                                                                        | Remove the suspended original. The separate r2 reconstruction and review archive remain readable and match their recorded hashes. The combined product quality task stays open.                                                                                                                                                                             |
| `map-odm-march25-004-boundary-test-20260920`                                                                                                                  | Remove the suspended experiment. This mixed nadir and oblique input remains excluded. Its bounded cloud still failed the geometry review. Do not restart this reconstruction.                                                                                                                                                                               |
| `verify-march3-native-coverage-v4-20260922`                                                                                                                   | Remove the suspended stateless verifier. The later native-coverage evidence remains readable and matches its recorded hash. Independent position review remains open.                                                                                                                                                                                       |
| `influxdb-metadata-snapshot-central-29825325`                                                                                                                 | Remove the stale September 16 one-shot snapshot. Its owning CronJob remains suspended. Use a fresh execution after Central storage qualifies.                                                                                                                                                                                                               |
| `map-odm-metadata-drone-multispectral-20260724-dji-2026-1ef422e6`                                                                                             | Remove the failed preflight. The corrected four-band preflight and diagnostic terminal archives remain readable and match recorded hashes. Native valid-pixel and optical review remain open.                                                                                                                                                               |
| `map-july27-disjoint-probe-20260928`                                                                                                                          | Remove the failed stateless tool probe. Its command only checks GDAL versions and scratch filesystem state. It performs no reconstruction and has no product to recover.                                                                                                                                                                                    |

These decisions removed 19 Jobs: all 15 suspended Jobs and four failed standalone imagery Jobs.
Deleting their Kubernetes objects does not complete the remaining dataset quality tasks.

## Retained failures and restart order

| Workload                                                             | Next action                                                                                                                                                                                                                                  |
| -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Two `map-h4-cog-*` failures                                          | Retain. The bounded-cache trial exceeded its deadline. Its configured trial and checkpoint S3 prefixes are empty. Read persistent memory samples before selecting a new COG trial. The earlier reviewed-range OOM evidence remains relevant. |
| Reference ingestion and Qdrant East snapshot                         | Recover exclusive Qdrant ownership and a healthy service first. Then submit fresh ingestion and snapshot Jobs. A restart now would repeat the unavailable-service failures.                                                                  |
| Pacific free-space checks, Pacific ODM backup, and S3-to-CephFS sync | Restore usable filesystem reads before retrying. Keep the current blocked sync and its lock ownership under review. A completed object deletion does not repair storage.                                                                     |
| Sorter `ihv-sort-unsorted-nightly-29848800`                          | Retain. Its unavailable-node Pod still terminates. Verify process stop and usable storage before another writer.                                                                                                                             |
| `influxdb-restore-drill-29851523`                                    | Retain the original timeout. The earlier fresh metadata restore passed, but its success does not establish this timeout's cause or full time-series recovery.                                                                                |

The fresh read-only scratch probe selected `k8s-stratix-10-02.sdsc.optiputer.net`. Attachment
succeeded, but mount events reported `DeadlineExceeded` and an existing volume operation. No
container started. The audit saved these events and normally deleted its disposable Pod. This
Pacific mount failure prevents the memory-sample readback. No H4 retry was submitted.

The new alert-email failure reported HTTP 500 during alert-state PATCH. Its retained log shows
a Gatekeeper webhook timeout. A later Job from the same CronJob UID completed. The audit saved
both states and normally removed that failed Job and its terminal Pod. This verifies recovery,
not the cause of the platform timeout.

## Verification

The final readback at 16:57 Pacific confirmed every deleted Job and its dependent Pods absent.
It also confirmed the recovered alert Job and the disposable scratch Pod absent. All 106 PVC
names and UIDs in the two main namespaces matched the initial inventory. The three Coder PVCs
also matched. Dagster control Pods retained their identities and stayed Ready.

No suspended Jobs remained. All CronJob specifications and identities matched their initial
state, including the six paused schedules. The final snapshot contained four new completed
scheduled Pods and the already terminating completed CVAT worker. Scheduled runs continue to
create completed Pods after cleanup. The CVAT worker stays under termination review.

No runtime source changed. Markdown and prose checks cover only the report, changelog entry,
and H4 task update. The earlier staged task records remain separate.
