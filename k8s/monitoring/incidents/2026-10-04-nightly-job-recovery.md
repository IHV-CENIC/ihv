# Nightly Job recovery: October 4, 2026

Fresh executions passed for reference ingestion and the weekly Influx metadata restore. The
recovered failure records are archived and removed. The H4 COG failure remains open. The
Pacific file pause remains in place.

## Live findings

The inventory covered `ihv-cenic`, `nrp-thingsboard`, and `ihv-cenic-coder`. It found three
retained failed Jobs:

- `ihv-reference-ingest-nightly-29851860` had two failed Pods. Both Qdrant index init
  containers exited 7 during the earlier service outage. Their original logs are unavailable.
- `influxdb-restore-drill-29851523` exceeded its one-hour deadline. Its original Pod and logs
  are gone. The maintained template already excludes the Fresno node with a missing CephFS
  driver.
- `map-h4-cog-reviewed-range-20260927` retains the known 32 GiB COG-stage OOM failure. Its
  later bounded-cache diagnostics remain blocked by unreadable Pacific scratch storage.

Qdrant was Ready before the ingestion retry. A fresh native collection read returned green,
18,602 points, 16,800 indexed vectors, and both required keyword payload indexes.

## Recovery and acceptance

Both recovery Jobs used their current live CronJob templates. Explicit CronJob ownership lets
the controller record their completion and enforce its existing concurrency policy. Server
dry-run passed before creation. Images, arguments, resources, placement, and mounts stayed
identical to the maintained templates.

| Recovery Job                           | Node                           | Completion, UTC     | Result                                           |
| -------------------------------------- | ------------------------------ | ------------------- | ------------------------------------------------ |
| `ihv-reference-ingest-repair-20261004` | `suncave-4`                    | October 5, 06:20:56 | Processed 0, skipped 744, failed 0               |
| `influxdb-restore-repair-20261004`     | `bw6600-02.ts.fresnostate.edu` | October 5, 06:16:54 | Restored 1 org, 3 users, 6 tokens, and 4 buckets |

These completions occurred at 23:20:56 and 23:16:54 Pacific on October 4. Both Jobs have a true
Complete condition. Their Pods completed with zero exit codes. The restore read the fresh
`/snapshots/meta/2026-10-05T061508Z` backup and verified its 86,016-byte Bolt file.

Ingestion initially lacked an eligible GPU node. It obtained capacity on `suncave-4` after
about two minutes. Both init containers then passed. A proposed CPU fallback never started: the
guard detected admission of the GPU Pod and stopped before any mutation. The exact GPU template
completed. Its model log includes the usual CPU assignment warning for some ONNX operations.
This run verifies incremental ingestion recovery, without establishing fresh document embedding
because all 744 PDFs were unchanged.

The original ingestion failure and both terminal Pods were removed after saving their
definitions, available events, and unavailable-log results. The original restore timeout record
was archived and removed after the exact-template restore passed. UID and resource version
preconditions guarded deletion. Both CronJobs now record these fresh completions as their last
successful execution. The completed recovery Jobs retain their normal history.

## Evidence limits and remaining work

The successful restore does not identify the original timeout cause. The original ingestion
logs also remain unavailable. Prior dependency evidence and the recovered execution support
recovery, without proving the original node or storage fault.

Keep the H4 failure and its unfinished product task. Recover its saved bounded-cache
diagnostics before choosing another full conversion. The existing public COG remains intact.
See the [H4 task](../../../map/TODO.md) and
[recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md).

Old terminating Pods remain under their existing shutdown and writer-isolation holds. The
failed WebDAV Pod exited 143 during the requested Pacific pause. It remains in deletion. The
retained sorter Pod also awaits termination on an unavailable node. Neither represents a new
execution failure. Do not restart paused consumers to clear their alerts.

Private inventories, definitions, logs, events, and deletion evidence are in
`/tmp/ihv-failure-investigation-20261004/`. Recovery read no Secret resources and changed no
maintained runtime source or live controller specification.

## Final verification

All 109 original PVC names and UIDs match the initial inventory. CronJob, Deployment, and
StatefulSet specifications also match across all three namespaces. A second collection read
confirmed the same green Qdrant inventory after ingestion completed.

Prometheus no longer reports either recovered Job failure, either CronJob failure or stale
success, or the two failed ingestion Pods waiting for init. The remaining failed-Job alert is
H4. The remaining container-wait alert is the old terminating sorter. A fresh Pod inventory
found no other non-terminating Pod outside Running or Succeeded.
