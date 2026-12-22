# Alert and service audit, December 19

Times are UTC. The [alert query](queries/firing.py) ran at 04:09
([result](queries/firing.out)).

## Summary

- At 04:09 one alert fired in `ihv-cenic` and `nrp-thingsboard`: `KubeJobFailed` for
  `map-dagster-run-pod-health-29960810`. No `IHV*` alert fired in another namespace. We saved
  and deleted that Job at 04:10 (below).
- Five alerts were pending. Two were on the run and step Pods of the nightly
  `operator_review_table_job`. It started at 04:00:40 and ended at 04:13:38, before the
  one-hour hold. The other three were the kept memory alert of
  `map-postgis-west-recovery-20261002-3` and the step Pod's CPU metrics.
- Every Deployment and StatefulSet in both namespaces was fully ready. No Pod was in a failed
  state. [Pods](unhealthy.txt)
- Each of the 54 active CronJobs had a success after its last scheduled run, except
  `ihv-reference-ingest-nightly`, as on December 18. [CronJobs](cronjobs.tsv)
- Kafka had no under-replicated and no under-min-ISR partition. The leaders were 261, 268 and
  255, and the follower lag was 0. [Kafka](kafka.txt)
- Each running database cluster was healthy. The hibernated mirrors stayed hibernated.
  [Databases](databases.txt)
- Both ChirpStack archive watchdogs were healthy at 04:10 with no failed check.
  [Watchdogs](watchdogs.txt)
- The public hosts answered as on December 18, and `/splats/` answered 200.
  [Endpoints](endpoints.txt)

## etcd fault from 00:27 to 01:00

At 00:27:09 the Kubernetes API answered `etcdserver: mvcc: database space exceeded` to the
Patroni leader-lock update of `thingsboard-timescaledb-0`. Patroni could not reach its DCS, so
it demoted the database to read-only at 00:27:09. It took the lock again and promoted itself at
01:00:18. The Patroni log has 199 lines with the error.
[Patroni log](timescaledb-0-postgres.log)

This is the third etcd write fault in three days:

