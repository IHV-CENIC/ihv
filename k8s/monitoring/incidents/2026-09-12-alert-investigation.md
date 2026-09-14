# September 12 alert investigation

All times are UTC. Captured metrics and workload records are in `tmp/alerts-20260912/`.

## Archive watchdog

The three archive alerts share one failing `nightly-upload` check. The heartbeat itself
remained fresh. At 18:05, its age was 36.8 seconds against a 180-second limit.

The Mac state records exit 143 during upload at 17:21:46. The upload began at 09:00:04. The
user explicitly stopped this long upload in the separate task,
`Refine ingestion sorting pipeline`. That task installed the replacement uploader and paused
the schedule during the legacy-file baseline decision. The user approved that baseline, and
baseline processes were running during this investigation. The nightly LaunchAgent was still
unloaded at 18:08.

This is an intentional maintenance interruption, not a failed archive heartbeat transport. Do
not overwrite the failed state, release another task's lock, or start a duplicate upload. The
upload task owns schedule restoration. The watchdog must report actual upload progress or
success before these alerts can count as recovered. No archive recovery is claimed here.

## CVAT autoscaler

Historical metrics retain eleven Jobs with failed attempts between 02:04 and 07:05. Ten Jobs
reached `DeadlineExceeded` on two nodes:

| Node                              | Jobs with deadline failures                                                        |
| --------------------------------- | ---------------------------------------------------------------------------------- |
| `k8s-haosu-07.sdsc.optiputer.net` | `29819644`, `29819668`, `29819677`, `29819685`, `29819695`, `29819701`, `29819710` |
| `k8s-haosu-15.sdsc.optiputer.net` | `29819726`, `29819845`, `29819863`                                                 |

Each suffix belongs to `cvat-import-worker-autoscaler-<suffix>` in `ihv-cenic`. Several Pods
had repeated `ContainerCreating` samples. This was not exclusively a startup failure. Job
`29819701` also had a `Completed` container sample at 03:05 while its Job later reported a
deadline failure. Pod `29819710-9dbqr` retained running samples through 03:19, after its
five-minute Job deadline. These discrepancies need node runtime and controller logs. The
deleted Pods and expired Kubernetes events cannot establish the exact underlying fault.

The 03:18 alerts followed Job `29819710` and the stale success timestamp. New scheduled Jobs
were succeeding during this investigation. Jobs `29820605` and `29820606` finished in 26 and 14
seconds. These successes prove recovery, not repair of either node.

The autoscaler now excludes only these two additional nodes. The registry sets a September 19
review date. This mitigates repeat placement on nodes with observed deadline failures. It does
not claim a cluster runtime repair. The completed-Job TTL increases from five minutes to one
day, while the existing history limits retain two successes and three failures. This preserves
more evidence for the next investigation without accumulating daily Jobs.

## CPU warnings

Dagster run `8f66658a-fc20-4566-9a90-6f3cc3d29b4c` completed its operator review at 02:07:10.
Its logs show continuing step launches, followed by `RUN_SUCCESS`. The parent reserved four
cores and used at most 0.124 cores in the incident's five-minute usage samples.

The parent coordinates separate workers. The installed Dagster executor also inherits the
launcher's resource defaults for steps. A global reduction would therefore affect worker
capacity. Preserve those defaults pending a separate coordinator-only allocation change. The
supplied warning cleared when this successful run finished. No stuck-run repair is needed.

The S3 mirror completed at 04:09:20 and copied 1.906 GiB. Its incident usage peaked at 0.091
cores. A seven-day query of retained mirror samples peaked at 0.135 cores. The Pod reserved 1.1
cores: one core for sync and 0.1 for the lease helper. The sync allocation now requests and
limits 0.9 cores, leaving the helper unchanged. The total reservation is one core, with ample
headroom above observed demand. Memory stays at 3 GiB for sync. The resource alert thresholds
remain unchanged. The next scheduled mirror must verify runtime under the new allocation. No
duplicate mirror was started.

## PostgreSQL memory warning

`thingsboard-native-postgres-3` is a healthy standby in a three-instance cluster. Its memory
rose from below the 20 percent threshold to about 2.63 GiB by 18:00, clearing the supplied
warning. The allocation is 12 GiB per instance.

