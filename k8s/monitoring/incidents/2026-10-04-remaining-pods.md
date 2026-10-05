# Remaining Pod review: October 4, 2026

The long startup waits reflect Pacific mount failures and unavailable-node recovery. The new
MCP Pod also has a scheduling failure. These Pods need dependency recovery before replacement.

## Scope and evidence

The first inventory at about 17:00 Pacific contained 113 Pods across `ihv-cenic`,
`nrp-thingsboard`, and `ihv-cenic-coder`. It identified 21 affected Pods, including one new
scheduled health probe. The review checked current events, node status, controller ownership,
service routing, and native PostgreSQL replication. A second Pod inventory confirmed the
retained stuck states. Private evidence is in `/tmp/ihv-remaining-pods-20261004/`.

No live resource changed during this review. Pod definitions and logs contain no proof that an
unavailable-node process has stopped. No force deletion or shared infrastructure change is part
of these decisions. PVCs and existing consumers remain intact.

## Long startup waits

These ages describe the Pods at the first snapshot. The mount events remained current through
the review. The first three workers, new WebDAV replica, and nightly sync have no started
application container.

| Pod in `ihv-cenic`                                    | Age, hours | Current blocker                                                          | Decision                                                              |
| ----------------------------------------------------- | ---------: | ------------------------------------------------------------------------ | --------------------------------------------------------------------- |
| `cvat-backend-worker-consensus-5bdb6f6859-fk5kr`      |         50 | `ContainerCreating`, 1,475 repeated Pacific data-volume mount errors     | Restore readable storage before replacement.                          |
| `cvat-backend-worker-utils-79757b8b6f-zfphs`          |         54 | Init container never started, 1,590 mount errors for `cvat-backend-data` | Qualify both required claims before restarting this worker.           |
| `cvat-backend-worker-qualityreports-756f4c5c9b-jn4ss` |         47 | `ContainerCreating`, 1,401 data-volume mount errors                      | Restore readable storage before replacement.                          |
| `ihv-cephfs-webdav-bc46ffbff-6hhr5`                   |         44 | `ContainerCreating`, 1,301 data-volume mount errors                      | Preserve the Ready older replica while qualifying the new mount path. |
| `ihv-s3-to-cephfs-nightly-29851320-lh679`             |         22 | Init containers never started, 654 data-volume mount errors              | Preserve Job and lock ownership. Qualify storage before another sync. |

All five assigned nodes report Ready. The current events report `FailedMount` and an existing
volume operation. This locates the immediate blocker at volume mounting. It does not establish
the underlying Ceph or CSI cause. The assigned nodes span several sites, so one replacement
node does not qualify the storage path.

The sixth storage-affected Pod is `cvat-backend-worker-webhooks-8685db87b6-d47pg`. Its Pod
phase still says `Running`, but its only application container is terminated with exit 255 and
reason `Unknown`. It is not Ready. It has 599 current mount errors after the node's status
recovery. Restore storage and then verify a normally replaced worker's startup and queue work.
The new `ihv-cephfs-free-space-health-29852640-9g7j7` probe also reported `FailedMount` shortly
after admission. A fresh probe therefore reproduced the immediate mount blocker.

## Scheduling and unavailable nodes

| Pod or group                                  | Evidence and decision                                                                                                                                                                                                                                                                                                                  |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| New `ihv-mcp-77b5fb64b4-xhdr7`                | Pending for about 45 hours. It has no assigned node. Scheduler events report affinity, taint, CPU, memory, and unschedulable-node constraints. Its colocated Qdrant instance is unavailable. Recover Qdrant and its ownership before assessing MCP placement again. Preserve the colocation contract.                                  |
| `qdrant-0` and old `ihv-mcp-77b5fb64b4-lbwxj` | Terminating on Sacramento's Unknown node. Its last Ready heartbeat is October 2 at 19:40 Pacific. Neither service has a Ready endpoint. Verify old writer isolation and the recovery copy before introducing another Qdrant writer.                                                                                                    |
| `map-postgis-west-1`                          | Terminating on Humboldt's Unknown node. The wildcard fence request remains. The canonical Map endpoint targets the Ready independent replacement. Preserve the old claims and quarantine until shutdown or isolation is proven.                                                                                                        |
| `cvat-clickhouse-shard0-0`                    | Terminating on an Unknown Humboldt node since September 30. Its cached Ready field still says true. Node status is stale, so this does not establish current service health. Preserve analytics data and exclusive ownership.                                                                                                          |
| `ihv-sort-unsorted-nightly-29848800-vqccx`    | Terminating on an Unknown Humboldt node. Its owner Job has `FailureTarget` and one terminating Pod. Retain until process stop is known. A new sorter also requires usable Pacific storage.                                                                                                                                             |
| `influx-read-proxy-848c69b899-75ksq`          | Old stateless Pod terminates on an Unknown Humboldt node. Its Deployment has two Ready replacement replicas. The old object is a cleanup candidate after termination verification. Service recovery does not prove the old process stopped.                                                                                            |
| `thingsboard-native-valkey-v2-0`              | Terminating on an Unknown Humboldt node. Its StatefulSet is already scaled to zero. Preserve the old claim until process stop is known. The newer cache generation remains separate.                                                                                                                                                   |
| `thingsboard-ts-handoff-930-west-return-0`    | Isolated test Pod terminates on Sacramento's Unknown node. The Pod has no owner reference, but the matching StatefulSet still requests one instance. Check the operator's desired state before disabling that fixture. Preserve its test claim and prevent an unintended replacement writer.                                           |
| `thingsboard-native-postgres-4`               | Not Ready on an Unknown Humboldt node. Native CNPG requests three instances but reports two Ready. This replica has no connection in the primary's current replication table. Recover the missing replica through isolated storage or verified old-process shutdown. Verify catch-up before restoring the third-instance health claim. |

The native primary remains `thingsboard-native-postgres-1`. A fresh read of
`pg_stat_replication` shows replica `-2` streaming in quorum mode. Five regional or test copies
also stream. Their observed replay gaps were zero bytes in that sample. These checks do not
prove replica `-4` healthy or establish a future failover outcome.

## Terminal Pods and stable restart counts

The two retained `ihv-reference-ingest-nightly-29851860-*` Pods failed during Qdrant payload
index initialization. Both init containers exited 7. The three retained failed Pods also
include `qdrant-snapshot-east-29851423-nb2jl`, whose saved log confirms connection refusal.
Recover Qdrant before new ingestion or snapshot executions. Preserve these failure records.

The older `cvat-backend-worker-qualityreports-756f4c5c9b-svz56` is completed but still deleting
on a currently Ready Houston node. Its application container exited zero. It has no finalizers.
Its deletion has been pending since October 2 at 17:42 Pacific. Normal deletion is already
requested. Inspect termination and mount cleanup before removing the object forcibly.

CVAT Redis and both Dagster control Pods remain Ready. Their restart counts stayed at 63, 458,
and 444 during the follow-up interval. Keep these running Pods. Historical counts alone do not
establish a current restart loop. All three Coder database Pods remain Ready.

## Recovery order

1. Recover exclusive Qdrant ownership and its service, then verify colocated MCP and dependent
   Jobs.
2. Restore readable Pacific volumes, then verify new CVAT, WebDAV, sync, and sorter execution.
3. Recover native ThingsBoard replica `-4` and verify streaming catch-up.
4. Verify old-process termination and retire obsolete Pods and the isolated fixture separately.
