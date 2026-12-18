# Pacific CephFS winddown: October 4, 2026

Pacific CephFS consumers are paused as we requested until storage recovery. Healthy Pacific
block-storage database replicas are exempt under the later instruction from us. The pause
preserves all claims and does not complete the West primary file migration.

## Scope and retained evidence

The inventory covers `ihv-cenic`, `nrp-thingsboard`, and `ihv-cenic-coder`. Access to Pods and
controllers in `ihv-jupyterlab` and `ihv-llm` is forbidden under the current tenant identity.
Those namespaces were not changed. This is not a cluster-wide shutdown.

Private definitions, guarded mutation records, deleted Job definitions, and original resume
settings are in `/tmp/ihv-pacific-winddown-20261004/`. The evidence directory is private to the
current user. Resource UID and version checks guarded each mutation. All 109 PVC identities are
unchanged: 47 in `ihv-cenic`, 59 in `nrp-thingsboard`, and three in `ihv-cenic-coder`.

## Paused controllers

All 11 Deployments that mount Pacific file claims now request zero replicas. Nine changed from
one to zero. The import worker and SAM3 shim were already at zero.

| Deployment group                                                                                         | Original replicas per Deployment | Paused replicas |
| -------------------------------------------------------------------------------------------------------- | -------------------------------- | --------------- |
| `cvat-backend-server`                                                                                    | 1                                | 0               |
| `cvat-backend-worker-annotation`, `chunks`, `consensus`, `export`, `qualityreports`, `utils`, `webhooks` | 1                                | 0               |
| `cvat-backend-worker-import`                                                                             | 0                                | 0               |
| `cvat-sam3-shim`                                                                                         | 0                                | 0               |
| `ihv-cephfs-webdav`                                                                                      | 1                                | 0               |

Five CronJobs changed from `suspend: false` to `suspend: true`:

- `cvat-import-worker-autoscaler`, to prevent the import worker from scaling up.
- `direct-odm-state-backup-pacific`.
- `ihv-cephfs-free-space-health`.
- `ihv-s3-to-cephfs-nightly`.
- `ihv-sort-unsorted-nightly`.

Nine Pacific-consuming Jobs and two completed autoscaler Jobs were archived and deleted. This
includes the retained failed `map-h4-cog-bounded-cache-20260928` Job because its template
mounts Pacific scratch storage. Its unfinished imagery work remains open. The other retained H4
failure has no Pacific mount and remains outside this shutdown. No matching Pacific Jobs remain
in the final inventory. No new file consumer has been admitted after the pause.

## Block-storage exception

The initial request covered all Pacific storage. Before the exception arrived, three CNPG
hibernation requests and the TimescaleDB scale-down request had already removed their Pods.
Those requests were reversed. All four replacement Pods now report Ready:

- `cvat-postgres-pacific-1`.
- `map-postgis-pacific-1`.
- `thingsboard-postgres-pacific-1`.
- `thingsboard-timescaledb-pacific-0`.

Their claims use `rook-ceph-block-pacific`. None mounts Pacific CephFS. Each CNPG cluster has
one Ready instance and no hibernation annotation. The TimescaleDB parent resource again
requests one instance. No primary database storage or routing changed. Pod readiness does not
establish a new replay-parity or failover proof.

The reversal uses the
[documented CNPG hibernation interface](https://cloudnative-pg.io/docs/1.25/declarative_hibernation/).

## Remaining termination

Seven CephFS Pod objects remain in normal deletion:

- `cvat-backend-server-554cd47dd9-mkkv5`.
- `cvat-backend-worker-annotation-64b567645c-52rfr`.
- `cvat-backend-worker-chunks-7fb99c4477-b487t`.
- `cvat-backend-worker-export-744d7677c4-b4d2h`.
- `cvat-backend-worker-qualityreports-756f4c5c9b-svz56`.
- `ihv-cephfs-webdav-847d7d958f-twwbv`.
- `ihv-sort-unsorted-nightly-29848800-vqccx`.

The server, annotation worker, and old quality worker report Succeeded. WebDAV reports Failed.
The chunks and export workers still have cached Running/Ready container status. A bounded exec
probe for each returned `container not found`. This indicates that the runtime no longer has
the named container, but full deletion remains unverified. The sorter is on an unavailable node
and already had a deletion request. No force deletion or finalizer removal was used.
Replacement controllers remain at zero or suspended while termination and storage recovery are
pending.

## Studio sync remains independent

At 18:08 Pacific, direct SSH inspection of Studio found its local bisync agent running with
last exit status zero. The latest saved completion was `2026-10-05T00:30:06Z`, or 17:30
Pacific. The nightly S3 upload reported `status: ok`, completed at `2026-10-04T09:10:46Z`, or
02:10 Pacific. Neither agent was changed.

Local NVMe-to-external-drive bisync and direct Studio uploads to S3 do not use the Pacific
CephFS claim. The paused cluster sync copies S3 intake to that claim. Cluster sorting, the
filesystem health check, WebDAV, and CVAT file consumers therefore remain unavailable. Current
local and S3 success does not establish delivery to CephFS.

## Resume after verified recovery

The October 6 shared-media recovery now permits sorter resumption. The old sorter node rebooted
after the deadline and deletion request. A fresh sorter-image Job passes read-only West media
access and PostGIS boundary export. The guarded patch resumes its unchanged 01:00 Pacific
schedule. Its October 7 natural West run passes all 91 sets and report readback. Keep CVAT
backend consumers paused because a paired fresh probe still fails to mount their Pacific claim.
See the
[current resume record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md#october-6-sorter-resume-and-paired-backend-check).

Keep the current holds until recovery is verified. Do not treat the healthy block replicas as
CephFS recovery evidence. Require a fresh read-only file consumer to mount and complete bounded
directory and file reads with retained CSI events. A new health Job must complete. Check old
writer termination and sync Lease ownership before admitting another sorter or sync Job.
Resuming CronJobs can schedule missed executions, so inspect their deadline and concurrency
settings first.

Restore only the nine original one-replica Deployments and the five original active schedules
when their dependencies are usable. Leave the import worker and SAM3 shim at zero unless there
is separate demand. Archive definitions are evidence, not manifests to apply blindly. The
[West migration plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md)
still requires complete source copies, verified destination bytes, and application acceptance
before cutover.
