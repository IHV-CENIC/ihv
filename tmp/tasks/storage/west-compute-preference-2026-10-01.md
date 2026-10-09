# West preference for remaining normal jobs

Verified October 1, 2026, at 14:23–14:31 UTC. The live audit covered active Deployments,
StatefulSets, and CronJobs in `ihv-cenic` and `nrp-thingsboard`. Core sensor and ThingsBoard
services, stateful members, and their listed backup and monitoring jobs already had West
placement or a West preference. Regional database mirrors and the East archive backup keep
their independent placement. CVAT, map UI, and restart jobs are outside this sensor, backup,
and monitoring slice.

Four active CronJobs lacked a West preference. Their sources and live templates now prefer
`topology.kubernetes.io/region=us-west` with weight 100:

| CronJob                        | Source                                  | Admission check                                               |
| ------------------------------ | --------------------------------------- | ------------------------------------------------------------- |
| `ihv-reference-ingest-nightly` | `mcp/k8s/reference-ingest-cronjob.yaml` | GPU-sized probe stayed Pending.                               |
| `ihv-s3-to-cephfs-nightly`     | `storage/k8s/s3-to-cephfs-cronjob.yaml` | Probe assigned to `fiona8.ucsc.edu` in West.                  |
| `ihv-cephfs-free-space-health` | `storage/k8s/s3-to-cephfs-cronjob.yaml` | Probe assigned to `k8s-u200-00.calit2.optiputer.net` in West. |
| `ihv-sort-unsorted-nightly`    | `mcp/k8s/sort-unsorted-cronjob.yaml`    | Probe assigned to `cph-dgx-node6.humboldt.edu` in West.       |

Each live patch passed server admission. A comparison with the saved live spec showed that only
the preferred affinity changed. The required hostname exclusions, architecture selector,
storage references, and schedule stayed in place. The sorter render helper now keeps the West
preference when a manual node exclusion is added.

Each probe used its CronJob's node selector, affinity, and application container resource
requests and limits. The probes did not mount claims or run application containers. Their
assignments prove scheduler admission for the sampled capacity. They do not prove a full
nightly run. The reference ingest probe requested one GPU, 4 CPUs, and 10 GiB of memory. It
stayed Pending for 48 seconds. Scheduler events reported insufficient GPU, CPU, or memory
capacity among eligible nodes.

A real Job from `ihv-cephfs-free-space-health` completed on `exp-19-12.sdsc.optiputer.net` in
West. Its log reported 20.6% CephFS use and 8,730.66 GB available, above the 500 GB alert
threshold. The other three jobs must be checked after their next natural runs. Reference ingest
also needs a successful GPU admission before its rollout can be called verified. Keep the
parent TODO in progress until that proof and the remaining workload audit pass.

Evidence: `/tmp/ihv-west-preference-20261001/` contains the predeploy live CronJobs, scheduler
probe results and events, and the completed health Job and Pod.

## Reference ingest admission recheck

At 18:29 UTC on October 1, the live CronJob still had the West preference at generation 13. A
new probe used the same node selector and affinity. It also requested one GPU, 4 CPUs, and 10
GiB of memory, with the same container limits. The probe stayed Pending for 50 seconds. The
scheduler found no node for the full request. Its event cited GPU, CPU, and memory shortages,
taints, and unschedulable nodes. I removed the probe.

No reference ingest Pod has reached a node since the rollout. The scheduled 11:00 UTC Job
predates that rollout. The scheduler assigned both of its Pods to
`ry-gpu-09.sdsc.optiputer.net` in West. Both failed before indexing. Their
`UnexpectedAdmissionError` reports a lost GPU during the NVIDIA device plugin allocation. The
node now has a remediation `NoSchedule` taint.

The older West assignment does not prove admission after the rollout or a successful ingest
run. Keep the task open until a new Pod reaches a node and its Job result is checked. Evidence
for this recheck is in `/tmp/ihv-reference-admission-20261001/`.

