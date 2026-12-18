# September 28 node-review follow-up

## Scheduled-path evidence

The `ihv-cluster-node-review` CronJob remains enabled at `0 16 * * 1` in `Etc/UTC`. At the
September 28 readback, `lastSuccessfulTime` was September 21 at 16:00:20 UTC. Kubernetes no
longer retains the September 21 Job and Pod, so their logs and termination state cannot be
checked. This status supports a successful scheduled run, but it does not supply the missing
Job-level evidence requested in the earlier investigation.

The CronJob created Job `ihv-cluster-node-review-29843520` at 16:00:09 UTC on September 28. Its
Pod started at 16:00:15 UTC on `node-2-11.sdsc.optiputer.net`. The container exited 1 at
16:00:17 UTC. The Job reached `BackoffLimitExceeded` at 16:00:21 UTC because its backoff limit
is zero. The Pod events show normal scheduling, a cached image, container creation, and
startup. The log reports 44 exclusions due on September 24. All 44 local registry records have
the same deadline. This is the direct cause of the September 28 exit 1. It does not establish
the cause of the September 14 failure, whose Pod and logs were already gone.

The September 28 node readback found 38 of the 44 excluded nodes Ready. Five were Unknown, and
one was NotReady. Ready status alone does not qualify the original workload path. The node
snapshot and per-node condition list are in the same evidence directory. Unknown nodes were
`hcc-chase-shor-c4705.unl.edu`, `k8s-chase-ci-05.calit2.optiputer.net`,
`k8s-haosu-17.sdsc.optiputer.net`, `nautilus02.hsrn.nyu.edu`, and
`hcc-chase-shor-c4709.unl.edu`. `k8s-haosu-23.sdsc.optiputer.net` was NotReady. The two tenant
namespace Pod snapshots found three Running and Ready Pods on excluded nodes, but none
exercised those nodes' listed failure paths. This does not qualify their removal.

The initial local registry had one additional render target,
`ingestion/deploy/dagster/k8s/dagster-run-pod-health.yaml`, compared with the deployed review
ConfigMap. The later ConfigMap deployment aligned the target list and node records.

The September 14 cause remains undetermined. Prometheus retained the Job failure and
overdue-check context, but the Pod, termination state, events, and logs expired before capture.
The successful September 17 manual run and September 21 controller status cannot reconstruct
that failure. Keep the historical item open and capture any later unexplained failure while its
Pod evidence remains available.

## Remaining work

Review the remaining due exclusions. For each one, inspect its incident record and current node
conditions. Check recent workload failures. Run a bounded probe for its original failure path.
Record a retain or remove decision with evidence before changing its review date or profile.
Keep the current workload exclusions while this review is incomplete. If a future node-review
run fails after no records are due, capture its Job, Pod, events, termination state, and logs
before cleanup. Investigate that distinct failure.

The read-only capture is in `/tmp/ihv-sections-1-2-20260928/node-review/`. It includes the
CronJob, Job, Pod, events, timestamped logs, and deployed registry. The scheduled-path check
did not change its Job, Pod, ConfigMap, exclusion, or review date.

## Separate-day Haosu probes

Two disposable Jobs repeated the CVAT autoscaler dependency read on
`k8s-haosu-07.sdsc.optiputer.net` and `k8s-haosu-15.sdsc.optiputer.net`. Each used the deployed
operations image, the existing autoscaler service account and Redis secret reference, and
normal hostname scheduling. The command read queued and active import counts from Redis and
read the Deployment scale subresource. It had no scale-write call. Both Pods started on their
target nodes, reported zero queued imports, zero active imports, and zero replicas, and exited
zero. Both Jobs reached `Complete`. The September 17 checks supply an earlier day for the same
dependency path. The image was cached on both nodes, so these checks do not qualify a fresh
image pull. They also do not resolve Haosu-15's earlier `CPUFailed` metric or prove sustained
recovery. Both exclusions remain pending further review.

The probe manifest, terminal Job and Pod states, events, and timestamped logs are in the same
evidence directory. Both disposable Jobs and their Pods were deleted normally. A final label
query returned no probe objects. No production autoscaler or node exclusion changed.

## Separate-day Map storage probe

A disposable 1 GiB `rook-ceph-block` claim bound and mounted on `gp-engine.usd.edu`. The
maintained PostGIS image pulled and started. The first Pod created a table, wrote
`qualification-20260928` with `POINT(-122 38)`, and checkpointed. PostgreSQL then stopped
cleanly. A fresh Pod on the same node mounted the claim and read back that exact row and
PostGIS 3.6.4. This repeats the September 17 disposable storage check on another day. The first
SQL call raced the image's temporary initialization server and saw a shutdown error; the call
after the final server started passed. That initial error is probe timing evidence, not a
workload failure.

Both Pods and the claim were deleted normally, and a namespace label query found no probe
objects. Tenant RBAC does not permit a cluster-scope PV read, so backend volume deletion was
not independently checked. The probe does not establish production database recovery or
sustained storage health. Keep the Map exclusion while those criteria remain open. The
manifest, Pod and claim snapshots, events, and logs are in the same evidence directory.

## Current-condition retain decisions

A fresh node-list readback at 21:36 UTC found seven due nodes with `Ready=False` or
`Ready=Unknown`. Their normal scheduling path was blocked by node conditions and `NoSchedule`
taints at that readback. The two IHV tenant namespace snapshots found no current Pods on these
nodes. A workload probe cannot qualify the original failure path while a node is unavailable.
The following decisions retain the existing exclusions.

| Node                                   | Ready condition            | Direct condition evidence                                                                 |
| -------------------------------------- | -------------------------- | ----------------------------------------------------------------------------------------- |
| `hcc-chase-shor-c4705.unl.edu`         | Unknown since September 24 | Kubelet stopped posting status; unreachable taints                                        |
| `hcc-nrp-sec-c1109.unl.edu`            | False since September 28   | PLEG unhealthy; not-ready taints                                                          |
| `k8s-chase-ci-05.calit2.optiputer.net` | Unknown since August 29    | Kubelet stopped posting status; unreachable and unschedulable taints                      |
| `k8s-haosu-17.sdsc.optiputer.net`      | Unknown since July 30      | Kubelet stopped posting status; issue, remediation, unreachable, and unschedulable taints |
| `k8s-haosu-23.sdsc.optiputer.net`      | False since July 16        | Container runtime down; issue, not-ready, and unschedulable taints                        |
| `nautilus02.hsrn.nyu.edu`              | Unknown since September 2  | Kubelet stopped posting status; remediation, unreachable, and unschedulable taints        |
| `hcc-chase-shor-c4709.unl.edu`         | Unknown since September 24 | Kubelet stopped posting status; unreachable taints                                        |

Before deployment, `hcc-nrp-sec-c1109.unl.edu` recovered `Ready=True` at 21:39:46 UTC and its
not-ready taints cleared. Its earlier PLEG failure is still evidence for retention, but its
normal monitoring, CVAT autoscaler, and PurpleAir paths need fresh qualification. Its next
review is October 1; the other six unavailable nodes are due October 5. The first ConfigMap
apply raced this recovery and briefly carried the earlier condition wording. The corrected
record supersedes it without changing any profile membership.

Each node still needs a normal-scheduling workload check for its original failure path after
Ready recovery. The other 37 due exclusions remain due; this review does not clear the
scheduled checker or its alert. The bounded source is
`/tmp/ihv-sections-1-2-20260928/node-review/condition-blocked-20260928.json`, derived from the
full node-list and tenant Pod snapshots in that directory. The pre-deployment node readback is
saved beside it.

## Recovered-node startup probe

A disposable Pod using the node-review CronJob's pinned Python image and read-only ConfigMap
targeted `hcc-nrp-sec-c1109.unl.edu` through normal scheduling, without a taint toleration or
API token. It requested 1 CPU and 2 GiB and used `imagePullPolicy: Always`. The scheduler
assigned it at 21:42:42 UTC. Through a 180-second observation, the Pod remained `Pending` with
no `startTime` or container status. Its only event was `Scheduled`; there was no image-pull or
container-start result. The node reverted to `Ready=False` at 21:44:43 UTC with
`PLEG is not healthy` and acquired not-ready taints. This is a fresh startup failure on the
original monitoring path, although the precise kubelet step that stalled is unknown.

