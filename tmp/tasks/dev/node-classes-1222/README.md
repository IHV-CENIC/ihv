# Node exclusion classes, December 22

On December 22 we chose to give each registry node a class, and each profile a list of the
classes that it avoids. `make cluster-nodes-sync` then builds each profile list from the
classes. This record holds the class of each node, a review of the held nodes, our decisions on
December 22, and the proposed registry with its list diff.

Files: [table](table.md), [classes](classes-1222.json), [generator](classes.py),
[live state](state-1222.json), [state script](state_all.py),
[Pod regions](step-pod-nodes-all.out), [node regions](node-regions.tsv).

## Classes

| Class         | Fault                                                                                                                           | Kept off                                                    |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| Unusable      | The node cannot start containers, or cannot reach S3, the registry, or DNS. NRP taints, cordons, and absent nodes also go here. | All IHV workloads                                           |
| Unstable      | Not-Ready minutes, slow Pod start, or hardware error reports                                                                    | Databases, brokers, services, and alert and monitoring Jobs |
| GPU or driver | `GPUFailed`, `NVRMRPCFailed`, no allocatable GPU, or a wrong driver                                                             | GPU workloads only                                          |
| One workload  | A fault seen with one workload only                                                                                             | That workload only                                          |
| Held          | No fault on record. The hold waits for a qualification run.                                                                     | The held workloads, until we decide                         |

A node can have two classes. The first class is the widest one. GPU capability rules, such as
the gsplat compute capability, stay as node selectors in `process_policies`.

## Proposed classes

The state is from 17:00 UTC on December 22. The table covers 61 nodes: the 60 node records and
`suncave-12`, which has only a process rule.

| Class         | Nodes | Notes                                                                                                                                                             |
| ------------- | ----- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Unusable      | 24    | 4 with a fault we saw: `service-01`, `nautilus-it-gpu05`, `nautilus-it-gpu06`, and `patternlab`. 20 with an NRP taint, a cordon, or no node object.               |
| Unstable      | 17    | Includes `k8s-haosu-09`, so it will leave the alert email bridge.                                                                                                 |
| GPU or driver | 2     | 7 more nodes have GPU or driver as their second class.                                                                                                            |
| One workload  | 5     | `nautilus-it-cpu13` (Kafka), `fiona-dtn-1` (CVAT Redis), and three haosu nodes with start stalls. `k8s-haosu-06` is Unusable, which covers its resubmitter fault. |
| Held          | 13    | Reviewed below.                                                                                                                                                   |

## Review of the held nodes

### No fault was ever recorded

- Eight Dagster nodes: `gpu-17.nrp.mghpcc.org`, `hpc-nrp-g1.nmsu.edu`,
  `k8s-a100-01.suncorridor.org`, `msu-nrp.aglt2.org`, `nrp-c11.nysernet.org`,
  `nrp-c17.nysernet.org`, `pas.loui.net.internet2.edu`, and `ren-gp-argo-01.madren.org`. From
  June 10 to July 28, feature commits added them to the media step avoid lists, and no commit
  message gives a cause. The
  [September 16 evidence](../../../../k8s/monitoring/incidents/2026-09-16-node-review-evidence.md)
  found "No hostname match in incident notes" for each of them. Startup and DNS probes passed
  on September 17, October 12, and November 17. On November 17 the dependency probe reached its
  180 s deadline on `msu-nrp` and `pas.loui`. On September 17 the probe on `nrp-c17` stopped at
  image pull after five minutes, and on November 17 it passed.
- Two SAM3 nodes: `hcc-nrp-shor-c5809.unl.edu` and `hcc-nrp-shor-c6017.unl.edu`. The
  [September 30 review](../../../../k8s/monitoring/incidents/2026-09-30-sam3-node-exclusions.md)
  says that the manifests and their original commits do not record why these nodes were
  excluded. Both are Ready with 8 A10 GPUs each.
- `bak-hpc2.csub.edu`: monitoring copies passed on December 18. The `csub-storage` and
  `core-services` holds stay, because the audit API and the databases have no copy without side
  effects.
- `pas.hart2.net.internet2.edu`: monitoring copies passed on December 16. The
  `s3-cephfs-mirror`, `purpleair`, and `internet2-hartford` holds stay, because those Jobs
  write data and have no copy without side effects.
- `gdc-mren-dtn.scidmz.northwestern.edu`: the CoreDNS fault is gone, and a DNS probe passed 450
  of 450 checks on December 18. The CI hold stays, because no CI copy ran.

### Region makes seven Dagster holds moot

