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