The Pod, event, node, and describe outputs are in the evidence directory. Normal Pod deletion
remained pending while the node was unhealthy. After evidence capture, the disposable Pod was
force-removed from the API. Its command only read the ConfigMap and printed a count if it
started; no container status was ever reported. A final label query found no probe object.
Force removal does not independently prove that no process remains on an unavailable node. Keep
the node excluded and review it again by October 1, after PLEG health and an actual workload
start can be checked.

## Scheduler-blocked retain decisions

A later node snapshot found five more due nodes `Ready=True` with `NoSchedule` taints. None had
a Pod in either IHV tenant namespace. Five disposable Pods used the node-review image and
ConfigMap, normal hostname scheduling, and no tolerations or API token. Each remained Pending
without a node assignment or container start during the bounded observation. Each had a
`FailedScheduling` event. These are scheduling results, not workload-start results.

| Node                           | Blocking taint at probe                       | Decision                                                                  |
| ------------------------------ | --------------------------------------------- | ------------------------------------------------------------------------- |
| `bak-hpc1.csub.edu`            | `nautilus.io/issue=1731:NoSchedule`           | Retain monitoring exclusion.                                              |
| `bak-hpc2.csub.edu`            | `nautilus.io/issue=1731:NoSchedule`           | Retain monitoring, CSUB storage, and CVAT exclusions.                     |
| `dtn-sp.testbeds.rnp.br`       | `nautilus.io/issue=1739:NoSchedule`           | Retain Dagster run and step exclusions.                                   |
| `ry-gpu-15.sdsc.optiputer.net` | `node.kubernetes.io/disk-pressure:NoSchedule` | Keep due for prompt workload review: the taint cleared before deployment. |
| `ucsd-nrp.cern.ch`             | `nautilus.io/reservation=sense:NoSchedule`    | Retain ML build exclusion.                                                |

The four stable blocking taints remained in the pre-deployment node readback. We reviewed those
nodes on September 28 and set October 5 as the next review date. The `ry-gpu-15` disk-pressure
taint appeared at 21:43:35 UTC and cleared before deployment. The transient scheduling failure
does not qualify its monitoring, Dagster, or CVAT paths; its review stays due. Another
candidate, `hcc-prp-c5038.unl.edu`, had cleared its blocking taints before this probe, so its
review also stays due. We made no removal decision for either node.

We deleted the five probe Pods normally, and a final label query returned no objects. The
manifest, node and tenant Pod snapshots, Pod states, and events are in the node-review evidence
directory. At that point, 33 exclusions remained due. No profile membership, workload
placement, or scheduled checker rule changed.

## Recovered-node workload probes

A later readback found `ry-gpu-15.sdsc.optiputer.net` and `hcc-prp-c5038.unl.edu` Ready with no
blocking taint. The Ry node had cleared `DiskPressure` at 21:52:48 UTC. The Nebraska node had
returned to Ready at 21:38:41 UTC. Neither node had a current Pod in the two IHV tenant
namespaces. Both had failed normal placement checks on September 17, so this was their first
broad workload-path recheck after recovery.

On both nodes, a CVAT autoscaler probe started with the maintained operations image. It used
the existing autoscaler service account and Redis secret reference. Its command read Redis
queue counts and the Deployment scale subresource without changing replicas. Each Job completed
with zero queued imports, zero active imports, and zero replicas. Both used
`imagePullPolicy: Always`; these results do not prove fresh layer downloads or sustained
health.

On Nebraska, the current monitoring image started and imported the deadman module. A Dagster
health probe first failed because its probe manifest omitted the production runtime-script init
container and `PYTHONPATH`. That failure belongs to the probe. A corrected Job used the current
init container, volume, image, and module path. Its init and main container both exited zero on
the target node. These checks prove bounded startup and import, not a full monitoring or
Dagster health sweep. The earlier runtime EOF errors and boot changes still need a separate-day
recheck.

On Ry, the normal 1 CPU monitoring and Dagster service probes and the 500m Dagster health probe
stayed unassigned. The scheduler reported `Insufficient cpu` for their exact-node placement.
The 50m CVAT probe passed, but the other original workload paths did not start. This is a
capacity result during this probe, not a container-runtime diagnosis. Keep Ry excluded while
its CPU availability and post-pressure stability are checked again.

The initial probe manifests, Jobs, Pods, events, and logs are in the same evidence directory.
The corrected Dagster health probe has separate saved Job, Pod, event, and log files. Normal
deletion removed all disposable Jobs and Pods; final label queries returned no objects. Both
node exclusions remain in every original profile. Review them by October 1. The other 31
exclusions remain due.

## Separate-day qualification retain decisions

A later node readback checked the two Haosu nodes and `gp-engine.usd.edu` after the probes
above. All three were Ready with no blocking taint. Haosu-07 had remained Ready since
September 15. Haosu-15 became Ready at 04:36:58 UTC on September 28, but its node condition
still reported `CPUFailed=True` with reason `NVRMRPCSendFailed`. Map had remained Ready since
September 25.

The tenant Pod snapshot showed four succeeded Dagster runs on Haosu-07 and no current IHV Pod
on Haosu-15. It showed three failed ODM trial Pods on Map. Two July 27 trials stopped before
transfer because of a shell argument limit and a local-space guard. The February 8 trial
completed its uploader after recording an invalid RGB process result. Those Pods do not test
the production PostGIS claim. The
[July 27 trial record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md)
and
[February 8 record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md)
retain their own failure analysis.

The September 17 and September 28 CVAT read-only probes passed on both Haosu nodes. The later
image was cached, and neither probe proves sustained recovery from the earlier deadline
failures. Retain Haosu-07 through an October 5 review. Retain Haosu-15 for node-side review by
October 1 because `CPUFailed=True` persists despite its Ready condition. The Map disposable
PostGIS block-volume checks passed on both days, including a fresh-Pod read after a write and
checkpoint. Production database recovery and the original node incident remain unverified.
Retain Map through an October 5 review. The other 28 exclusions remain due. No workload
exclusion or scheduled checker rule changed.

## Tusk and Great Plains workload checks

`tusk-ps.sox.net` was Ready with no taint at the later readback. It had been Ready since
September 22. A disposable Job used the current Dagster health image, production init
container, normal hostname scheduling, and the `map-dagster` service account. It ran the full
health script directly without the failure-notification wrapper. Both containers exited zero on
Tusk. The script completed its Kubernetes API reads and found zero active Dagster run Pods. The
original September 10 PodInitializing failure remains unexplained, and this run did not check
an active launcher Pod. Retain the Dagster health exclusion and review it by October 1.

`gpn-cisco2-nautilus.greatplains.net` was Ready without a taint or active node-failure
condition. Its Ready condition has remained true since July 17. One unrelated IHV verification
Pod had succeeded there on September 25. Three bounded probes then started on that node:

- The maintained CVAT autoscaler image read Redis queue counts and the Deployment scale
  subresource. Its Job and Pod completed with zero queued imports, zero active imports, and
  zero replicas. A 60-second observation timed out before the controller set `Complete`; the
  saved terminal Job and Pod show success.
- The current Dagster health init and full script completed. The script checked one active
  Dagster run Pod and found no launcher health issue.
- The first monitoring probe imported the deadman module but received HTTP 401 because the
  probe omitted the production bearer token. A corrected probe used only the maintained token
  Secret and the module's read-only heartbeat fetch. It returned a JSON object and exited zero.
  Neither probe sent an alert or changed deadman state.

The September 17 workload probe on Great Plains covered monitoring. The CVAT and Dagster health
paths have only this September 28 workload check. Keep all three exclusions until those paths
pass again on a separate day. Review the node by October 1. The probe manifests, terminal Jobs
and Pods, events, and logs are in the node-review evidence directory. Normal deletion removed
all disposable Jobs and Pods. The other 26 exclusions remain due. No profile membership or
scheduled checker rule changed.

## Northwestern monitoring review