The primary is `thingsboard-native-postgres-1`. Its retained seven-day memory peak was about
9.47 GiB. Equal instance capacity supports promotion during failover. Preserve the memory
allocation and useful cache. All three instances were ready, and the operator reported a
healthy cluster. No memory reduction or alert suppression is justified by this standby alone.

## Validation

The placement check failed before the change because CVAT could still use `k8s-haosu-07`. After
the change, the same check passed. All 15 focused registry and mirror tests passed. Server-side
dry runs accepted both patches. UID and old-value tests protected each live patch. The deployed
CronJobs and node-review ConfigMap match the scoped changes.

Scheduled CVAT Job `29820613` used the new exclusions and completed at 18:13:34 on
`dtn-sp.testbeds.rnp.br`, 34 seconds after creation. The live retention value is 86,400
seconds. The mirror now requests one total core. This verifies deployment, not a new mirror
execution.

At 18:13, the supplied Dagster, mirror, PostgreSQL, and CVAT alerts were absent from firing IHV
rules. The archive dead-man and failed-run alerts remained active. Existing PostGIS and
InfluxDB standby memory warnings also remained, outside the supplied alert set.

The first aggregate run found a stale hard-coded node list in the CVAT manifest test. A
concurrent upload-task edit changed that assertion to read the managed registry. The focused
checks passed against that edit. This test correction is not owned by the alert investigation.
The incident record passed Markdown and prose checks. The final aggregate gate is still
running. Unrelated upload and ingestion changes remain outside this investigation's ownership.

## Follow-up: 18:40 through 18:52 archive transitions

The restarted upload completed successfully at 18:55:40. The Mac state records `status=ok` and
`stage=complete`. At 19:23:51, every Mac watchdog check passed. The cluster dead-man last
succeeded at 19:23:45, and the scoped Prometheus query returned no archive alerts. Evidence is
in `tmp/alerts-20260912-followup/`.

The Mac log establishes the cause of the short failure interval:

| UTC      | Observation                                                                             |
| -------- | --------------------------------------------------------------------------------------- |
| 18:29:10 | The user-authorized replacement upload started.                                         |
| 18:29:12 | The watchdog accepted the live upload process and reported healthy.                     |
| 18:29:16 | Pre-upload reconciliation started.                                                      |
| 18:43:58 | Reconciliation was healthy at 882 seconds, below its 900-second limit.                  |
| 18:45:01 | The same live process exceeded that limit at 945 seconds. Only `nightly-upload` failed. |
| 18:48:11 | Reconciliation remained over its limit at 1,135 seconds.                                |
| 18:48:49 | Reconciliation completed and the upload stage started.                                  |
| 18:49:14 | The watchdog reported healthy again under the upload-stage deadline.                    |
| 18:55:40 | The entire run completed successfully.                                                  |

The upload task measured 19.5 minutes of reconciliation, including byte checks before local
duplicate deletion. It removed 5,638 duplicate files and aligned 26 sorted files. The
subsequent upload selected five files, about 253 MiB. This was a duration warning during known
one-time cleanup, not an upload crash or stale heartbeat.

The 18:45 recovery and failure belong to different monitors. The Prometheus bridge cleared the
older stale-success episode. The direct dead-man then reported the new reconciliation timeout.
The stale-success rule fired again after successful checks stopped, then cleared after the
18:49 direct recovery. These observations do not indicate a false recovery defect. The existing
15-minute reconciliation deadline remains unchanged. Raising it for this one-time cleanup would
also delay detection of future normal-run stalls.

The first recovery had a separate delay. Mac health changed at 18:29, but the recorded cluster
last-success time remained 17:21:45 until Job `29820639` completed at 18:40:23. Historical Job
metrics show creation through `29820622`, then resume at `29820639`. The retained Kubernetes
event confirms that the latter Job was created at 18:39:37. The CronJob suspension metric
stayed zero. This supports a scheduling or observation gap, not a claim that the Mac stayed
unhealthy until 18:40. Controller and API audit evidence is still needed to establish why the
intermediate runs are absent. Current success does not prove that underlying gap is repaired.

## Follow-up: 19:32 through 20:30 service outage and false recovery

