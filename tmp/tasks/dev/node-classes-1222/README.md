# Node exclusion classes, December 22

On December 22 we chose to give each registry node a class, and each profile a list of the
classes that it avoids. `make cluster-nodes-sync` then builds each profile list from the
classes. This record holds step 1: the proposed class of each node, for our review, and a
review of the held nodes.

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

| Class         | Nodes | Notes                                                                                                                                               |
| ------------- | ----- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Unusable      | 24    | 4 with a fault we saw: `service-01`, `nautilus-it-gpu05`, `nautilus-it-gpu06`, and `patternlab`. 20 with an NRP taint, a cordon, or no node object. |
| Unstable      | 20    | Includes `k8s-haosu-09`, so it will leave the alert email bridge.                                                                                   |
| GPU or driver | 2     | 7 more nodes have GPU or driver as their second class.                                                                                              |
| One workload  | 2     | `nautilus-it-cpu13` (Kafka) and `fiona-dtn-1` (CVAT Redis). `k8s-haosu-06` keeps its resubmitter fault as a second class.                           |
| Held          | 13    | Reviewed below.                                                                                                                                     |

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