The earlier incident on `starlightdtn108.scidmz.northwestern.edu` reproduced intermittent
internal and external DNS failures, including TCP DNS. A later probe passed on September 17,
but the node had sampled Ready interruptions. The September 28 node readback shows `Ready=True`
continuously since September 17 at 06:13:30 UTC, with no taint or active network failure
condition. The prior incident did not identify the failing network hop or a platform repair.

Three disposable Jobs used normal hostname scheduling and the current monitoring runtime image
with `imagePullPolicy: Always`. The first resolved four alternating internal and external names
80 times through normal Pod DNS. The second repeated 80 lookups with `use-vc` for TCP DNS. Both
completed on Northwestern with zero failures, zero requests over two seconds, and maximum
lookup times of 0.243 and 0.272 seconds. The third imported the maintained archive deadman
module and fetched its authenticated heartbeat; it returned a JSON object and exited zero. It
did not send an alert or change heartbeat state. Terminal Jobs and Pods confirm placement and
exit zero. The probes and logs are in the node-review evidence directory.

These checks repeat the resolver variants on a separate day and exercise a current monitoring
dependency. They do not identify the earlier network fault or prove the path to the specific
CoreDNS endpoint that failed on September 10. The monitoring profile also appears in one map
StatefulSet and four regional database cluster templates. A removal would reconcile those Pod
templates and can restart production databases. Retain the exclusion without changing any
workload template. Review the network path and plan a scoped release by October 1. The other 25
records remain due.

On September 29, two more read-only Jobs queried the historical CoreDNS address
`10.244.182.140` and DNS Service `10.96.0.10` from Northwestern and control node
`nrp-c15.nysernet.org`. Each node made 10 UDP and 10 TCP queries to each address. All 40
queries to the historical endpoint timed out across both nodes. All 40 Service queries passed
across both nodes, with a maximum response time of 0.122 seconds. Both Jobs exited 1 because
the old address did not answer. Their Pods started on the intended nodes; normal deletion
removed the Jobs and Pods. The manifests, logs, and terminal objects are under
`/tmp/ihv-sections-1-2-20260929/starlight-direct-dns/`.

The shared timeout does not show a Northwestern-specific failure. The historical Pod IP may no
longer identify a current CoreDNS endpoint. Tenant access cannot read endpoint objects in
`kube-system`, so this test alone did not qualify a current direct endpoint path.

The tenant-visible Prometheus `kube_pod_info` and ready metrics then identified 16 current,
ready CoreDNS Pods. None used the historical IP. A second pair of Jobs sent three UDP and three
TCP queries to each Pod IP and the DNS Service from Northwestern and the control node. Each
node received 102 valid answers with no failures. The slowest Northwestern response took 0.104
seconds; the slowest control response took 0.122 seconds. The metric responses, Jobs, Pods, and
logs are in the same evidence directory. These bounded reads do not identify the September 10
fault or prove sustained network stability.

A full Job generated from the deployed archive deadman CronJob used its maintained image,
service account, command, and 300-second deadline. We removed Northwestern only from this
probe's exclusion expression and pinned the Pod there. It reported a healthy archive heartbeat
27.2 seconds old and no failed checks. The CronJob controller collected the first completed Job
before its log was saved. A second Job used the same Pod template without an owner reference;
its terminal Job, Pod, and log are in the evidence directory. Both Jobs completed. Normal
deletion removed the second Job and both DNS Jobs.

Release Northwestern only from the `archive-heartbeat` profile and archive deadman schedule.
Keep it in shared `monitoring` so the backup deadman, email bridge, node-review Job, and
database templates stay excluded. Keep the October 1 review for those paths and watch natural
archive deadman placement. The original network cause remains unknown.

Both review axes found no blocker. The deployed archive deadman CronJob and node-review
ConfigMap match the maintained files. The live CronJob is generation 29. A full Job generated
from that deployed template passed on Northwestern without changing its affinity. It reported a
healthy heartbeat 58.8 seconds old and no failed checks. The terminal Job, Pod, and log are in
the same evidence directory. Normal deletion removed the Job and Pod. Natural placement on
Northwestern remains unobserved.

Two more Jobs from the deployed backup deadman and node-review CronJobs completed on
Northwestern on September 29. The backup deadman reported a healthy receipt heartbeat 36.1
seconds old with no failed checks. The node-review Job read the deployed registry and reported
`due: []`. Both terminal Jobs, Pods, and logs are in
`/tmp/ihv-sections-1-2-20260929/starlight-other-monitoring/`; normal deletion removed them.
Notifications were disabled for the backup probe. These are first-day checks for these workload
paths. Keep Northwestern in shared `monitoring` pending separate-day repeats and qualification
of the email bridge and database-template effects.

## Nebraska PurpleAir collector review

The September 10 PurpleAir Pod on `hcc-nrp-pki-c1703.unl.edu` remained in `ContainerCreating`
through its five-minute deadline. A September 17 startup and bounded collector read passed. The
September 28 node snapshot shows `Ready=True` since August 15 with no blocking taint. A
disposable Job used normal hostname scheduling, the currently deployed collector image with
`imagePullPolicy: Always`, and the same Secret reference and resources as the scheduled
CronJob. It ran the maintained `--dry-run` path, which fetches the PurpleAir source but does
not write to ThingsBoard or InfluxDB.

The image pull took 2.179 seconds. The container started at 22:41:14 UTC and exited zero at
22:43:25 UTC. Its credential-free report contained a valid 25-field sample and confirmed zero
writes. A scheduled PurpleAir Pod on `suncave-6` ran from 22:40:16 to 22:40:49 UTC. These
different runs do not isolate the cause of the slower Nebraska dry run. Its 131-second
container duration is below the five-minute deadline.

The maintained PurpleAir manifest points to image digest `7665abc1...` and
`sensors.purpleair.sync`; the deployed CronJob uses image digest `e691864d...` and
`dashboard.purpleair.sync`. A full manifest apply to remove this exclusion would also replace
the working live image and command. Retain the PurpleAir exclusion and reconcile this drift
before changing placement. Review by October 1. The terminal Job, Pod, events, source-only
report, and live-manifest diff are in the node-review evidence directory. Normal deletion
removed the disposable Job and Pod. The other 24 records remain due.

On September 29, a second source-only Job ran on the Nebraska node with the **maintained**
image and command. It completed in 139 seconds and returned a 25-field sample with zero sink
writes. Its terminal Job, Pod, and log are in
`/tmp/ihv-sections-1-2-20260929/purpleair-drift/`. Normal deletion removed the probe. This
checks source access from the maintained image on a separate day. The live CronJob still uses
the older image and command, and a full sink write from the maintained image has not been
checked. Keep the exclusion and the deployed schedule unchanged.

## Great Plains Cisco1 startup review

`gpn-cisco1-nautilus.greatplains.net` was Ready without a blocking taint in the September 28
node list. Its Ready condition changed at 14:50:43 UTC that day. The September 17 monitoring
probe passed, but the CVAT and Dagster health paths lacked a separate-day workload check.

Three disposable Jobs used normal hostname scheduling on Cisco1. They used the current CVAT
autoscaler, Dagster health, and archive deadman images and commands. Each had a 180-second
deadline and `imagePullPolicy: Always`. All three scheduled on Cisco1, then reached
`DeadlineExceeded` before any Job completed. The CVAT image pull took 2m11.844s including
waiting. Its container started after the Job deadline and was stopped. The Dagster init image
pull took 2m36.916s including waiting; its init container also started after the Job deadline.
The monitoring image pull took 3m4.069s including waiting. Its command later logged
`heartbeat-read=True`, but the Job had already failed. These starts and the read do not turn
the failed Jobs into passing workload checks.

The three concurrent image pulls make this a bounded startup result, not a cause finding for
the earlier node incident. A fast, repeatable test of the kubelet pull delay is unavailable
through tenant access. Keep the monitoring, Dagster health, and CVAT exclusions. Recheck the
paths with an image-pull budget that permits the maintained images to start. Review by October
1, 2026. The Pods took several minutes to terminate after the Jobs failed. They all disappeared
without force deletion. The manifests, Job and Pod snapshots, events, and monitoring log are in
the node-review evidence directory. The other 23 records remain due.