## October 1 evening recheck

Observed October 1 at 22:07–22:14 Pacific (October 2 at 05:07–05:14 UTC). The live audit
covered both namespaces again. Normal sensor, backup, and monitoring templates retain their
West preference or existing West placement constraints. Regional mirrors and hardware
constraints remain in place. MCP uses Pod affinity to stay with Qdrant. CVAT, map UI,
JupyterHub, WebDAV, and their restart jobs remain outside this slice. No source or live
placement configuration changed during this recheck.

The new natural sync Job, `ihv-s3-to-cephfs-nightly-29848440`, reached
`k8s-haosu-24.sdsc.optiputer.net` in West. Its Pod remained Pending more than three hours after
assignment. Neither init container started. Events report a CSI mount failure on the Pacific
`ihv-data-cephfs` claim. The latest event says an operation with the volume ID already exists.
The sync lease was absent, consistent with the lock container not starting. West assignment
proves scheduling, but this Job has not proved successful execution.

The 21:00 and 22:00 Pacific free-space health Jobs also failed with `DeadlineExceeded`. The
latter Pod reported a mount timeout, followed by an existing-operation error, before its
five-minute deadline. Kubernetes deleted that Pod. These events establish the startup failure,
but do not establish its underlying CSI or storage cause.

An existing WebDAV Pod on `k8s-usra-01.calit2.optiputer.net` returned directory metadata and a
short directory listing from the same mounted claim within a ten-second bound. This check does
not prove new-Pod mount recovery or full filesystem health. A new read-only health Job,
`ihv-west-cephfs-health-20261001b`, reached `k8s-chase-ci-01.calit2.optiputer.net` in West. It
reported the same mount timeout and existing-operation error. No container started. The Job
failed at 22:14:37 Pacific with `DeadlineExceeded`. This reproduces fresh-Pod startup failure
on a second West node. The diagnostic Job was removed after its terminal state and events were
saved.

A new reference probe copied the current node selector, affinity, and indexer resources. It
requested one GPU, 4 CPUs, and 10 GiB of memory, with the original limits. It remained
unschedulable for 122 seconds. Events reported GPU, CPU, and memory shortages, taints, and
unschedulable nodes. The probe was removed. No new reference Job ran. The prior failed Job
remains the only retained natural run.

The retained sorter Job, `ihv-sort-unsorted-nightly-29847360`, completed on Central before the
preference rollout. It cannot verify admission after that rollout. The next natural sorter and
reference runs are due at 01:00 and 04:00 Pacific on October 2. No overlapping manual sorter or
sync Job was started.

The placement task remains open. Fresh reference admission, its Job result, the next sorter
result, and successful natural sync execution remain unverified. The TODO now tracks fresh-Pod
CephFS recovery and the observed West snapshot-check failures separately. The focused manifest
and helper checks passed all 34 tests. Repository lint passed, including Mypy and prose checks.
Only evidence and task records changed. Semantic code review was skipped because no runtime
contract or configuration changed.

Evidence: `/tmp/ihv-west-task-20261001-recheck/` contains the immutable slice baseline, both
namespace inventories, node labels, Pod states, events, probe configuration, and the
existing-mount read result.

## October 2 reference-ingest result

The October 2 natural Job, `ihv-reference-ingest-nightly-29848980`, completed at 04:08:44
Pacific (11:08:44 UTC). Its Pod, `ihv-reference-ingest-nightly-29848980-8kwkx`, ran on
`ry-gpu-15.sdsc.optiputer.net`. Fresh node labels identify that node as `us-west`. The Job
belongs to the current CronJob and was created after the preference rollout.

The admitted Pod retained the configured node selector, affinity, and resource values. The
indexer requested one GPU, 4 CPUs, and 10 GiB of memory. Its limits remained one GPU, 4 CPUs,
and 12 GiB of memory. Admission also supplied ephemeral-storage defaults. Both init containers
and the indexer exited zero. The sync completed, and the payload-index setup reported both
keyword indexes. The indexer reported `processed=0, skipped=744, failed=0`.