| Date        | Writes refused (UTC) | Record                                                                       |
| ----------- | -------------------- | ---------------------------------------------------------------------------- |
| December 17 | 01:35 to 02:31       | [etcd-space-1217](../etcd-space-1217/README.md)                              |
| December 18 | 02:44 to 03:06       | [alert-audit-1218](../alert-audit-1218/README.md#causes-of-the-new-failures) |
| December 19 | 00:27 to 01:00       | this record                                                                  |

The bridge `influxdb-timescaledb-bridge` got `cannot execute INSERT in a read-only transaction`
from 00:27:59 to 01:00:17 for both buckets. At 01:01:17 and 01:01:18 it wrote 984, 983 and 432
points up to 01:01:17, and each reverse check since then found no gap in 168 hours. So the
window delayed 34 minutes of data and lost none. The bridge is the only client that writes to
the database. [Bridge log](bridge-full.log)

The same read-only errors came from 02:43:37 to 03:04:32 on December 18, in the second fault.

### Option for the database

Patroni 4.0.4 in `ghcr.io/zalando/spilo-17:4.0-p2` and the operator CRD support
`spec.patroni.failsafe_mode`. The live value is `false`. With failsafe mode, a leader that
cannot update its lock stays primary when it can reach every member of the cluster through the
Patroni REST API. `thingsboard-timescaledb` has one instance, so the primary would stay
writable during an etcd fault. The East and Pacific copies are separate standby clusters, not
members. Patroni applies the setting from its dynamic configuration without a restart. We need
our approval for this database change. We approved it, and it went live at 04:23 without a
restart: [rollout](../timescaledb-failsafe-1219/README.md).

### Our share of etcd objects

At 04:15 `ihv-cenic` held 1,504 Jobs (57.5 MB of JSON), 1,330 Pods, 2,430 events and 364
ReplicaSets. On December 17 it held 1,130 Jobs (27.4 MB). Dagster made 1,011 of the Jobs: about
400 step Jobs for each of the sorted report runs at 15:00 on December 18 and 03:00 on
December 19. Each Dagster Job keeps a TTL of one day. 428 Jobs have a TTL of seven days, and
101 of them are suspended holds from October to December. `nrp-thingsboard` held 41 Jobs. The
etcd store is cluster-wide, so our share is small, and the
[option of a shorter Dagster TTL](../etcd-space-1217/README.md#option-not-taken) stays as it
is. [Counts](objects.txt)

## Saved and deleted

`map-dagster-run-pod-health-29960810` (UID `81017f81-096d-4cfa-894a-b3c5ea2741f3`) started at
02:50:06 on `k8s-haosu-11.sdsc.optiputer.net`. At 02:51:16 the Pod pulled the `ihv-operations`
image on a node that NRP had just upgraded, and the Job passed its 300-second deadline. The
next runs passed, the last at 04:00:13. The Pod was gone at the audit. We saved the Job yaml in
[failed/](failed/objects.txt) and deleted the Job at 04:10:26.

## Left in place

- The completed Jobs `bridge-probe-1218a-0` to `-5` in `nrp-thingsboard` belong to the
  [node review](../node-review-1218/README.md) of December 18.
- Pod `map-sensor-ingestion-7dc59c9677-6ksfn` in `ihv-cenic` is `Completed`. Its container
  exited at 11:58:06 on December 18, and the Deployment has 2 of 2 ready.

## Recheck at 07:05

One alert fired: `KubeJobFailed` for `ihv-chirpstack-archive-deadman-29960936` (04:56). The Mac
Studio watchdog failed `container-restarts` once, at 04:55:57, because the container
`chirpstack-local-replay` was replaced. Another session built a new
`ihv/chirpstack-local-archive:untried-first-20261214` image at 04:54:55 and recreated the
container at 04:55:10, in the rollout that commit `e26f99ea3` records. The new container was
healthy, and its first batches delivered 9 of 9 rows with a ThingsBoard read-back. The next
watchdog runs passed. We saved the Job, Pod and log in [deadman-0456](deadman-0456/objects.txt)
with the Mac log lines, and deleted the Job at 07:04:21. `failsafe_mode` was still `true`.

## Recheck at 11:05

Four alerts fired at 11:05 on December 19. All times are UTC.

| Alert                                                              | Cause                               |
| ------------------------------------------------------------------ | ----------------------------------- |
| `IHVMacWatchdogCheckFailing` `media-holds` (critical)              | A false new batch, see below        |
| `IHVCronJobRunFailed` `ihv-chirpstack-archive-deadman`             | The dead-man reads the same failure |
| `KubeJobFailed` `ihv-prometheus-alert-email-29961235`              | Container start failed on one node  |
| `KubeContainerWaiting` `ihv-prometheus-alert-email-29961235-khnvr` | The same Pod                        |

### Media holds at 09:43

At 09:43:14 the Mac Studio watchdog could not list `/Volumes/ihv-cenic-nvme/IHV-UPLOAD-HOLD`.
The listing stopped with `Interrupted system call`. The check then wrote its first-seen state
from the 11 files that it could list, and it dropped the 12 files of the failed folder. At
09:44:18 the listing worked, so the check reported those 12 files as a new batch. It fails for
six hours, until 15:44:18. [Watchdog changes](mac-watchdog-changes.txt)

The 12 files are the Nextcloud chunk pieces that we held in `chunks/20261215T070137Z/` and
`chunks/20261215T172120Z/` on December 15.
[Hold record](../../storage/no-media-loss-1214/chunks/README.md) Their change times are 07:02
and 17:21 on December 15, and no file moved on December 19.
[Listing](recheck-1105/hold-stat.txt) No media moved or went missing.

The dead-man reads the Mac Studio heartbeat, so it failed every minute from 09:44. It sent one
failure alert and suppressed the rest. Its `failedJobsHistoryLimit` of 3 removed the older
failed Jobs. [Dead-man log](recheck-1105/deadman-29961302.log)

The fix keeps the first-seen times of a folder that a run cannot list, and it lists an
interrupted folder one more time. The Mac Studio install needs our approval. The current alert
ends at 15:44:18 without a change on the Mac.

### Alert email Job

`ihv-prometheus-alert-email-29961235` (UID `5e8bce22-8e82-4dfb-89ea-e73b331b0cde`) started at
09:55 on `chi-dgx-node04.csuchico.edu`. Its init container did not start, because runc could
not mount the service account token: `openat2 ... resource temporarily unavailable`. The Job
failed with `BackoffLimitExceeded`. The run at 11:02 passed on another node. We saved the Job
and Pod yaml in [recheck-1105](recheck-1105/) and deleted the Job at 11:08:23.

## Recheck at 15:50

The false `media-holds` batch ended on time. The watchdog run at 15:49:56 was healthy, and
`media-holds` reported "no new held files; 23 held in total". The dead-man failed until the
15:44 run and passed from 15:45. Its failed-Job limit had kept the last three failed Jobs,
`ihv-chirpstack-archive-deadman-29961582` to `-29961584`. We saved their Job and Pod yaml and
logs in [deadman-1544](deadman-1544/objects.txt), with their UIDs, and deleted the Jobs at
15:50:27.

## Mac install at 22:11

We approved the Mac Studio install of the `media-holds` fix at 22:10 UTC. A checksum dry run of
the deploy sync found one changed file, `storage/scripts/mac_watchdog/media_folder_checks.py`.
`storage/macos/deploy_mac_watchdog.sh` ran with our SSH identity `~/.ssh/id_ed25519` and exited
0 at 22:11:51. The environment file kept its 31 keys and the same value digests. The Mac copy
of the changed file now has the hash of our checkout, `af17899c54ca`. The preflight at 22:11:39
and the scheduled run at 22:12:58 passed all 27 checks, and `media-holds` reported "no new held
files; 23 held in total". [Install](mac-install-1219/)

## Recheck at 23:00

[health.sh](recheck-2300/health.sh) repeats the 04:10 checks. All files are in
[recheck-2300](recheck-2300/).

- At 23:00 one alert fired, `IHVCronJobRunNearDeadline` on `ihv-chirpstack-archive-deadman`.
  Nine were pending: the kept memory alert of `map-postgis-west-recovery-20261002-3`, two
  `KubeJobFailed`, and six start alerts on Pods that were still pulling their images.
  [Alerts](recheck-2300/firing.out)
- Three Jobs failed at their deadlines: `cvat-import-worker-autoscaler-29962005` and
  `ihv-chirpstack-archive-deadman-29962005` from 22:45, and
  `ihv-chirpstack-archive-deadman-29962016` from 22:56. All three ran on
  `patternlab.calit2.optiputer.net`. Each Pod pulled the failure runtime image `9d9ef59e`,
  which the 22:11 rollout introduced, and each pull stopped at the deadline with
  `rpc error: code = Canceled`. [Events](recheck-2300/stuck-events.tsv)
  [Jobs](recheck-2300/failed-summary.txt)
- The image is 17 MiB, and the node was Ready with the image not cached. At 23:05 pinned probes
  of the dead-man and the autoscaler on that node failed the same pull after 10 minutes. The
  failure repeats, because each deadline stops the pull before the node caches the image.
  [Probes](recheck-2300/probes/)
- We saved the three failed Jobs and deleted them at 23:05:12. Runs on other nodes passed from
  23:02. [Delete](recheck-2300/failed-delete.log)
- We added `patternlab` to the `archive-deadman` and `cvat-autoscaler` profiles and moved its
  review from January 2 to December 26. `make cluster-nodes-sync` changed only the two dead-man
  manifests and the autoscaler manifest. At 23:19:02 we patched the hostname lists of the three
  live CronJobs. A second dry run found no difference, and at 23:19:48 we published the
  registry to both namespaces. [Patch](recheck-2300/live-hold-patch/)
  [Registry script](recheck-2300/update_registry.py) [Publish](recheck-2300/publish.log)
- Every Deployment was ready. `thingsboard-timescaledb` reports 0 updated replicas, as at
  04:27, because `failsafe_mode` changed only its StatefulSet template.
  [failsafe record](../timescaledb-failsafe-1219/README.md)
- `cvat-backend-worker-export-c64fd4b8d-vzw4t` restarted once at 19:41:44 on
  `fiona8-1.calit2.uci.edu` with exit 255 and reason `Unknown`, which a container runtime
  restart gives. It ran again with no other restart. [Pods](recheck-2300/unhealthy.txt)
- Each of the 54 active CronJobs had a success after its last scheduled run, except
  `ihv-reference-ingest-nightly`, as on December 18. [CronJobs](recheck-2300/cronjobs.tsv)
- Kafka had no under-replicated and no under-min-ISR partition, and the follower lag was 0.
  [Kafka](recheck-2300/kafka.txt)
- Each running database cluster was healthy, and the hibernated mirrors stayed hibernated.
  [Databases](recheck-2300/databases.txt)
- Both ChirpStack archive watchdogs were healthy at 23:02.
  [Watchdogs](recheck-2300/watchdogs.txt)
- The public hosts answered as at 04:10, and `/splats/` answered 200.
  [Endpoints](recheck-2300/endpoints.txt)

## Recheck at 04:26 on December 20

[health.sh](recheck-0426/health.sh) repeats the 04:10 checks. All files are in
[recheck-0426](recheck-0426/).

- Six `KubeJobFailed` alerts fired, and none was pending. [Alerts](recheck-0426/firing.out)
- Six Jobs failed at their deadlines between 23:31 and 02:19. Their Pods were gone, so we read
  the nodes from `kube_pod_info` and copied the six failure bundles from
  `s3://ihv-cenic/_logs/job/`. [Nodes](recheck-0426/failed-nodes.txt)
  [Bundles](recheck-0426/bundles/) [Events](recheck-0426/bundle-events.txt)
- `ihv-alert-audit-backup-east-29962051` ran on `service-01.nrp.mghpcc.org` at 23:31. The
  sandbox failed to start 45 times with the runc fault of December 15, until the 15-minute
  deadline. In 8 hours the node also logged 229 image pull errors.
  [Pull timings](recheck-0426/pull-and-jobs.txt)
- At 00:19 the autoscaler, the backup dead-man, and the email bridge all ran on
  `k8s-haosu-07.sdsc.optiputer.net`. Each pull of failure runtime image `9d9ef59e` took 5 to 16
  seconds but waited 7 to 10 minutes in the kubelet pull queue, so all three missed their
  deadlines. Its 90th percentile pull time was 656 to 700 seconds from 23:00 to 00:00, so slow
  pulls ahead of ours held the queue. Its only `disk-pressure` taint in 24 hours was from 06:26
  to 06:30 on December 19, too early to explain the wait.
  [Taints](recheck-0426/taint-times.txt) [Node state](recheck-0426/node-state.txt)
- At 01:04 the email bridge ran on `k8s-haosu-23.sdsc.optiputer.net`. Both images were already
  on the node, but the main container started only at 01:09. At 01:13 the node was not Ready
  for one minute, and it had a `disk-pressure` taint from 01:15 to 01:19. The kubelet could not
  stop the container.
- At 02:14 the autoscaler ran on `suncave-1`. The pull ran for 5 minutes 20 seconds until the
  deadline cancelled it. Its 90th percentile pull time was 432 seconds from 02:00 to 02:30.
- After these failures our Pods passed on the same nodes: 46 on `k8s-haosu-07`, 75 on
  `k8s-haosu-23`, and 27 on `suncave-1`. No Pod of ours ran on `service-01` after 23:47.
  [Counts](recheck-0426/node-successes.txt)
- We deleted the six failed Jobs at 04:33:35. [Delete](recheck-0426/failed-delete.log)
- At 04:33 pinned copies passed on all three nodes. The autoscaler started in 4 seconds on
  `suncave-1`, the backup dead-man in 1 second on `k8s-haosu-07`, and the email bridge in 3
  seconds on `k8s-haosu-23`. All exited 0, and no source CronJob stalled. The three stalls did
  not repeat, so we added no hold. We saved the copies and deleted them at 04:36.
  [Probes](recheck-0426/probes/)
- `service-01` keeps its open item, which waits for our approval.
- Every Deployment was ready. `thingsboard-timescaledb` still reports 0 updated replicas
  because of `failsafe_mode`. No Pod restarted after 23:00. [Pods](recheck-0426/unhealthy.txt)
- Each of the 54 active CronJobs had a success after its last scheduled run, except
  `ihv-reference-ingest-nightly` and `map-dagster-artifacts-east`, whose 04:13 run was still
  running. The December 19 run took 24 minutes. [CronJobs](recheck-0426/cronjobs.tsv)
- Kafka had no under-replicated and no under-min-ISR partition, and the follower lag was 0.
  [Kafka](recheck-0426/kafka.txt)
- Each running database cluster was healthy, and the hibernated mirrors stayed hibernated.
  [Databases](recheck-0426/databases.txt)
- Both ChirpStack archive watchdogs were healthy at 04:27.
  [Watchdogs](recheck-0426/watchdogs.txt)
- The public hosts answered as at 23:00, and `/splats/` answered 200.
  [Endpoints](recheck-0426/endpoints.txt)
- At 04:38:16 no alert of ours fired and none was pending.
  [Alerts after](recheck-0426/firing-after.out)

## Email bridge stall at 07:23 on December 20

The email bridge run `ihv-prometheus-alert-email-29962523` started at 07:23:00 UTC on
`k8s-haosu-09.sdsc.optiputer.net`. Its init container ran from 07:23:29 to 07:28:17, and the
bridge container logged `reconciled 1 firing IHV alert series` at 07:28:24. The Job reached its
360 s deadline, and at 07:29:30 the Job controller deleted the Pod. The kubelet could not stop
the container: `FailedKillPod` with `context deadline exceeded` at 07:33:47 and 07:39:13. The
Pod stayed `Terminating`, the Job stayed `FailureTarget`, and the CronJob's `Forbid` policy
started no run after 07:23. The node was Ready, with a short `TaintManagerEviction` cancel at
07:35:21.

We saved the Pod, Job, events, and the one log line in [email-stuck-0723/](email-stuck-0723/).
The bridge had finished its work, so at 07:40:13 we force-deleted the Pod (UID `0a6c211d`). The
Job became `Failed`, and the 07:41 run passed in 11 s on `nautilus-it-cpu03.fullerton.edu`.

A Pod deadline does not cover this case, because the kubelet that enforces it is the part that
stalled. `IHVPrometheusAlertEmailStale` and `IHVCronJobLastSuccessStale` still catch a CronJob
that such a Pod blocks.

## Archive run on patternlab at 14:15 on December 21

The failed-Job archive Pod `ihv-failed-job-archive-29964375-c85zx` (UID
`a3625cb2-043b-47bc-a81d-b9bd47104f01`) ran on `patternlab.calit2.optiputer.net`. It ran from
14:15:05 to 14:16:59 UTC ([final YAML](archive-29964375-pod-final.yaml),
[log](archive-29964375.log)). The failure runtime image was already on the node, so this run
did not test a pull. The Pod archived 5 of 6 failed ChirpStack dead-man Jobs. One archive call
ended with "timed out", so the Pod stopped with exit code 1. The dead-man CronJob runs each
minute and keeps 3 failed Jobs. So that Job was gone before the next archive run. The run at
14:55 passed on `fiona-dtn-1.calit2.uci.edu`. We add this run to the node recheck of
December 26.

## Free-space check at 17:00 on December 21

`IHVCronJobRunFailed` fired for `ihv-cephfs-free-space-health`. Its run
`ihv-cephfs-free-space-health-29964540` reached the 300 s Job deadline at 17:05:39 UTC. The Job
controller deleted the Pod, so we read the failed-Job bundle with the Pod
`free-space-archive-read-1221` (UID `5a378e99-b449-4dd8-84ea-30dc2ea8aa80`,
[spec](free-space-archive-read-pod.yaml), [final YAML](free-space-archive-read-pod-final.yaml),
[log](free-space-archive-read.log)). The log cuts `events.json` at 20,000 bytes, but the events
of the Pod are complete.

- The Pod ran on `pas.port.net.internet2.edu`. Both CephFS volumes attached at 17:00:42.
- The CSI mount of both volumes failed with `DeadlineExceeded` at 17:04:09 and with `Aborted`
  (an operation already exists) at 17:04:41.
- The mounts then passed. The container started at 17:05:32, and the Job deadline stopped it 7
  s later. The 240 s Pod deadline did not stop it first, because the Pod waited in the volume
  mount.
- No Job exists for 16:00, so the controller did not start that run. The 15:00 run passed on
  `nautilus-it-cpu17.fullerton.edu`.

The 18:00 run passed in 36 s on `pas.losa2.net.internet2.edu`. One slow mount on one node does
not make a registry record. We note the node for the December 26 recheck.

## Node review drift step on December 21

`IHVCronJobRunFailed` fired for `ihv-cluster-node-review` in `nrp-thingsboard`. The weekly run
`ihv-cluster-node-review-29964480` ran on `nautilus-it-cpu06.fullerton.edu` at 16:13 UTC. We
saved its logs and final YAML in [node-review-1221/](../node-review-1221/).

- The `review` container exited 0 with no review due and no process due.
- The `drift` container exited 1: `ValueError: No read-only API path for kind postgresql`.
- `k8s/nodes/live_drift.py` gained the `postgresql` path in commit `88db1db3e` on December 19,
  with the Zalando consumers in the registry. The CronJob and the repo both pin
  `ihv-operations@sha256:a435acfe`, which commit `d795c7364` pinned from the December 18 build
  of `312cda6d8`. That build does not hold the path.
- The live CronJob matches the repo file (`kubectl diff` is empty).

The fix is a new `ihv-operations` build, a pin in `k8s/monitoring/cluster-node-review.yaml`, an
apply of that file only, and one Job from the CronJob.

The build of `c2ce0a071` published `ihv-operations@sha256:4eec6380` at 18:10 UTC (CI job
212645). `python3 -m dev.tools.image_pins update` moved the one reference in
`k8s/monitoring/cluster-node-review.yaml`, and `kubectl diff` showed only the two container
images. We applied that file alone. The Job `ihv-cluster-node-review-manual-1221` (UID
`6ad5ad00-3f89-49ea-9e4b-55260c5e1452`) from the CronJob ran on `pas.reno.net.internet2.edu`
([final YAML](../node-review-1221/manual-pod-final.yaml),
[drift log](../node-review-1221/manual-drift.log)).

- The `review` container exited 0 again.
- The `drift` container read all 59 consumers: 25 drift, 0 stricter, 0 absent, 0 unreadable,
  and 12 unchecked. It exited 1 because of the drift.
- The 25 entries cover 19 objects, and each lacks `service-01.nrp.mghpcc.org`: `hub`, `proxy`,
  the Dagster webserver and daemon and their instance ConfigMap, `map-sensor-ingestion`,
  `map-frontend`, `map-field-capture-api`, `map-better-auth`, `cvat-backend-server`,
  `cvat-clickhouse-shard0`, `ihv-purpleair-sync`, `ihv-alert-audit`, `influxdb-standby`,
  `thingsboard-native-valkey-v3`, `thingsboard-native-rule-engine`, and the clusters
  `cvat-postgres18-pacific`, `map-postgis-west-recovery-20261002`, and
  `ihv-alert-audit-postgres`. Some appear once for each profile.
- The two CNPG clusters in the `monitoring` profile still exclude the five hosts that the
  December 18 review released.

On December 20 we let these lists go live at each workload's next normal restart. The alert
rule fires while the last failed run is newer than the last success, so it stays until a review
finds no drift.

## Control-plane faults from 15:50 to 17:01 on December 21

At 19:07 UTC `KubeJobFailed` listed six more failed Jobs. Later runs of each CronJob passed, so
no `IHVCronJobRunFailed` alert fired for them.

| Job                                      | Node                              | Cause in the Pod status or log                              |
| ---------------------------------------- | --------------------------------- | ----------------------------------------------------------- |
| `cvat-import-worker-autoscaler-29964470` | `suncave-8`                       | exit 0 at 15:50:24, `DeadlineExceeded` at 240 s             |
| `ihv-failed-job-archive-29964470`        | `suncave-5`                       | exit 0 at 15:50:32, `DeadlineExceeded` at 840 s             |
| `ihv-prometheus-alert-email-29964490`    | `rci-nrp-cpu-03.sdsu.edu`         | alert-state PATCH: `etcdserver: request timed out`          |
| `ihv-failed-job-archive-29964525`        | `fiona-dtn-1.calit2.uci.edu`      | 1 of 6 archive calls: `The read operation timed out`        |
| `ihv-failed-job-archive-29964540`        | `nautilus-it-cpu06.fullerton.edu` | 3 of 6 archive calls: read time-outs and a connection reset |
| `ihv-prometheus-alert-email-29964541`    | `nautilus-it-cpu07.fullerton.edu` | `Connection refused`                                        |

In the first two rows the container exited 0 within 20 s, but the kubelet marked the Pod failed
only at its deadline, as on `k8s-haosu-05` on December 20. The other four reached the API
server or a service and got a time-out or refusal in the same hour. These faults are in the
shared control plane, not in our nodes or code, so we add no hold. The archive runs could not
save four ChirpStack dead-man Jobs, which fail each minute for a known reason, so no new
evidence is lost.

## Recheck at 22:45 on December 21

[health.sh](recheck-1221-2245/health.sh) repeats the 04:10 checks. All files are in
[recheck-1221-2245](recheck-1221-2245/). This recheck changed nothing in the cluster.

At 22:45, 17 alerts fired, and 1 of them was critical. Six `KubeJobFailed` alerts on dead-man
Jobs of each minute were pending. [Alerts](recheck-1221-2245/firing.out)

### Alerts with a known cause

- `IHVMacWatchdogCheckFailing` `service-state-backup` (critical), and `IHVCronJobRunFailed` on
  both ChirpStack archive dead-men. The hash check failed the Mac Studio backup at 09:20, and
  both dead-men fail each minute since then. Both watchdogs report
  `failedChecks: ["service-state-backup"]`. [Watchdogs](recheck-1221-2245/watchdogs.txt)
  [Race record](../service-state-backup-race-1221/README.md)
- `IHVCronJobRunFailed` and two `KubeJobFailed` alerts for `ihv-cluster-node-review`: the
  `service-01` drift [above](#node-review-drift-step-on-december-21).
- `KubeJobFailed` for `map-dagster-artifacts-east-29963773`: the 04:13 copy stopped at its
  free-space guard, and a manual copy passed at 10:28.
  [Check](../data-protection-check-1221/README.md)
- Six `KubeJobFailed` alerts for the
  [control-plane faults](#control-plane-faults-from-1550-to-1701-on-december-21).
- `KubeJobFailed` for `trial-aug7-bnorth-edge-1221`: the ODM heading trial stopped in the pixi
  hook with exit 127, and its rerun `-r2` passed.
  [Record](../../map/odm-heading-layer-1221/README.md)

### New alerts

- `KubeJobFailed` for `ihv-failed-job-archive-29964765` (UID
  `8dd333e4-7d66-4a0d-9721-5089b78bd5a2`) at 20:45 on `nautilus-it-gpu08.fullerton.edu`. It
  archived 5 of 6 dead-man Jobs. The S3 call for `ihv-chirpstack-archive-deadman-29964763`
  timed out after 60 s, so the run exited 1.
  [Log](recheck-1221-2245/ihv-failed-job-archive-29964765.log) This is the fourth archive run
  today that one S3 time-out failed: 14:15 on `patternlab`, 16:45 on `fiona-dtn-1`, 17:00 on
  `nautilus-it-cpu06`, and 20:45. `archive_jobs` in
  `k8s/failure_logging/archive_failed_jobs.py` goes on past a failed Job, but it does not retry
  the call. The dead-man keeps 3 failed Jobs, so a Job that one run misses is gone before the
  next run.
- `KubePdbNotEnoughHealthyPods` for `label-studio-postgres-drill-1220-primary`. We hibernated
  the drill at 15:42 on December 20, and its spec keeps `enablePDB: true`. The PDB needs 1
  available Pod, and the hibernated cluster has none. The four other hibernated clusters,
  `cvat-postgres-east`, `cvat-postgres-pacific`, `thingsboard-postgres-pacific`, and
  `thingsboard-postgres-south-east`, set `enablePDB: false` and have no PDB.
  [Drill record](../../yolo/label-studio-pilot-1220/README.md#restore-drill)
- `KubePodNotReady` for the CI build Pod `runner-qbbmo3vsr-project-6066-concurrent-2-gn7zavc1`
  of project 6066. It started at 15:43 on `pas.port.net.internet2.edu`. Its `build` and
  `helper` containers stopped with exit 137 at 16:13:41. The runner manager
  `ihv-image-runner-gitlab-runner` stopped at 16:08:31 with
  `PANIC: Failed to verify the runner` after GitLab rate-limit retries, in the control-plane
  fault hour. It started again at 16:11, and the new manager did not remove the old build Pod.
  [Pod](recheck-1221-2245/runner-qbbmo3vsr-project-6066-concurrent-2-gn7zavc1.yaml)

### Restarts

[Restart times](recheck-1221-2245/restarts.out) come from
`kube_pod_container_status_restarts_total` on replica 0.
[Node history](recheck-1221-2245/node_history.out) comes from `kube_node_status_condition`.

- `cvat-kvrocks-0` restarted 6 times on `ucm-fiona01.ucmerced.edu`: at 15:44 on December 20,
  and at 09:26, 17:35, 17:48, and twice at 18:39 on December 21. The last start failed with
  `StartError`:
  `fork/exec /usr/local/nvidia/toolkit/nvidia-container-runtime: no such file or directory`.
  The node had 61 minutes with Ready `Unknown` in 36 hours, and the last was at 18:38. The
  registry excludes this node in the `core-services` profile, because it lost readiness often.
  The CVAT server uses that list. The kvrocks block of `vision/cvat/k8s/cvat-values.yaml` has
  only the West region rule `*westRequired`, so the registry does not cover it.
  [Pod](recheck-1221-2245/cvat-kvrocks-0.json)
- `thingsboard-native-rule-engine-78884cc94f-njppd` restarted at 20:11:13 on
  `clu-fiona2.ucmerced.edu` with exit 255 and reason `Unknown`. The node had Ready `Unknown`
  from 20:09 to 20:12. Since then the rule engine processes the messages of each minute with 0
  failed.
- `cvat-backend-worker-chunks-7ddcb64cbb-5lpqk` got SIGTERM at 12:55:06 and exited 0. Its
  events have expired, so the cause is not known.
- `ihv-image-runner-gitlab-runner` restarted at 16:11, as above.

### Other checks

- Every Deployment and StatefulSet was ready. `thingsboard-timescaledb` now has 1 updated
  replica, and its Pod started at 06:49 on December 20. [Pods](recheck-1221-2245/unhealthy.txt)
- Each of the 54 active CronJobs had a success after its last scheduled run, except the two
  ChirpStack dead-men (last success at 09:20), `ihv-cluster-node-review`, and
  `ihv-reference-ingest-nightly`, as on December 18. The other rows in the list were runs of
  22:45 that had not ended. [CronJobs](recheck-1221-2245/cronjobs.tsv)
- Kafka had no under-replicated and no under-min-ISR partition, and the follower lag was 0.
  [Kafka](recheck-1221-2245/kafka.txt)
- Each running database cluster was healthy, and the hibernated clusters stayed hibernated.
  [Databases](recheck-1221-2245/databases.txt)
- The public hosts answered as at 04:26 on December 20, and `/splats/` answered 200.
  [Endpoints](recheck-1221-2245/endpoints.txt)
- The trial Pods `trial-aug7-bnorth-heading-1221-prior-dense` and `-start-dense` each request
  32 CPU and 320 GiB. At 22:50 no node of 541 could hold them. They belong to the ODM heading
  trial.
- We saved the Job and Pod YAML and logs of each failed Job in
  [failed/](recheck-1221-2245/failed/).

## Recheck at 16:25 on December 22

[health.sh](recheck-1222-1625/health.sh) repeats the checks of 22:45 on December 21. All files
are in [recheck-1222-1625](recheck-1222-1625/). This recheck changed nothing in the cluster.

At 16:25, 30 alerts fired in our namespaces, and none of them was critical. 12 alerts were
pending, and no `IHV*` alert fired in another namespace. [Alerts](recheck-1222-1625/firing.out)

### Known causes on December 22

- Eight `KubeJobFailed` alerts for Jobs on `nautilus-it-gpu05.fullerton.edu` and
  `nautilus-it-gpu06.fullerton.edu`, where TLS to NRP S3 times out: the CVAT TLS checks of
  06:45 (gpu06) and 12:45 (gpu05), the map TLS check of 12:30 (gpu05), and the five WAL-G
  checks of 09:56 (gpu05).
  [TLS record](../data-protection-check-1222/README.md#tls-from-fullerton-gpu-05) The
  `walg-archive` profile holds both nodes since 11:16. The `monitoring`, `core-services`, and
  `map-tls-health` profiles hold them since 15:28, and the live CVAT TLS CronJob excludes both.
  The retention trial `thingsboard-timescaledb-walg-retention-qual4-0706` also ran on gpu06,
  and its Pod keeps `KubeContainerWaiting` firing.
  [WAL-G record](../walg-archiver-1222/README.md#a-node-that-cannot-reach-nrp-s3)
- `ihv-alert-audit-backup-west-29965211` and `ihv-prometheus-alert-email-29965213` at 04:11 and
  04:13: the planned restart of the alert-audit database refused connections. The email bridge
  stopped with `alert delivery audit failed after 2 attempts`, and `Connection refused`.
  [Restart](../data-protection-check-1222/README.md#alert-audit-backup-west)
- Six ChirpStack archive dead-man Jobs of 09:31 to 09:33. These were the last failures before
  the Mac Studio backup passed. Both dead-men pass since 09:36, and at 16:23 both watchdogs
  were healthy with no failed check. [Watchdogs](recheck-1222-1625/watchdogs.txt)
- `thingsboard-timescaledb-walg-backup-initial-1222` (its node failed) and
  `thingsboard-timescaledb-walg-check-29965106` (no base backup yet), from the WAL-G start.
  [WAL-G record](../walg-archiver-1222/README.md#production)
- `ihv-cluster-node-review-manual-1221`: the `service-01` drift
  [above](#node-review-drift-step-on-december-21).
- Three ODM trial Jobs. `trial-aug7-bnorth-edge-1221` is as on December 21.
  `trial-h2-0829-006-pose-1221` and `-s05w` exited 90, because their pose gate failed.
  [Pose trials](../../map/catalog-pose-trial-1221/README.md)

### WAL-G receiver stream time-outs

The receivers of Map PostGIS West and ThingsBoard native lose their replication stream again
and again. Since 05:11 the Map PostGIS West receiver restarted 14 times in four ReplicaSets,
and 6 of them were after 12:27. The ThingsBoard native receiver restarted at 05:27, 07:07, and
15:43. The four other receivers did not restart. [Restarts](recheck-1222-1625/since-last.out)

Each time the primary logs `terminating walsender process due to replication timeout` for the
`wal-g` connection, and the receiver logs `receive message failed: unexpected EOF`. The
container exits 1, starts again, and resumes from its slot. The slot keeps the WAL on the
primary, so no WAL is lost. Each check had a success after its last scheduled run.
[Receiver log](recheck-1222-1625/walg-receiver-map-previous.log)

Both clusters use the CloudNativePG default `wal_sender_timeout` of 5 s, so the stream ends
when the receiver sends no reply for 5 s. On Map PostGIS West the time-outs came at 12:26:27,
13:06:27, 14:11:27, 15:31:27, 16:01:27, and 16:11:29, near the 5-minute `archive_timeout`
segment switches.

CPU throttling does not explain the restarts. Each receiver used 0.002 to 0.003 cores on
average. The Map PostGIS West receiver had the smallest throttled fraction (19.9%), and the
CVAT receiver had the largest (54.2%) with no restart.
[CPU](recheck-1222-1625/receiver-cpu.out) The two receivers that restart serve the two
databases with the most WAL. So a stall of more than 5 s while the receiver writes a full
segment to S3 is the likely cause, but we did not prove it.

Two fixes can stop the restarts. A longer `wal_sender_timeout` for the WAL-G connection only
does not change the standby connections. It needs a check that WAL-G 3.0.10 sends `PGOPTIONS`
in its startup message. A cluster setting is a reload, but it also delays the detection of a
lost standby.

### Archive retry at 00:55

`ihv-failed-job-archive-29965015` ran on `suncave-5`. It archived 9 of 10 failed Jobs. The S3
call for `ihv-chirpstack-archive-backup-deadman-29965014` timed out at 00:55:21, and its one
more attempt timed out at 00:55:40, so the run exited 1. This is the only failed archive run
since the retry rollout at 23:34 on December 21. On December 21 one time-out failed four runs.
[Log](recheck-1222-1625/failed/ihv-cenic--ihv-failed-job-archive-29965015-q8rxj.log)

### Email bridge on `k8s-haosu-09` at 08:45

`ihv-prometheus-alert-email-29965485` started at 08:45 on `k8s-haosu-09.sdsc.optiputer.net`.
The bridge container waited in `PodInitializing` from 08:46 to 08:52, and the Job reached its
360 s deadline at 08:51. The init container only copies the runtime scripts. This is the second
start stall of the bridge on this node, after 07:23 on December 20
([above](#email-bridge-stall-at-0723-on-december-20)). In 7 days the bridge ran 71 times on
this node and failed 3 times. The third failure was the control-plane stall of December 18. On
all 109 nodes it failed 17 of 9,695 runs (0.18%). The `email-bridge` profile does not hold this
node. [Runs by node](recheck-1222-1625/email-nodes.out)

### TimescaleDB West revision

`thingsboard-timescaledb` shows 0 updated replicas. The Zalando operator wrote revision 14 at
02:09:10, when the WAL-G slot patch added `ihv_walg_archive` to the Patroni bootstrap slots in
`SPILO_CONFIGURATION`. That is the only difference from revision 13
([13](recheck-1222-1625/ts-rev-854776dd5f.json),
[14](recheck-1222-1625/ts-rev-5b89c4d4d4.json)). The StatefulSet uses `OnDelete`, and the Pod
has no rolling-update annotation. Patroni reads the bootstrap section only when it makes a new
cluster, and the slot is live. So the Pod stays on revision 13 until its next restart, and that
restart changes nothing.

### Other checks on December 22

- Every Deployment and StatefulSet was ready. [Pods](recheck-1222-1625/unhealthy.txt)
- Each of the 71 active CronJobs had a success after its last scheduled run, except
  `ihv-reference-ingest-nightly`, as on December 18. [CronJobs](recheck-1222-1625/cronjobs.tsv)
- Kafka had no under-replicated and no under-min-ISR partition, and the follower lag was 0.
  [Kafka](recheck-1222-1625/kafka.txt)
- Each running database cluster was healthy, and the four hibernated clusters stayed
  hibernated. [Databases](recheck-1222-1625/databases.txt)
- The public hosts answered with the same codes as at 22:45 on December 21, and `/splats/`
  answered 200. [Endpoints](recheck-1222-1625/endpoints.txt)
- Other restarts since 22:45 on December 21: the Map PostGIS West standby at 04:09, in the
  planned rolling restarts, the WAL-G qualification receivers at 01:19 and 01:35, and the
  container of the ODM publish Job `catalog-pose-publish-h2-006-1221` at 05:49.
- We saved the Job and Pod YAML and logs of each failed Job in
  [failed/](recheck-1222-1625/failed/).