The reviewed registry was deployed after both review axes passed. The live ConfigMap matches
the local registry byte for byte with SHA-256
`c45b12e943230a14b0b31db94b1f0a7146ff9dd051ed3cd495d2ce3511b3641f`. The review CronJob and
Prometheus rule were unchanged. No workload profile or render target changed.

## Nebraska Shore and Clemson monitoring checks

`hcc-nrp-shor-c5834.unl.edu` was `Ready=True` since September 21 without a blocking taint at
the September 28 readback. Its September 17 probe could not schedule while the node was
unreachable. No current `nrp-thingsboard` Pod was on the node. A CVAT autoscaler Pod in the
other tenant namespace was Running, but it did not test the monitoring path. A disposable
monitoring Job used normal hostname scheduling, the maintained deadman image and token Secret,
and a read-only authenticated heartbeat request. It completed on Shore with Pod exit zero and
`heartbeat-read=True`. The image pull took 862 ms. This is the first successful monitoring path
check after the node recovered. Retain its exclusion and repeat the path on a separate day
before release. Review by October 1.

`k8s-3090-01.clemson.edu` was `Ready=True` since September 25 without a blocking taint. Its
September 17 monitoring probe passed module import, DNS, a ConfigMap mount, and a sensor API
connection. No current `nrp-thingsboard` Pod was on the node. A CVAT launcher Pod in the other
tenant namespace was Running. The same disposable monitoring Job completed on Clemson with Pod
exit zero and `heartbeat-read=True`; the image pull took 899 ms. The container also logged
`nvidia driver modules are not yet loaded, invoking runc directly`. The monitoring result does
not qualify a GPU path or explain that warning. Removal from the shared monitoring profile
would change one map StatefulSet and four database cluster Pod templates. Keep the exclusion
until the warning is reviewed and a scoped release avoids an unplanned database rollout. Review
by October 5.

Both probe Jobs and Pods were deleted normally. Their manifests, terminal states, events, and
logs are in the node-review evidence directory. These reviews leave 21 records due. Neither
profile membership nor workload placement changed.

The reviewed registry was deployed after both review axes passed. The live ConfigMap matches
the local registry byte for byte with SHA-256
`78d37838a3b40da0c754a68da5f954929f6e9cc958ebc6409eb859e8856b036c`. The review CronJob and
Prometheus rule were unchanged. There are 21 due records in the deployed registry.

## Mizzou monitoring, CVAT, and Dagster health checks

`gpn-fiona-mizzou-7.rnet.missouri.edu` was `Ready=True` after a new transition at 21:52:09 UTC
on September 28. It had no blocking taint or current Pod in either IHV tenant namespace. Its
September 17 monitoring probe passed, but sampled Ready interruptions prevented a sustained
recovery claim.

Three disposable Jobs used normal hostname scheduling and the current monitoring, CVAT
autoscaler, and Dagster health paths. They ran one at a time with a 600-second deadline. The
monitoring image fetched the authenticated archive heartbeat and exited zero. The CVAT image
pull took 43.661 seconds. Its read-only Redis queue and Deployment scale checks reported zero
queued imports, zero active imports, and zero replicas. The Dagster runtime init and full
health script exited zero; the script found no active Dagster run Pods. Each Job and Pod
completed on Mizzou. All disposable Jobs and Pods were deleted normally.

The monitoring path now has checks on two days. The CVAT and Dagster health paths have only one
successful day, and the latest Ready transition was today. The Dagster result did not inspect
an active run Pod. Keep all three exclusions, repeat the new paths, and check node stability by
October 1. The manifests, terminal states, events, and logs are in the node-review evidence
directory. The other 20 records remain due. No profile membership or workload placement
changed.

The reviewed registry was deployed after both review axes passed. The live ConfigMap matches
the local registry byte for byte with SHA-256
`c886cff4df20079d911e66bd1a732b3c4357a0923427fe94f950f3e989645c79`. The review CronJob and
Prometheus rule were unchanged. There are 20 due records in the deployed registry.

## USD monitoring, CVAT, and Dagster health checks

`k8s-3090-01.usd.edu` was `Ready=True` since September 25 without a blocking taint at the
September 28 readback. No current monitoring Pod was on the node. One Dagster verification Pod
had completed there about four days earlier; it was not an active run-path check. The September
17 monitoring probe passed its bounded module, DNS, ConfigMap, and sensor API checks.

Three disposable Jobs then ran one at a time with normal hostname scheduling and 600-second
deadlines. The maintained monitoring image read the authenticated archive heartbeat and exited
zero. The CVAT autoscaler image read Redis queue counts and the Deployment scale subresource;
it reported zero queued imports, zero active imports, and zero replicas. The Dagster runtime
init and full health script both exited zero. That script found no active Dagster run Pod. Each
Job and Pod completed on USD, and normal deletion removed all probes.

The monitoring path has checks on two days. The CVAT and Dagster health paths have only this
September 28 direct check. Keep all three exclusions and repeat those paths on a separate day
before removal. Review by October 1. The manifests, terminal states, events, and logs are in
the node-review evidence directory. The other 19 records remain due. No profile membership or
workload placement changed.

The reviewed registry was deployed after both review axes passed. The live ConfigMap matches
the local registry byte for byte with SHA-256
`837f2186669444562c0253fab20d89b2c490b4243e0179f0b6fee2da829bb775`. The review CronJob and
Prometheus rule were unchanged. There are 19 due records in the deployed registry.

## NYU monitoring and Dagster health checks

`nautilus01.hsrn.nyu.edu` was `Ready=True` since August 31 without a blocking taint at the
September 28 readback. It had no current monitoring Pod. A completed map metadata Pod in the
other tenant namespace did not test the excluded paths. The September 17 monitoring probe had
passed module import, DNS, a ConfigMap mount, and a sensor API connection.

Two disposable Jobs used normal hostname scheduling and the maintained monitoring and Dagster
health paths. The authenticated archive heartbeat read returned a JSON object and exited zero.
The Dagster runtime init and full health script exited zero; the script found no active Dagster
run Pods. Both Jobs and Pods completed on NYU. Normal deletion removed the probes.

Monitoring has checks on two days, but Dagster health has only this September 28 direct check.
The script did not inspect an active run Pod. Keep both exclusions, repeat Dagster health on a
separate day, and qualify the active run path before removal. Review by October 1. The
manifests, terminal states, events, and logs are in the node-review evidence directory. The
other 18 records remain due. No profile membership or workload placement changed.

The reviewed registry was deployed after both review axes passed. The live ConfigMap matches
the local registry byte for byte with SHA-256
`1037d5bd0c78ed24aa47cd43dc500adee10ceec55acec046e01ec4da745c7072`. The review CronJob and
Prometheus rule were unchanged. There are 18 due records in the deployed registry.

## Pitt monitoring and Dagster health image pulls

`pas.pitt.net.internet2.edu` was `Ready=True` since July 30 with no taints at the September 28
readback. The September 17 bounded startup and DNS probe passed, but it did not qualify the
maintained monitoring and Dagster health images. Two sequential Jobs used normal scheduling on
Pitt, each with a 600-second active deadline. The monitoring Job was assigned to Pitt, reached
`ErrImagePull` and `ImagePullBackOff`, and failed with `DeadlineExceeded` at 23:59:08 UTC. Its
workload container did not start.

The Dagster health Job also ran on Pitt. Its runtime init image reached `ErrImagePull` and
`ImagePullBackOff`. The health container stayed in `PodInitializing`. That Job failed with
`DeadlineExceeded` at 00:10:37 UTC on September 29.

The pull error reported `context canceled` while unpacking the images. The same pinned images
completed on other nodes during this review, but these observations do not establish a Pitt
node cause. Both failed Pods terminated after their deadlines. Normal cleanup removed the Jobs.
The probe manifests, Pod states, events, and terminal Job states are in the node-review
evidence directory.

Retain both exclusions. A node-side image startup diagnosis and successful original-path checks
are needed before removal. Review by October 1. The other 17 records remain due. Profile
membership and workload placement are unchanged.