Seven of the eight Dagster nodes are outside `us-west`: `gpu-17` (us-east), `hpc-nrp-g1`
(us-mountain), `msu-nrp`, `nrp-c11`, `nrp-c17`, `pas.loui` (us-east), and `ren-gp-argo-01`
(us-central). The Dagster run Pods, the Dagster services, and the JupyterHub hub require
`us-west`. In the 7 days to December 22, all 1,134 run Pods and all 3,379 step Pods that got a
node ran in `us-west`. So these holds change no Dagster placement.

Only the direct-ODM stage Jobs read the `dagster-runs` list and prefer `us-west` without
requiring it. On December 8 one of them ran on `pas.loui` and read the West CephFS claim four
times slower ([record](../../map/odm-stage-placement-1208/README.md)). So the holds stand in
for a region rule. This week every direct-ODM stage Job ran in `us-west`. The nine other ODM
Pods outside `us-west` were the East state backup CronJob and two one-off source reads.

### Three nodes with no allocatable GPU

`k8s-a100-01`, `ren-gp-argo-01`, and the SAM3 dirt node `node-1-1.sdsc.optiputer.net` report an
A100 with 0 allocatable GPUs. So each gets the GPU or driver class. That fault does not affect
CPU work. `node-1-1` was not a held node, because its hold is a GPU workload.

### Unstable nodes that now meet the release rule

A release needs at most 10 not-Ready minutes in seven days and none in the last 72 hours.

| Node                          | Minutes in 7 days | Hold                                                               |
| ----------------------------- | ----------------- | ------------------------------------------------------------------ |
| `oru.gp-argo.greatplains.net` | 0                 | Central alert-audit backup                                         |
| `gp-argo.usd.edu`             | 0                 | Central alert-audit backup. `FailedKillPod` on November 11.        |
| `pas.minn.net.internet2.edu`  | 5, on December 18 | Central alert-audit backup. Image pull failures on November 25.    |
| `fiona8-1.calit2.uci.edu`     | 5, on December 19 | `core-services`. It meets the rule after 19:40 UTC on December 22. |

### Proposal

These holds are stale. None has a fault on record that still applies.

1. Remove the seven out-of-region Dagster holds. Give the direct-ODM stage Jobs a `us-west`
   requirement in place of the preference, as the West-first rule asks.
2. Release `k8s-a100-01` from the Dagster profiles. It keeps the GPU or driver class.
3. Release the two SAM3 A10 nodes. The next SAM3 Job on them is the check.
4. Release `bak-hpc2`, `gdc-mren-dtn`, and `pas.hart2` from their remaining holds. The
   `pas.hart2` writers move to the same `us-west` question as item 1.
5. Release the four Unstable nodes in the table under the release rule.

A release from a Deployment or StatefulSet profile restarts its Pods. `core-services` includes
the databases, so we do those releases with the class deploy.

## Decisions on December 22

We approved the releases of the proposal above. For the region question we chose this rule: a
work Pod prefers `us-west`, and it can run in another region when West has no room. A Pod
requires `us-west` only when its work needs West.

- The direct-ODM stage Jobs keep their `us-west` preference, and no stage gets a requirement.
  The CephFS stages run slower outside West, but they finish. Later that day we changed this
  for the stages that read or write the scratch claim in bulk. An East read is about 4 times
  slower, so those stages require `us-west`. A stage that moves little data keeps the
  preference. On December 8 the East metadata Pod read the West scratch claim in 4 hours 16
  minutes, inside its 24-hour deadline. With eight readers that read takes 9 minutes in West
  and 38 minutes in East ([record](../../map/metadata-hash-phase-1208/README.md)). The local
  and COG stages work on `emptyDir` and S3, so the region does not change their work. In the 7
  days to December 22 every direct-ODM stage Job ran in `us-west`.
- Nine other ODM Pods ran outside `us-west` that week: seven runs of the East ODM state backup
  CronJob, which belongs in East, and two one-off source reads. Our earlier count of nine stage
  Pods outside `us-west` was wrong.
- `k8s-haosu-07`, `k8s-haosu-11`, and `k8s-haosu-23` moved from Unstable to One workload. They
  had no not-Ready minute in seven days. Their fault is a Pod start stall of the Jobs in their
  current profiles, and on `k8s-haosu-07` the copies of other Jobs passed on December 18. So
  each keeps its current profiles as holds. The Unstable scope would have added them back to
  profiles that their December 16 and 18 reviews released.
- `node-1-1.sdsc.optiputer.net` leaves `sam3-dirt`. That Job runs on CPU, with 2 CPUs and 4
  GiB, so the GPU fault of the node does not apply to it. The
  [September 30 review](../../../../k8s/monitoring/incidents/2026-09-30-sam3-node-exclusions.md)
  found no recorded cause for that hold. The node keeps the GPU class.