This natural run proves GPU allocation, West placement, and incremental execution after the
rollout. It clears the earlier reference-ingest admission blocker. All PDFs were unchanged, so
this run does not prove fresh embedding throughput or GPU utilization. The indexer log contains
ONNX Runtime execution-provider warnings about node assignment and CPU shape operations. Those
warnings remain in the saved log. This record does not claim a warning-free run or a measured
performance result.

The retry check did not create another probe or ingest Job. The TODO now removes the reference
admission requirement from the remaining placement proof. Sorter and S3-to-CephFS proof remain
open. No runtime configuration changed. The existing October 1 record and its pending recovery
work remain intact.

Evidence: `/tmp/ihv-reference-retry-20261002/` contains the pre-edit baseline, current CronJob,
Job ownership and terminal state, admitted Pod, current node labels, and all three container
logs. Evidence assertions verified ownership, configured resource parity, West placement, zero
exit codes, and the incremental summary.

## October 2 sorter and sync recheck

The next natural sorter Job, `ihv-sort-unsorted-nightly-29848800`, reached
`cph-dgx-node9.humboldt.edu` in West. At 11:00:13 Pacific it reached its ten-hour deadline
without starting its application container. The Job reports `FailureTarget` with
`DeadlineExceeded`. At the 12:21 Pacific recheck, one Pod remained terminating. The sync Job,
`ihv-s3-to-cephfs-nightly-29848440`, remained active on West after seventeen hours. Neither
init container had started. Its latest event reports an existing CSI operation for the claim.
The three retained hourly health Jobs also failed at their five-minute deadlines.

These results verify sorter and sync scheduling on West. They do not verify successful
execution. The original resource needs, exclusions, images, claims, and schedules remain
unchanged. The placement task remains in progress until usable filesystem access and natural
sorter and sync results pass.

A fresh read-only Pod on the existing West WebDAV node mounted `ihv-data-cephfs` and started.
Its Python process then stalled on a directory read, with kernel disk-wait state and
`iterate_dir` as its wait channel. The existing WebDAV read returned directory metadata but not
a directory listing. This extends the recovery scope beyond new-Pod mount failures. See the
[October 2 incident](../../../k8s/monitoring/incidents/2026-10-02-pacific-cephfs-read.md).

Evidence: `/tmp/ihv-west-placement-20261002/` contains the immutable dirty baseline, current
CronJobs, Jobs, Pods, node labels, claim identity, events, and read-only probe records.

## October 4 paused execution checkpoint

The 23:58 Pacific inventory confirms that sync, sorter, and health CronJobs remain suspended
under the user's Pacific file pause. All three retain their weight-100 West preference. WebDAV
and the CVAT file consumers remain scaled to zero. No paused consumer was restarted. See the
[winddown record](../../../k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md).

Qdrant and MCP are Ready together on West with unchanged claims. Fresh public HTTP and native
MCP search/fetch passed. Reference ingestion also completed its exact-template recovery run on
West with 744 unchanged PDFs and zero failures. This does not supply the missing natural sorter
and sync execution proof.

The placement task remains in progress. Restore usable file access or complete the verified
West file migration before resuming the paused schedules. Then require successful natural
sorter and sync Jobs. The existing file recovery and migration tasks retain those dependencies.
Current inventory assertions and the pre-edit baseline are in
`/tmp/ihv-task-qdrant-20261005T065610Z/`.

## October 5 node-review progress

Fresh inventories retain West placement for normal sensor, backup, and monitoring templates.
The latest natural reference ingest Job completed on West. Regional mirrors keep their
independent constraints. File schedules remain suspended under the Pacific pause.