Both review axes passed. We deployed the reviewed registry. The live ConfigMap matches the
local registry byte for byte with SHA-256
`6076ed74d8aad04b33604788352cdb8eb6b5a7099d1adffcf947757e48f235f9`. The deployment left the
review CronJob and Prometheus rule unchanged. The deployed registry has 17 due records.

## Hartford monitoring image startup

`pas.hart2.net.internet2.edu` was `Ready=True` since June 10 with no taints at the September 28
readback. Its September 17 maintained monitoring image stalled during startup. A later
Pod-level read fetched all eight image layers and checked their digests, but that did not test
kubelet image startup. A new 600-second Job used normal scheduling on Hartford with the pinned
monitoring image and authenticated heartbeat command. The Pod was assigned to Hartford. Its
image pull returned `ErrImagePull` and `ImagePullBackOff` with a containerd `context canceled`
message while copying the image. The workload container did not start. The Job reached
`DeadlineExceeded` at 00:26:04 UTC on September 29.

The earlier layer read and this Job test different paths. The evidence repeats the startup
failure, but does not prove its node cause. The Pod terminated after the deadline. Normal
cleanup removed the Job. The probe manifest, Pod states, events, and terminal Job state are in
the node-review evidence directory.

Retain Hartford's monitoring, Dagster health, PurpleAir, and Hartford exclusions. The other
three paths have no new direct qualification from this probe. Diagnose image startup and test
each original path before removal; review by October 1. The other 16 records remain due.
Profile membership and workload placement are unchanged.

Both review axes passed. We deployed the Hartford review record. The live ConfigMap matches the
local registry byte for byte with SHA-256
`07c22c55a740ccbbd14c1deff881abb084389771562e80da9b6d8ffc030f3c7d`. The review CronJob and
Prometheus rule were unchanged. The deployed registry has 16 due records.

## Ry16 CVAT, monitoring, and Dagster health checks

`ry-gpu-16.sdsc.optiputer.net` was `Ready=True` since September 3 and had only the preferred
GPU taint at the September 28 readback. The September 17 bounded probe did not schedule. Three
new Jobs used normal placement on the node, each with a 600-second deadline. The 1 CPU
monitoring Job stayed `Unschedulable` with `Insufficient cpu` for the selected node. It failed
with `DeadlineExceeded` at 03:26:39 UTC on September 29 without starting a container.

The 50m CVAT autoscaler Job scheduled on Ry16. Its pinned image pulled in 29.479 seconds. The
read-only Redis queue and scale checks returned queued zero, active zero, and replicas zero.
The container and Job exited zero. The 500m Dagster health Job stayed `Unschedulable` with
`Insufficient cpu` for the selected node. It failed with `DeadlineExceeded` at 03:38:51 UTC
without starting an init or health container. Normal cleanup removed all three probe Jobs and
Pods. The manifests, scheduler states, terminal Job states, CVAT Pod, events, and log are in
the node-review evidence directory.

The CVAT dependency read is the first direct success after the earlier no-placement result. It
did not exercise an active import or scale write. Monitoring and Dagster health have no
successful startup on this node. Retain all three exclusions. Repeat the CVAT read on a
separate day and qualify the other paths when their normal CPU requests can schedule; review by
October 1. The other 14 records remain due. Profile membership and workload placement are
unchanged.

Both review axes passed. We deployed the Ry16 review record. The live ConfigMap matches the
local registry byte for byte with SHA-256
`23a2223127e988a23edbc0f06e45816fc3c86b8b07387c890a07fb5bf9465aa4`. The review CronJob and
Prometheus rule were unchanged. The deployed registry has 14 due records.

## Nebraska Shore backup image and claim checks

Both backup-excluded Shore nodes were `Ready=True` at the September 28 readback. The live
ThingsBoard backup CronJob still used the pinned PostgreSQL 16.9 image and the
`thingsboard-native-backups` RWO claim. Its latest natural run completed at 02:33:48 UTC on
September 29 on another node. No running Pod held the backup claim when the probes started.

Disposable Jobs used the CronJob's 1 CPU, 2 GiB memory, and ephemeral-storage requests and
limits, with normal node placement and no added tolerations. On `hcc-nrp-shor-c5930.unl.edu`,
the pinned PostgreSQL image was already cached. Its `postgres --version` container started and
exited zero within seven seconds. This tests cached image startup, not the fresh image pull
that failed for two hours on September 10. It did not mount the backup claim or run a dump.

On `hcc-nrp-shor-c5226.unl.edu`, the same image was cached. The Job attached the live backup
claim and mounted it read-only, then listed an existing dump. Its container exited zero at
03:46:56 UTC and the Job completed at 03:47:00 UTC on September 29. The earlier `MountDevice`
timeout did not recur during this read-only mount. The test did not run a writable backup or
validate a second-day mount. Both Jobs and their Pods were deleted normally. The probe
definition, terminal Job and Pod records, events, and logs are in the node-review evidence
directory.

Retain both backup exclusions. Recheck a fresh image pull and the full backup path on c5930,
and a separate-day mount and writable backup path on c5226 before removal. Review both by
October 1. The other 12 records remain due. Profile membership and workload placement are
unchanged.

Both review axes passed. We deployed the two retained backup review records. The live ConfigMap
matches the local registry byte for byte with SHA-256
`40b2471b59b15d99da6f990d58a08fa61411036db6c882bc31af3be67777b515`. The review CronJob and
Prometheus rule were unchanged. The deployed registry has 12 due records.

## Remaining Dagster and build exclusions

The 12 remaining nodes were `Ready=True` at the September 29 readback. None had a blocking
taint. The GPU nodes had only `nvidia.com/gpu:PreferNoSchedule`. Ren became Ready at 01:35:46
UTC on September 29. NMSU became Ready on September 24. The other Ready transitions were
earlier. The node snapshot is in the evidence directory.

Ten temporary Dagster Jobs specified the current pinned `ihv-map-dagster` image. Each requested
4 CPU and 16 GiB, as the run Pod does. Each was configured to read the live instance and
workspace ConfigMaps, mount the West RWX claim read-only, and check Map PostGIS TCP access. The
Jobs did not create Dagster runs or step Pods.

The two West Fullerton nodes passed all checks. GPU17, NMSU, MSU, Nysernet c11 and c17, Loui,
and Ren also passed. The two Fullerton results are their first direct workload starts after
September 17 no-placement results. The other seven had bounded startup passes on September 17.
These checks give them separate-day dependency evidence. The current run Pod is pinned to
`us-west`. The seven non-West nodes remain relevant to the step-pod exclusions. This probe did
not test that step path.

The West A100 node could not schedule the same 4 CPU and 16 GiB Job. The scheduler reported
`Insufficient cpu` on that node. The Job reached its 600-second deadline at 04:18:30 UTC on
September 29. Its workload container did not start. We saved the pending Pod state and failed
Job before normal cleanup.

Two more temporary Jobs used the current Kaniko image. Each requested 2 CPU, 8 GiB memory, and
24 GiB ephemeral storage, as the maintained build Job does. Chase02 and Haosu18 each built a
small scratch image without publication. Each verified its local tar file. Chase02 had no
workload placement on September 17. Haosu18 passed a similar bounded build then. This test
gives Haosu18 a second-day scratch build. It does not test a full Nerfstudio or ML build or
registry publication. Both Jobs completed and were deleted normally.

Retain all 12 exclusions. Repeat the A100 run check when its normal CPU request can schedule.
Test active Dagster run and step paths. Check Ren stability and service startup. Test full
build paths before removing build exclusions. Review these records by October 1. The registry
has no overdue node records as of September 29. Profile membership and normal workload
placement remain unchanged. The probe manifests, Job and Pod records, logs, events, and node
snapshot are in the node-review evidence directory.

Both review axes passed after a wording correction. We deployed the 12 retained review records.
The live ConfigMap matches the maintained registry byte for byte with SHA-256
`1e8c8d23b5a459041a0b217043537ba6969389a17769227d7a51ed33f0c5700e`. The review CronJob and
Prometheus rule were unchanged. A new Job from that CronJob completed on September 29 and
reported `due: []`. Normal cleanup removed the Job and Pod. The deployed registry has zero
overdue records.