## Class scopes

| Class         | `avoided_by`                                                                                                                            |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Unusable      | All 36 profiles                                                                                                                         |
| Unstable      | 29 profiles: the services, databases, brokers, monitoring and alert Jobs, data protection Jobs, the ODM resubmitter, and `dagster-runs` |
| GPU or driver | `sam3-gpu`, `notebook-gpu`, and `reference-ingest`, whose Pods reserve a GPU                                                            |
| One workload  | The holds of each node record                                                                                                           |
| Held          | The holds of each node record. No node has this class after the releases.                                                               |

Seven profiles do not avoid Unstable nodes: `dagster-steps`, `ci-runner-jobs`, `ml-build`,
`reference-ingest`, `sam3-gpu`, `sam3-dirt`, and `notebook-gpu`. Their work is short, or a
retry or a person starts it again. `dagster-runs` avoids them, because a Dagster run Pod and a
direct-ODM stage Job run for hours.

## Proposed registry

[`propose.py`](propose.py) writes the proposed registry into a checkout. It adds the class
scopes, gives each node record its classes, removes the 15 released node records, and keeps
`k8s-a100-01` and `ren-gp-argo-01` in the GPU class only. Then `make cluster-nodes-sync` writes
the lists. The proposal changes 66 files. The published archive grows from 9,363 to 9,463
bytes, below the 16 KiB limit. `check` passes.

[The diff](diff-1222.md), from [`diff_report.py`](diff_report.py), gives the hosts that each
profile adds and removes, and the consumers whose lists change. Most profiles grow, because
every profile now avoids the 24 Unusable nodes, and the 29 Unstable profiles avoid the 12
Unstable nodes that stay. Removals are only the approved releases and `node-1-1` from
`sam3-dirt`.

The apply restarts the Pods of 8 CloudNativePG clusters, the Zalando TimescaleDB East cluster,
20 Deployments, and 6 StatefulSets. The CronJobs take their lists at their next run. The
Dagster instance ConfigMap and the runner settings reach their Pods at the next Pod start or
Job placement. The publish changes the Dagster Job placement at once.

We approved the diff on December 22, and the proposal is now in the registry. The tests that
named old per-node lists now name the classes, and a new test keeps each node off the profiles
of its class scope.

## Rollout

The rollout publishes the registry, then applies the consumers in stages. Each stage starts
with `kubectl diff`, which must show only list changes. The order is CronJobs, Deployments,
StatefulSets, and then the databases one at a time. The database stage waits for 19:40 UTC,
when `fiona8-1` meets the release rule. Evidence goes in [rollout/](rollout/).

Times are UTC. No running Pod of a Deployment, StatefulSet, or database was on a node that the
new lists exclude, so each restart only brought its spec up to date.

1. Publish, 18:16:58 to 18:17:06. `make cluster-nodes-deploy` published the registry in
   `ihv-cenic` and `nrp-thingsboard`, and the live archive equals the registry file in both
   ([check](rollout/publish-verify.txt)). Dagster stage placement, the SAM3 launcher, and the
   restart CronJobs read the new lists from then on.
2. `kubectl diff` of the 62 changed manifests ([diffs](rollout/diff-before/)). 49 change only
   hostname lists. [`classify_diff.py`](rollout/classify_diff.py) and
   [`objects_by_kind.py`](rollout/objects_by_kind.py) sorted the rest:
   - Ten one-off Jobs, the SAM3 i360 Jobs and the two West shared media Jobs, no longer exist.
     We did not apply them, because an apply would start them. They take the lists when we
     create them again.
   - The ThingsBoard gateway Deployment has no list change. Its live nginx image is 1.30.7,
     which another NRP account set on November 20, and the repo has 1.28.0. We left it out.
   - The live Pacific mirror CronJob has `suspend: false`, and the repo has `suspend: true`.
     Its installer keeps the live state, so our stage file kept `false`.
   - `alert-audit-schema.yaml` is a one-off Job with a generated name, and
     `influxdb-standby-resource-patch.yaml` is a patch file.
3. CronJobs, 18:21:04 to 18:21:20. [`stage_objects.py`](rollout/stage_objects.py) wrote the 48
   list-changed CronJobs to one file, and its diff showed only hostname lists. After the apply,
   a second diff was empty.