Sixteen due exclusions have current scheduling blocks. Normal probes stayed unassigned with
`FailedScheduling`, and the second node read confirmed their blockers. Retain those exclusions
and review them by October 12. Six corrected heartbeat probes passed on Patternlab and both Ry
GPU nodes. Other paths remain unqualified, so those three records stay due. All 31 remaining
due records keep their dates. See the
[node review](../../../k8s/monitoring/incidents/2026-10-05-node-review.md).

The guarded ConfigMap patch updated only fourteen reviewed records already deployed. Live
readback and a mounted native-checker Job passed on West. The checker still reports the exact
31 due nodes with exit 1. All 106 claim identities and every controller specification match the
initial inventory. Pending registry drift and every workload profile remain unchanged. The
parent task remains in progress until the remaining reviews and successful natural sorter and
sync executions pass.

## October 5 Shore backup review

Fresh normally scheduled Pods on c5226 and c5930 verified the latest natural ThingsBoard
backup. Both read-only mounts passed SHA-256 and archive-list checks for 539,933,430 bytes. The
separate-day c5226 check completes its remaining mount qualification after September 29's full
writable backup. Remove only c5226 from the backup exclusion profile. The generated CronJob
retains its West preference and every other backup setting.

Keep c5930 excluded through October 12. Its Always image resolution took 21 ms, which does not
prove a fresh layer download or explain the historical pull failure. The source checker still
exits 1 with 29 reviews due. Scoped live patches passed API readback. A West Job verified the
mounted payload hash and the same 29 due nodes with native exit 1. All 106 claim identities and
other controller specifications remain unchanged. Six unrelated StatefulSet UIDs changed during
the interval, with identical specifications. Keep the parent task in progress and the Pacific
file consumers paused. See the
[backup review](../../../k8s/monitoring/incidents/2026-10-05-shore-backup-review.md).

## October 5 PurpleAir qualification

The maintained PurpleAir collector completed a full run on c1703, its original startup-failure
node. Both sinks returned one record with identical values for all 25 reported fields at the
source timestamp. This qualifies the current collector path after the earlier source-only
checks. The guarded live patch reconciled the image and module, uses the 1 CPU/2 GiB floor, and
removes only this PurpleAir exclusion. West preference and the ten-minute schedule remain
intact. API readback and a West mounted-payload Job passed, with the exact 28 due names and
native exit 1. The next scheduled collector Job completed on `fiona-dtn-1.calit2.uci.edu` in
West at 16:00:32 UTC. Its image, command, and CPU/memory values matched the candidate, and
stored values matched across all 25 fields in both sinks.

Readback first found a route mismatch, then a shared Flux CSV parser defect. The corrected
primary read route and table-header parser passed live exact parity. Packaged reader release
has its own TODO item because the collector image does not include that module. The native
checker still exits 1 with 28 due reviews. Preserve the Pacific file pause and keep the parent
task in progress. See the
[PurpleAir review](../../../k8s/monitoring/incidents/2026-10-05-purpleair-node-review.md).

## October 5 evening placement audit

At 18:43 Pacific, read-only inventories covered Deployments, StatefulSets, CronJobs, Jobs,
Pods, and claims in `ihv-cenic` and `nrp-thingsboard`. Current node labels establish compute
regions. The audit verified 23 active normal service controllers with 38 Ready Pods on West.
This covers sensor ingestion, public sensor reads, ThingsBoard application services, Kafka,
ZooKeeper, Valkey, primary Influx, the Influx proxy and bridge, TimescaleDB, Dagster,
alert-audit, Qdrant, and MCP. MCP keeps its required Qdrant colocation. Primary Influx keeps
its required `ucsd-nrp` zone. Every currently labeled node in that zone belongs to West.

All 25 normal CronJob templates retain a West preference or required West selector. The count
includes the three paused file schedules. Regional backup copies keep their independent
placement. CVAT, map UI, JupyterHub, and generic restart schedules remain outside this slice.
The inactive handoff fixtures and independent database mirrors are also excluded from the
normal service count.