## September 29 USD and Mizzou recheck

We repeated the CVAT autoscaler dependency read and the Dagster run-pod health script on
`k8s-3090-01.usd.edu` and `gpn-fiona-mizzou-7.rnet.missouri.edu`. The four disposable Jobs used
the current pinned operations and runtime images. They used normal hostname scheduling and the
September 28 resource requests. They ran one at a time. Each Job completed on its target node,
with zero exits for its workload and, where present, runtime init container. Both CVAT reads
reported zero queued imports, zero active imports, and zero replicas. Both Dagster health
scripts completed their API checks and reported no launcher issue, but each saw zero active run
Pods. A run Pod was active before the USD probe. It had finished when the health check ran.
This is a second-day dependency pass, not an active-run check.

Both nodes were Ready before and after the Jobs. USD's Ready condition has held since
September 25. Mizzou's latest transition was September 29 at 05:03:51 UTC, after an earlier
September 28 transition, so sustained stability is not yet established. The only listed taint
on each was `nvidia.com/gpu=Exists:PreferNoSchedule`; normal scheduling placed the probes. Keep
all listed exclusions. For USD, check the Dagster path with an active run before release. For
Mizzou, also check Ready stability. Review both by October 1. The Job and Pod states, logs,
events, node snapshots, and probe manifests are in
`/tmp/ihv-sections-1-2-20260929/node-review/`. Normal cleanup removed all four Jobs and Pods.
No profile membership or production schedule changed.

## September 29 NYU Dagster health recheck

A second disposable Dagster health Job completed on `nautilus01.hsrn.nyu.edu` with the current
runtime init and operations images. Both containers exited zero. The script completed its
Kubernetes API reads and found zero active run Pods, so it did not inspect an active launcher.
The node remained Ready, with its Ready transition still at August 31 at 01:40:09 UTC. This is
a second-day health dependency pass. Keep the Dagster exclusion until the active run path
passes, and review by October 1. The Job and Pod states, log, events, and manifest are in
`/tmp/ihv-sections-1-2-20260929/node-review/`. Normal cleanup removed the Job and Pod.

## September 29 Shore archive heartbeat recheck

A second disposable monitoring Job ran on `hcc-nrp-shor-c5834.unl.edu` with normal hostname
scheduling. It used the maintained archive deadman image and token Secret. Its authenticated,
read-only request returned `heartbeat-read=True` at 09:09:01 UTC. The Job completed, and its
Pod and container exited zero. Normal cleanup removed them. The node was Ready before and after
the check, with its Ready transition still at September 21 at 19:58:45 UTC. The September 28
probe passed the same path. This gives the archive heartbeat path two successful days.

The shared `monitoring` profile also guards the backup deadman, email bridge, node-review Job,
and database and storage workloads. Those paths did not run in the Shore probes. The registry
now has a separate `archive-heartbeat` profile with the same exclusions as `monitoring` except
Shore. Only the archive deadman schedule uses it. The other schedules and stateful workloads
retain Shore in `monitoring`. The archive CronJob diff removes only that hostname from its
required affinity. Keep the node's October 1 review for the other paths. The probe manifest,
Job and Pod states, log, events, and node snapshots are in
`/tmp/ihv-sections-1-2-20260929/node-review/`.

The registry ConfigMap and archive deadman CronJob were deployed after both review axes passed.
The live registry matches the maintained file with SHA-256
`3b3ca5d9c5b6a8433c1ddbd74c77047b21a3f2f0508d678b624e8a4b6b7a9a8d`. A live CronJob diff
returned zero. Its first scheduled Job at 09:23 UTC completed on another node and read a
healthy Mac heartbeat. A bounded Job generated from the deployed CronJob then ran on Shore. It
used the same service account, image, token, and command. At 09:24:27 UTC it read a healthy
heartbeat and exited zero. Notifications were disabled in that Job template. Normal cleanup
removed the forced Job and Pod. Live readback confirmed that the backup deadman, email bridge,
and node-review schedules still exclude Shore. The Job and Pod states, logs, generated
manifest, and post-deployment ConfigMap and CronJob are under
`/tmp/ihv-sections-1-2-20260929/shore-monitoring-release/`. No database or storage workload was
rolled out. A one-off Job from the deployed node-review CronJob then completed with `due: []`.
Its Pod and container exited zero, and normal cleanup removed them.

Full Jobs from the deployed backup deadman and node-review CronJobs then ran on Shore on
September 29. The backup deadman read a healthy receipt heartbeat 11.0 seconds old with no
failed checks. Its notifications were disabled. The node-review Job reported `due: []`. Both
Jobs and Pods succeeded on Shore, and normal deletion removed them. Their deployed templates,
probe manifests, terminal states, and logs are in
`/tmp/ihv-sections-1-2-20260929/shore-other-monitoring/`. These are first-day checks for the
two paths. Keep Shore in shared `monitoring` pending separate-day checks and qualification of
the email bridge and database and storage workloads.

## September 29 Ry16 CVAT recheck

A second disposable 50m CVAT autoscaler dependency Job completed on
`ry-gpu-16.sdsc.optiputer.net`. The current pinned operations image started with normal
hostname scheduling. The read-only Redis and Deployment scale checks reported zero queued
imports, zero active imports, and zero replicas. The Job and container exited zero, and normal
cleanup removed the Pod and Job. Its September 28 counterpart passed the same checks. The
September 28 monitoring and Dagster health Jobs did not schedule at their 1 CPU and 500m
requests, so those paths remain excluded.

The two-day CVAT checks qualify this node for the autoscaler's 50m dependency path. The
`cvat-autoscaler` profile now omits only Ry16. Its CronJob affinity diff removes only that
hostname. The shared monitoring, archive heartbeat, and Dagster health profiles still exclude
Ry16. The CVAT checks did not exercise an active import or a scale write. Keep its October 1
review for those paths. Probe manifests, terminal Job and Pod states, events, and logs are in
`/tmp/ihv-sections-1-2-20260929/node-review/`.

The registry ConfigMap and CVAT CronJob were deployed after both review axes passed. The live
registry matched the maintained file with SHA-256
`a35531787064d50f919f83154a1d497a7fa16bf53a4ab54df3fe311aeb5c554e`, and a live CronJob diff
returned zero. The first two scheduled Jobs completed on other nodes. A full Job generated from
the deployed CronJob was forced onto Ry16 under its maintained service account, image, command,
and resource request. It completed on Ry16 and reported zero queued and active imports, zero
replicas, and `changed=false`. Normal cleanup removed the Job and Pod. The live ConfigMap,
CronJob, generated Job, terminal states, and log are under
`/tmp/ihv-sections-1-2-20260929/ry16-cvat-release/`.

## September 29 Cisco1 longer startup budget

Three disposable Jobs on `gpn-cisco1-nautilus.greatplains.net` repeated the September 28 CVAT,
Dagster health, and authenticated monitoring paths with 600-second deadlines. They ran one at a
time with normal hostname scheduling. All three Jobs and workload containers completed. CVAT
reported zero queued imports, zero active imports, and zero replicas. Dagster health completed
its API checks and found no active run Pod, so it did not inspect an active launcher. The
monitoring Job read a healthy archive heartbeat. The health image pulled and its container
started after the earlier 180-second limit; the longer budget allowed the path to finish.

This is the first successful day for all three paths after the September 28 startup failures.
Keep Cisco1 in the monitoring, CVAT autoscaler, and Dagster health exclusions. Repeat the paths
on a separate day, and test active Dagster and CVAT work before a scoped release. Review by
October 1. The probe manifests, terminal Job and Pod states, events, and logs are in
`/tmp/ihv-sections-1-2-20260929/node-review/`. Normal cleanup removed all three Jobs and Pods.
Only the Cisco1 review reason and date changed in the registry. A live ConfigMap readback
matches the maintained file with SHA-256
`f51581d31e1e0a0e19d2a36b689888a8e4afac35e79c124ce1ac84d528abcc13`.

## September 29 USD CVAT-only release