Evidence is in `tmp/alerts-20260912-evening/`. The 19:32 stale-success warning followed a
recorded success gap from 19:27:48 to 19:34:11. Mac watchdog observations remained healthy
during this interval. The retained evidence does not establish the scheduling gap's cause.

A separate service outage began near 20:06. Both sensor ingestion replicas lost readiness. The
Mac heartbeat POST timed out at 20:06, then received HTTP 503 responses through 20:20. The
dead-man could not read the same service. Alert bridge Jobs also failed to persist their audit
records, with connection-refused errors. This was not another nightly-upload timeout.

PostGIS was on `k8s-haosu-24.sdsc.optiputer.net`. Its node Ready condition became Unknown from
20:07 through 20:08, then returned True at 20:09. The old database Pod disappeared. Replacement
Pods were created on `k8s-3090-01.clemson.edu` at 20:08:48 and 20:10:37. The final replacement
logged crash recovery and accepted connections at 20:11:29. Both ingestion replicas remained
unready until the 20:21:30 metric sample. The scheduled PostGIS restart did not run during this
interval.

These observations connect the service outage to loss and replacement of its PostGIS
dependency. They do not establish why the node lost readiness, why two replacements were
needed, or why ingestion recovery lagged database readiness. Node reads are forbidden to this
account. Platform node, controller, and API audit logs are needed for those questions. The
PostGIS memory-underuse recovery followed Pod replacement. It does not prove better memory use
and was not a reason to reduce its allocation.

The Mac retained deliveries during the service outage. Outstanding deliveries peaked at 86 in
the captured minute samples. None was marked blocked. After the service returned, the backlog
fell to 54, 45, 30, and 17, then cleared its health threshold at 20:26. At 01:25:51 on
September 13, all Mac watchdog checks passed.

### Confirmed false recovery at 20:21

The database retained a healthy heartbeat whose source timestamp was
`2026-09-12T20:06:03.106877Z`. It was received at `2026-09-12T20:20:28.714796Z`, after 14
minutes 25.6 seconds of delay. At the direct recovery, its receipt age was only 39.9 seconds.
The old dead-man accepted receipt age alone. Its original observation was actually 905.5
seconds old, beyond the 180-second freshness limit.

This explains the direct recovery before the current delivery-backlog failure arrived. The next
stored heartbeat, at 20:22:00, reported `delivery-backlog`. Unlike the earlier reconciliation
transitions, this episode includes a reproduced false-recovery defect.

The dead-man now requires valid source and receipt timestamps. It adds positive delivery delay
to receipt age and rejects observations beyond the existing freshness limit. Receipt age
remains the minimum age when the sender clock is ahead. Nonfinite receipt ages and missing or
malformed timestamps fail closed. No freshness threshold was increased.

A regression drives the real transition entrypoint with the captured delayed heartbeat. It
failed before the repair because the dead-man returned healthy. After the repair, it reports
failure for that heartbeat and recovery for a fresh observation. All 20 focused dead-man tests
pass, including invalid timestamp and nonfinite-age cases.

The repaired runtime is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:26f2f0237d943c493fc86ccb767129f8b7ee4d101876bd8c3ae283c5bf1d2467`.
A cluster replay in that image rejected the captured delayed heartbeat and accepted a fresh
one. Its transition sender was replaced with an in-memory recorder. No test notifications were
sent, and the replay Job was removed after its log was saved.

The first image-only rollout exposed a legacy live command,
`scripts.chirpstack_archive_deadman`. Scheduled Job `29821054` failed at import. The live
command now matches the maintained manifest, `sensors.chirpstack.chirpstack_archive_deadman`.
The failed rollout Job was removed after its log and status were captured. Both patches used
UID and old-value tests, and preserved notification state and settings.

Scheduled Job `29821055` completed at 01:35:31 on September 13 with the new image and command.
It read a healthy heartbeat observed at 01:35:20.636669 and received at 01:35:20.791308. The
scoped Prometheus query returned no archive alerts. The repaired freshness check is deployed.
The underlying node outage and earlier scheduling gaps remain separate unresolved causes.

The full gate passed formatting, lint, type checks, builds, 3,651 main tests, and 126 Dagster
tests. The command was
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all`. Its log
is `tmp/alerts-20260912-evening/make-all.log`. Focused tests exercise the changed branches, and
the cluster replay covers failure and genuine recovery without sending messages.