Eleven latest retained successful Jobs have Pods with verified West node labels. They cover
PurpleAir, Dagster run-Pod health, Map database TLS health, both archive deadmen, node review,
alert email, Influx metadata snapshot, snapshot check, standby reconciliation, and watchdog.
Other successful Jobs no longer have retained Pods, so this audit cannot recheck their admitted
nodes. A successful email Job does not establish new recipient delivery. These inventories do
not replace application, quorum, database parity, or backup restore checks.

The deployed node registry has zero reviews due as of October 5. This readback verifies the
registry contents. It does not replace the earlier mounted checker result or the next natural
weekly run. Existing exclusions remain in place. Forty-five records are due October 12, and one
is due October 9. The separate ConfigMap drift task remains open.

Sync, sorter, and filesystem health remain suspended. Their weight-100 West preferences remain
in place. No paused file consumer was resumed, and no live resource was changed. The parent
placement task remains in progress because successful natural sorter and sync runs are still
required. Follow the
[resume requirements](../../../k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md#resume-after-verified-recovery)
after file recovery or verified West migration. Preserve writer shutdown and Lease checks
before admitting file writers.

The private inventory, deployed registry, placement assertions, and read-only slice baseline
are stored at:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-placement-20261006T014318Z/`.

The focused manifest and runtime checks passed 22 tests. The formatter target checks passed
four tests. The first repository lint run failed because Prettier read the tracked sensor CSV,
which exceeded its 2 GiB file limit. Excluding CSV data from Prettier repaired that failure,
and `direnv exec . make lint` passed, including Mypy on 1,351 source files.

The user then requested removal of `ihv-sensor-data-2026.csv` from tracking and history. The
CSV appeared only in the latest unpublished local commit. Both remote `main` branches were
still at its ancestor `57bb526c`, so no remote rewrite was needed. The amended commit removes
only the CSV. Its local file size, inode, and modification time remain unchanged. All other
branch references remain unchanged. The specific old-commit reflog entries were removed. The
root Git ignore rule prevents tracking this export again, and Prettier excludes CSV data.

Final garbage collection removed the CSV blob and replaced commit from the local Git object
database. All other branch, remote, stash, and checkpoint references remain unchanged. Git
object storage is now 605.50 MiB, with zero garbage files. The final repository lint run
passed. Both review axes passed. No runtime source changed, so no rebuild or reload was needed.

## October 5 late execution checkpoint

The 21:24 Pacific inventory again verifies 23 normal controllers with 38 Ready Pods on West.
All 25 normal CronJob templates retain West placement. Twenty-four retained successful Jobs
have successful Pods on West. Regional copies retain their independent placement.

Sync, sorter, health, Pacific ODM backup, and the CVAT import autoscaler remain suspended. All
11 paused file Deployments remain at zero replicas. No retained Job or Pod mounts
`ihv-data-cephfs` or `cvat-backend-data`. Their absence does not prove old-process shutdown or
storage recovery. No sync Lease is present. Both candidate West file claims remain absent. All
47 claims in `ihv-cenic` and 61 in `nrp-thingsboard` match the earlier inventory by name and
UID. No live resource changed.

The task remains in progress. Follow the saved resume requirements after verified file recovery
or West migration. Then verify successful natural sorter and sync runs. This checkpoint did not
start a file probe, resume a schedule, or supply new file-read evidence.

The 21:20 Pacific PurpleAir Job retained a failed attempt on
`k8s-chase-ci-02.calit2.optiputer.net`. Its log reports `urlopen error [Errno -3] Try again`.
The retry completed on `nautilus-it-cpu11.fullerton.edu` with exit zero. Both nodes are on
West. Retry success does not establish the cause. A separate root TODO records bounded DNS and
source-request diagnosis.

Private inventories, placement assertions, the failed log, and the immutable slice baseline are
in `/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-task-20261006T042439Z/`.

## October 5 paired file-recovery checks

The original shared-file claim still fails fresh startup. Read-only Jobs tested
`ihv-data-cephfs` on Haosu and Fullerton in West. Both reached their 180-second deadlines. No
application start was observed. Their CSI events report mount timeouts and an existing
operation for the original volume ID.

Matching controls used `ihv-data-cephfs-west-v1` on those same nodes. Each pair kept the same
pinned Python image, script, UID 1000, resources, and read-only settings. Both West controls
completed with exit zero. They listed the volume root and intake directory, then read a 64 KiB
intake-file sample. Both sample hashes matched an independent authenticated S3 range read. This
verifies fresh directory and sample access. It does not verify the whole file or complete
migration.

The two-node result supports a failure tied to the original storage path. It does not identify
the underlying Ceph, network, or CSI cause. The legacy Pacific recovery TODO retains that
investigation. No node exclusion changed. The failed probes and their events remain available
as evidence.

The West staging copy remains active. Full copy verification, source reconciliation, consumer
permissions, cutover, and natural sorter and sync results remain open. All original claims and
production pause settings remain unchanged. The successful control probes received normal
guarded deletion after evidence capture. Both failed source Jobs remain retained. Their Pods
followed normal deadline termination. No claim or production controller was deleted by this
slice.

Private definitions, admitted objects, Pod states, CSI events, control logs, independent sample
proof, and the slice baseline are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-pacific-recheck-20261006T051417Z/`.

## October 6 sorter resume checkpoint

The former sorter node rebooted after its old Job's deadline and deletion request. A fresh
sorter-image Job now passes read-only West intake access and exports all 39 PostGIS boundaries.
The guarded resume changes only the CronJob's suspension field. It preserves the 01:00 Pacific
schedule, resources, images, claim, and West preference. This preflight does not establish
successful sorting. The later natural West run passes all 91 sets and fresh report readback.
Refresh the normal-controller placement audit before closeout. See the
[resume record](west-primary-file-migration.md#october-6-sorter-resume-and-paired-backend-check).

## October 7 placement closeout

At 12:53 Pacific, fresh read-only inventories covered both namespaces and current node labels.
All 23 normal service controllers have their 38 expected Pods Ready on West. The controller
selectors and owner UIDs establish Pod ownership. The audit uses actual controller names from
the inventory, including all active native ThingsBoard services. MCP retains Qdrant colocation.
The deployed node registry has zero reviews due as of October 7.

All 25 normal CronJob templates retain a West preference or required West selector. Sync,
sorter, and filesystem health are active and mount the verified West shared-media claim.
Twenty-three normal CronJobs have retained successful Jobs with successful Pods on West. Node
review and the older Influx restore drill no longer retain successful Pods for a fresh node
check. Their successful history remains recorded. This limit does not invalidate their verified
West templates or replace their separate runtime qualification.

The natural sync Job `ihv-s3-to-cephfs-nightly-29855640` completed on Fullerton at 20:42
Pacific on October 6. Its log confirms completed intake and sorted checks and successful Lease
removal. The natural sorter Job `ihv-sort-unsorted-nightly-29856000` completed on SDSC at 01:06
Pacific on October 7. Its log confirms all three report uploads. The existing
[natural sorter acceptance](west-primary-file-migration.md#october-7-natural-sorter-acceptance)
verifies all 91 sets and complete report readback. The fresh noon health Job completed on West
with 2,864.77 GB available, above the 500 GB threshold. Natural reference ingest also completed
on West after GPU admission.

All 47 original claims in `ihv-cenic` and 61 in `nrp-thingsboard` retain their names and UIDs.
Only the two documented West file claims were added. Regional copies keep independent compute
placement. CVAT, map UI, JupyterHub, generic restart schedules, and inactive handoff fixtures
remain outside this sensor, backup, and monitoring scope. This audit changed no live resources.
Application failover, quorum, complete restore, and separate incident investigations remain in
their own tasks. The placement task is complete.

Private inventories, node labels, the deployed registry, assertions, Job logs, and the
immutable slice baseline are stored at:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-07-west-placement-20261007T195301Z`.