The 50m CVAT Redis and Deployment scale reads passed on `k8s-3090-01.usd.edu` on September 28
and 29. Both Jobs used the pinned operations image, the autoscaler service account and Secret,
and normal hostname scheduling. They reported zero queued imports, zero active imports, and
zero replicas. The node has stayed Ready since September 25. It has only a preferred GPU taint.

The `cvat-autoscaler` profile now omits USD. Its CronJob diff removes only that hostname. The
monitoring, archive heartbeat, and Dagster health profiles still exclude USD. The CVAT checks
did not exercise an active import or scale write. The Dagster health checks saw no active run
Pod, and the other monitoring paths remain unqualified. Keep the October 1 review for those
paths. September 29 probe states, logs, events, and manifests are in
`/tmp/ihv-sections-1-2-20260929/node-review/`.

The registry ConfigMap and CVAT CronJob were deployed after both review axes passed. The live
registry matched the maintained file with SHA-256
`66e867aba7833462244d0bfb1c235ff21698d37c3c73bde0fc9bddc8f7c66bc2`, and a live CronJob diff
returned zero. A full Job generated from the deployed CronJob was forced onto USD. It completed
on that node under the maintained service account, image, command, and resource request. It
reported zero queued and active imports, zero replicas, and `changed=false`. Normal cleanup
removed the Job and Pod. The ConfigMap, CronJob, generated Job, terminal states, and log are in
`/tmp/ihv-sections-1-2-20260929/usd-cvat-release/`.

## September 29 Hartford CVAT image-start failure

The natural CVAT autoscaler Job `cvat-import-worker-autoscaler-29844603` scheduled on
`pas.hart2.net.internet2.edu` at 10:03 UTC. The Pod received an IP and began pulling the pinned
operations image. It stayed in `ContainerCreating` until its normal 300-second Job deadline.
The final Job condition was `Failed: DeadlineExceeded`; the Pod event reported `ErrImagePull`
and containerd `context canceled`. The workload container did not start. The node was Ready
with no taints. The CronJob's `Forbid` policy held later reconciliations while this Job ran.
The Pod was no longer present after failure.

This is a CVAT-specific schedule failure on a node already excluded from monitoring, Dagster
health, PurpleAir, and Hartford transfer paths after earlier image-start failures. The event
does not establish why the image pull stalled. A fast deterministic reproducer is unavailable
within tenant privileges, so the node-side cause remains open. Add Hartford to only the
`cvat-autoscaler` exclusion profile. Keep the October 1 review. Requalify the normal CVAT image
startup before removal. The natural Job state and events are in
`/tmp/ihv-sections-1-2-20260929/hartford-cvat-exclusion/`.

Both review axes passed. The deployed registry matches the maintained file with SHA-256
`c8dd4ecaff4d85bbddf5a3162b6d791e42e5f528388e87746461175c9b6e4a29`, and a live CVAT CronJob
diff returned zero. Its first natural Job after the change completed on `moff.sdstate.edu` at
10:13 UTC. It reported zero queued and active imports, zero replicas, and `changed=false`. This
shows the schedule recovered on another node; it does not identify the Hartford pull cause. The
post-deployment ConfigMap, CronJob, Job, Pod, and log are in the same evidence directory. A
one-off Job from the deployed node-review CronJob then completed with `due: []`. Normal cleanup
removed the Job and Pod.

## September 29 Haosu-07 CVAT release

The September 17 and 28 disposable Jobs passed the Redis and Deployment scale reads on
`k8s-haosu-07.sdsc.optiputer.net`. On September 29, a full Job generated from the deployed CVAT
CronJob ran there with its maintained image, service account, command, 50m request, and
300-second deadline. The disposable Job changed only the hostname schedule and removed Haosu-07
from that Job's exclusion list. It completed in about 26 seconds. Its log reported zero queued
and active imports, zero replicas, and `changed=false`. The node stayed Ready from September 15
with only a preferred GPU taint. Several Dagster runs and steps also completed there. The Job
and Pod were removed after capture.

This passes the normal CVAT dependency and startup path on a third day. Haosu-07's only
exclusion was `cvat-autoscaler`, so the registry and generated CronJob affinity now omit it.
The earlier deadline failures and their root cause remain unresolved. No active import or scale
write occurred in this check. Watch natural scheduling and those active-work paths. The probe,
terminal Job and Pod, log, and events are in
`/tmp/ihv-sections-1-2-20260929/haosu07-cvat-release/`.

Both review axes passed. The deployed registry matches the maintained file with SHA-256
`afcc25a9da58fc8e7b0902c71ecc041937ec2001d4e221ec6a27561485e6b606`. The live CVAT CronJob diff
returned zero. A second full Job generated from the deployed CronJob was pinned to Haosu-07
without changing its affinity. It completed on that node and reported zero queued and active
imports, zero replicas, and `changed=false`. Its terminal Job, Pod, and log are in the same
evidence directory. Normal cleanup removed that Job and Pod.

## September 29 NYU archive heartbeat release

NYU passed authenticated archive heartbeat reads on September 17 and 28. It remained Ready
through September 29. Its last Ready transition was August 31 at 01:40:09 UTC.

We generated a full Job from the deployed archive deadman CronJob. We removed only NYU from
that Job's exclusion list and pinned it to `nautilus01.hsrn.nyu.edu`. It used the maintained
image, service account, command, and 300-second deadline. The Job completed on NYU. It reported
a healthy watchdog heartbeat 3.0 seconds old and no failed checks. We captured the terminal
Job, Pod, and log in `/tmp/ihv-sections-1-2-20260929/nyu-archive-heartbeat/`. Normal cleanup
removed the Job and Pod.

Remove NYU only from the narrow `archive-heartbeat` profile and its deadman schedule. Shared
monitoring still excludes NYU for the backup deadman, email bridge, node-review Job, and
stateful workloads. Dagster health also retains NYU because neither September 28 nor 29 check
found an active run Pod. Review those paths by October 1. Natural archive-deadman placement on
NYU remains unobserved.

Both review axes passed. The deployed registry matches the maintained file with SHA-256
`9ed14695b97d0dd30dd3952fd15517d8ac173fe442d7c11da14cf78fa6c1219a`. The live archive deadman
CronJob diff returned zero. A full Job generated from that deployed CronJob and pinned to NYU
completed there.

The CronJob's successful Job history cleanup removed that first Job before we captured its log.
We ran a second Job with the same deployed Pod specification and no CronJob owner reference.
This kept the natural minute run from collecting it. We captured its terminal Job, Pod, and
healthy heartbeat log in the same evidence directory. Normal cleanup removed the second Job and
Pod.

## September 29 USD archive heartbeat release

The authenticated archive heartbeat read passed on USD on September 28. The node remained Ready
since September 25 with only a preferred GPU taint. On September 29, we generated a full Job
from the deployed archive deadman CronJob. We removed only USD from that disposable Job's
exclusion list and pinned it to `k8s-3090-01.usd.edu`. We also removed the Job's CronJob owner
reference so the next natural run could not collect the probe before capture. The Job used the
maintained image, service account, command, 1 CPU and 2 GiB requests, and 300-second deadline.
It completed on USD and reported a healthy watchdog heartbeat 11.0 seconds old with no failed
checks. We captured its terminal Job, Pod, and log in
`/tmp/ihv-sections-1-2-20260929/usd-archive-heartbeat/` and removed the probe.

The `archive-heartbeat` profile and its deadman schedule now omit USD. Shared monitoring still
excludes USD from the backup deadman, email bridge, node-review Job, and stateful workloads.
Dagster health also retains USD because its checks saw no active run Pod. Review those paths by
October 1. Natural archive-deadman placement on USD remains unobserved.

Both review axes passed. The deployed registry matches the maintained file with SHA-256
`ee3149f991079d201c04cca4d5f1fb4f68c268ed34106bbe056ab98e8dd05dcf`. The live archive deadman
CronJob diff returned zero. A second full Job generated from the deployed CronJob ran on USD
with unchanged exclusion affinity and a USD hostname selector. It reported a healthy heartbeat
30.3 seconds old and no failed checks. Its terminal Job, Pod, and log are in the same evidence
directory. Normal cleanup removed that Job and Pod.