4. Deployments, 18:22:23 to 18:26:41. The 17 Deployments and the Dagster instance ConfigMap
   changed only lists. All 17 rollouts ended. The six WAL-G receivers restarted, and Map
   PostGIS West and ThingsBoard native wrote new segments within 4 minutes. The new rule engine
   Pods logged Kafka buffer notes while they restored their state at start, and ThingsBoard and
   InfluxDB took the next PurpleAir cycle.
5. StatefulSets, 18:28:31 to 18:37:10. Kafka and Valkey came from their manifest. Kafka uses
   `OnDelete`, so its three brokers kept their Pods and take the lists when a Pod restarts.
   Valkey moved to `nautilus-it-gpu07` and was ready at 18:29:08. The rule engine logged one
   refused connection at 18:29:01 and none after. [`patch_lists.sh`](rollout/patch_lists.sh)
   set the lists of the Helm and patch-file objects with `k8s.nodes.current_exclusions`:
   `influxdb-standby`, then the CVAT Redis, kvrocks, ClickHouse, and backend server. The
   standby answered ping after its restart, and the CVAT health endpoint returned 200 after
   each object.
6. `hub` and `proxy` take their lists from their restart CronJobs at 02:00 and 03:00 on
   December 23.
7. CI runner, 19:03 to 19:05. The runner settings hold the list in TOML, which
   `current_exclusions` does not set. With no CI job active, we paused runner 2458 and ran the
   documented `helm upgrade` as a server dry run. Its manifest differed from the live release
   only in the TOML hostname list and the config checksum
   ([diff](rollout/runner-manifest.diff)). Revision 10 rolled out, and the live list holds the
   24 hosts of `ci-runner-jobs`. We resumed the runner, and a retry of the `lint` job, 213387,
   passed at 19:14:05 on `prp-gpu-2.t2.ucsd.edu`, which is not in that list.
8. Databases, 19:07 to 19:23, one at a time with
   [`apply_database.sh`](rollout/apply_database.sh). Each diff showed only hostname lists, and
   each cluster was healthy again with a Pod that started after its apply
   ([outputs](rollout/stage4/)). The five regional copies of CVAT, Map PostGIS, and
   ThingsBoard, and the TimescaleDB East copy, stream again. Map PostGIS West switched its
   primary to instance `-3` on `rci-tide-gpu-02.sdsu.edu`, and the new primary streams to the
   replica, the East and Pacific copies, and `wal-g`. The PostGIS West WAL-G receiver restarted
   once at 19:19:00, when the old primary stopped for the switchover. It then archived the
   partial segment and timeline 11. The primary logged no replication time-out.
9. After the stages, `current_exclusions` found list drift in 4 of the 86 consumers: `hub`,
   `proxy`, and the two databases in the next section ([check](rollout/live-drift-1925.txt)).

### Release of fiona8-1

Our state used Prometheus at 5-minute steps, and its last not-Ready sample of
`fiona8-1.calit2.uci.edu` is at 19:40 on December 19. The node conditions show a later outage
that the samples missed. All its conditions changed between 23:23:35 and 23:24:01 on December
20, and a CVAT export worker Pod on it restarted then. Only 3 of 541 nodes changed their Ready
state in that hour, so it was not cluster maintenance. The other 14 released nodes have had no
Ready change since December 18.

So `fiona8-1` meets the 72-hour part of our release rule at 23:24 on December 23. Only the
`ihv-alert-audit-postgres` and `label-studio-postgres` lists drop it, so those two clusters
wait for that time. Each other database list only adds the Unusable and Unstable nodes, so we
applied them. The Deployments and StatefulSets of stages 4 and 5 already allow `fiona8-1`, and
none of their Pods runs on it.

### Waiver for fiona8-1

On December 22 we waived the 72-hour part of the release rule for `fiona8-1.calit2.uci.edu`. At
21:02 UTC the node was still Ready from 23:23:35 on December 20, with no cordon. The diff of
each held cluster showed only its 29 hostname lines: 27 added nodes and the 2 released nodes
([diffs](rollout/stage5/)).

- `ihv-alert-audit-postgres`: applied at 21:02:49 and healthy at 21:07:03 UTC, on
  `k8s-chase-ci-01.calit2.optiputer.net`.
- `label-studio-postgres`: applied at 21:07:05 and healthy at 21:13:32 UTC, on
  `chi-dgx-node04.csuchico.edu`.

A second diff of both was empty. The Label Studio WAL-G check of 21:11 UTC failed with a
refused connection during that restart
([log](rollout/stage5/label-studio-walg-check-2111.log)). The next check, at 21:26 UTC, passed
(`label-studio-postgres-walg-check-29966246`). The 21:11 alert-audit backup passed. `hub` and
`proxy` still take their lists at their restarts at 02:00 and 03:00 UTC on December 23.