## September 29 Shore backup write checks

The two backup-excluded Shore nodes remained Ready with no blocking taint. The live backup
claim was Bound at 100 GiB, and no running Pod held it before the probes. We derived two
single-run Jobs from the deployed ThingsBoard PostgreSQL backup CronJob. Each kept the pinned
PostgreSQL 16.9 image, database Secret references, PVC, and 1 CPU/2 GiB resources. Each used an
exact node selector, a 600-second deadline, and a unique probe filename. The probe command ran
`pg_dump`, `pg_restore --list`, and SHA-256 verification. It omitted the production retention
deletes, so it could not remove an existing backup.

The c5930 Job requested the image with `Always` pull policy. It mounted the backup claim and
started the image. Kubernetes reported a successful pull in 18 ms, which is consistent with
cached layers. The Job completed at 12:24:13 UTC and wrote a 533,492,141-byte dump. A fresh Pod
on c5930 passed the stored SHA-256 and archive-list checks, then removed only that probe dump
and its checksum file. The September 10 two-hour image-pull failure did not recur, but this
cached run does not explain it or prove a fresh layer download.

The c5226 Job mounted the same claim and completed at 12:31:53 UTC. It wrote a 533,496,848-byte
dump with a matching SHA-256. A fresh Pod on c5226 reopened the dump, passed checksum and
archive-list checks, then removed only its probe files. This proves a writable backup and a
fresh-Pod read on the original MountDevice failure node. The prior read-only mount and this
write were both on September 29, so a separate-day mount is still required.

The first c5930 readback Pod received CPU and memory request-to-limit ratio warnings. We used
equal requests and limits on the c5226 readback; its server dry run had no warning. Both
readbacks completed. The Job manifests, node snapshot, terminal Job and Pod states, events, and
logs are under `/tmp/ihv-sections-1-2-20260929/shore-backup-review/`. Normal deletion removed
all probe Jobs and Pods. Both nodes remain in only the `postgres-backup` exclusion profile.
Review them by October 1: check c5930 startup on a separate day and seek node-side pull
evidence; check c5226's mount on a separate day. Neither probe proves sustained recovery.

Both review axes passed after we corrected the TODO date of c5226's earlier read-only mount to
03:47 UTC on September 29. We deployed the two retained review records. The live ConfigMap
registry matches the maintained file byte for byte with SHA-256
`4b87732a3cd9cb9bb2a2c10414462d771f88c4537bc6f157170a616282c2034a`; its review script also
matches byte for byte. The review CronJob and Prometheus rule were unchanged. A one-off Job
from the deployed review CronJob completed and reported zero due records on September 29. Its
terminal Job, Pod, log, and deployed ConfigMap are in the same evidence directory. Normal
cleanup removed the Job and Pod.

## September 29 Great Plains Cisco2 separate-day checks

`gpn-cisco2-nautilus.greatplains.net` remained Ready without pressure conditions or taints. The
current CVAT autoscaler image and 50m CPU/64 MiB request matched the September 28 probe. A new
Job on the node read zero queued and active imports and zero worker replicas. A separate Job
from the live autoscaler CronJob then completed its full command on Cisco2 with zero queued and
active imports. It kept zero replicas and made no scale write. This is a second-day check of
the normal autoscaler path, although no active import was available to test a scale-up.

The current Dagster health image and 500m CPU/768 MiB request also ran on Cisco2. Its init and
full health script completed, but it found no active Dagster run Pod to inspect. A separate
authenticated archive heartbeat fetch succeeded without sending or changing an alert. This
repeats the read on a second day, but does not test the full deadman transition or all shared
monitoring paths.

The CVAT autoscaler exclusion alone is removed. Keep the monitoring, archive-heartbeat, and
Dagster health exclusions until their untested paths qualify; review them by October 1. The
terminal Jobs, Pods, logs, live CronJob template, and probe manifests are in
`/tmp/ihv-sections-1-2-20260929/cisco2-separate-day/`. Normal deletion removed all probes.

Both review axes passed. We deployed the updated node registry and CVAT CronJob. The live
registry matches the maintained file with SHA-256
`4b092c55ae9549199d0ee229cfee07da308e8d77640aeea427ff77c540b59851`. The live CVAT CronJob diff
returned zero, and Cisco2 is absent from only its hostname exclusion. A full Job derived from
that deployed CronJob completed on Cisco2 with unchanged affinity and an exact hostname
selector. It reported zero queued or active imports, zero replicas, and no scale write. Its
terminal Job, Pod, and log are in the same evidence directory. Normal deletion removed it.
Natural placement on Cisco2 and an active import remain unobserved.

## September 29 Cisco2 archive heartbeat release

Cisco2 passed authenticated heartbeat reads on September 28 and 29. A full Job from the live
archive deadman CronJob then used its maintained image, service account, command, and
300-second deadline on Cisco2. We removed Cisco2 only from the probe's hostname exclusion and
pinned the Pod there. It completed with a healthy archive heartbeat 63.0 seconds old and no
failed checks. The terminal Job, Pod, log, and live source CronJob are under
`/tmp/ihv-sections-1-2-20260929/cisco2-archive-heartbeat/`. Normal deletion removed the Job and
Pod.

Release Cisco2 only from `archive-heartbeat`. Keep it excluded from shared `monitoring` and
Dagster health. The archive deadman Job did not test other monitoring paths or an active
Dagster run. Review those paths by October 1. Natural archive deadman placement on Cisco2
remains unobserved.

Both review axes found no blocker. The deployed archive deadman CronJob is generation 30, and
its diff against the maintained manifest is empty. The deployed node-review ConfigMap matches
the registry and checker. A full Job from the deployed CronJob ran on Cisco2 with unchanged
affinity and an exact hostname selector. It reported a healthy heartbeat 14.9 seconds old and
no failed checks. Its terminal Job, Pod, and log are in the evidence directory. Normal deletion
removed that Job and Pod.

## September 29 Ry GPU-15 and Nebraska c5038 reviews

`ry-gpu-15.sdsc.optiputer.net` was Ready without a blocking taint or a current pressure
condition. A second-day 50m CVAT Job read zero queued imports, zero active imports, and zero
replicas. A separate full Job from the live CVAT autoscaler CronJob completed on Ry GPU-15 and
kept zero replicas with `changed=false`. Both Pods exited zero on the target node, and normal
deletion removed them. Neither run exercised an active import or a scale write.

A 15-hour Prometheus readback changed the decision: `Ready=True` had 16 changes, including
eight down intervals from September 28 at 22:14 UTC through September 29 at 08:36 UTC. No
`DiskPressure=True` sample appeared in that period. The current Ready state and two bounded
CVAT passes do not prove node stability. Keep Ry GPU-15 excluded from CVAT, monitoring,
archive-heartbeat, and both Dagster profiles. The higher-request paths also remain unqualified
after their September 28 CPU scheduling failures. Review by October 1.

`hcc-prp-c5038.unl.edu` was Ready on September 29, but a current node metric again reported
`remediation.medik8s.io/self-node-remediation:NoSchedule`. Normal workload scheduling is
blocked, so the September 28 startup checks cannot qualify this node for release. Keep its
CVAT, monitoring, archive-heartbeat, and Dagster health exclusions. Recheck after the taint
clears; review by October 1. The Ry probe manifests, terminal states, logs, and 15-hour node
trace are in `/tmp/ihv-sections-1-2-20260929/ry15-separate-day/`. The Nebraska node metrics are
in `/tmp/ihv-sections-1-2-20260929/c5038-review/`.

Both review axes passed. The updated retained records are deployed. The live ConfigMap registry
and checker match the maintained files byte for byte; the registry SHA-256 is
`00c30e25d90513e10f2c698face5ae56d12f0b137cfd696f6b7c302efbdbdbfb`. The review CronJob and
alert rule were unchanged. A one-off Job from the deployed review CronJob completed with zero
due records on September 29. Its terminal Job, Pod, and log are in
`/tmp/ihv-sections-1-2-20260929/ry15-c5038-review/`. Normal deletion removed that Job and Pod.
