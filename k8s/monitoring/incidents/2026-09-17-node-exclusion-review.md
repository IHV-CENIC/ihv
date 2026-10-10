# September 17 node exclusion review

Reviewed 40 due records. Retain all 40 exclusions and review them again by September 24. These
are temporary retention decisions, not node recovery claims. No hostname or profile membership
changed. The
[per-node record](../../../tmp/tasks/k8s/monitoring/evidence/2026-09-17-node-exclusion-review.json)
preserves prior reasons, evidence, current observations, decisions, and the next qualification
check.

## Evidence and limits

The review used maintained incident notes, workload documentation, Git history, current
namespace Pods and events, and public Prometheus node metrics. Direct node API access was
denied by the tenant role. No extra privileges, node taint changes, or scheduler bypasses were
used.

Forty disposable Jobs used the pinned weekly-review Python image. Each requested 1 CPU and 2
GiB RAM, with matching limits, a 90-second deadline, and no retry. At most eight ran together.
They used normal hostname scheduling, no API token, and no production storage or credentials.

21 Jobs started and passed all nine DNS lookups. The other 19 Jobs did not schedule before
their deadlines. These are placement limits, not reproduced application failures. Scheduler
events and current taints are retained in the evidence directory.

The Clemson runtime reported that NVIDIA driver modules were not loaded and invoked runc. Its
CPU probe passed. GPU readiness is unverified, and its exclusion remains.

Initial successful probes used three lookups each for the Kubernetes service, Docker registry,
and West S3 names. They did not test production image imports, storage mounts, SQL, GPU access,
or builds. Those initial results alone do not justify removing workload-specific exclusions.
Sampled readiness history also showed recent interruptions on some currently Ready nodes.
Missing metric intervals are not proof of uninterrupted health, even when the observed
seven-day minimum is one.

The wider documentation search recovered CSUB storage stalls, Hartford startup failures, and
monitoring startup failures. See [monitoring notes](../README.md#excluded-nodes),
[CSUB storage history](../../../sensors/thingsboard/UPGRADE.md), and
[Hartford storage jobs](../../../storage/README.md). Legacy Dagster and build records still
lack exact original incident traces. Build exclusions predate the registry: commit `47e1ccfe`
added the four build nodes, and `4fec5e88` added the CERN exclusion. Registry import commit
`99e5d44b` preserved existing policy.

A review can retain an exclusion when qualification remains incomplete. The next review is
seven days away because these decisions depend on incomplete workload evidence. Dates were
updated after examining each node, not merely because the scheduled checker failed.

## Workload-specific qualification

The Standards review required workload-specific probes before completing these reviews. All 21
nodes with successful initial placement received a second bounded Job. These Jobs used
maintained workload images and ConfigMap mounts, with a 150-second deadline and no API token.
The original 19 unavailable placements remained blocked by normal scheduling controls.

Nineteen workload probes passed. Monitoring and collector probes imported their maintained
modules and connected to the sensor API. The health probe ran the maintained CLI help command.
All Python probes repeated nine DNS lookups. Northwestern also passed 30 TCP DNS lookups.

Dagster probes imported Dagster and checked the current West RWX claim with `statvfs` and
`scandir`. The claim and mount were read-only. No RWO claim was mounted elsewhere, and no
production data was written. These CPU probes do not establish GPU readiness or full pipeline
recovery. The build probe used maintained Kaniko to build a small scratch image and verified
its local archive. It used an empty workspace and did not publish an image.

Two workload probes did not finish pulling their images before the deadline: Nysernet
`nrp-c17.nysernet.org` and Hartford `pas.hart2.net.internet2.edu`. Both containers remained in
`ContainerCreating`. Retained events ended at image pull. This does not establish a damaged
image, node fault, or storage cause. Their Jobs and Pods were deleted normally. All probe
ConfigMaps were removed. The per-node record names the Jobs, images, checks, outcomes, and next
steps.

The 19 passes support bounded recovery. They do not establish sustained recovery from the
recorded intermittent failures. Retain the exclusions and repeat workload checks on separate
days before removal. No removal decision relies only on generic startup or a Ready node.

## Decisions

The table summarizes the detailed JSON record. All rows have the decision **retain**. A
readiness minimum of zero means a non-Ready sample occurred during the preceding seven days.

| Node                                      | Current Ready | Seven-day minimum | Initial probe    | Retention basis                                                                                                      |
| ----------------------------------------- | ------------- | ----------------- | ---------------- | -------------------------------------------------------------------------------------------------------------------- |
| `bak-hpc1.csub.edu`                       | true          | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `bak-hpc2.csub.edu`                       | true          | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `dtn-sp.testbeds.rnp.br`                  | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |
| `gpn-cisco1-nautilus.greatplains.net`     | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `gpn-cisco2-nautilus.greatplains.net`     | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `gpn-fiona-mizzou-7.rnet.missouri.edu`    | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |
| `gpu-17.nrp.mghpcc.org`                   | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `hcc-nrp-sec-c1109.unl.edu`               | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hcc-nrp-shor-c5834.unl.edu`              | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hpc-nrp-g1.nmsu.edu`                     | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |
| `k8s-3090-01.clemson.edu`                 | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `k8s-3090-01.usd.edu`                     | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `k8s-a100-01.suncorridor.org`             | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `k8s-chase-ci-02.calit2.optiputer.net`    | true          | 1                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `k8s-chase-ci-05.calit2.optiputer.net`    | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `k8s-haosu-17.sdsc.optiputer.net`         | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `k8s-haosu-18.sdsc.optiputer.net`         | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `k8s-haosu-23.sdsc.optiputer.net`         | false         | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `msu-nrp.aglt2.org`                       | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `nautilus-ext-gpu01.fullerton.edu`        | true          | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `nautilus-it-gpu05.fullerton.edu`         | true          | 1                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `nautilus-it-gpu06.fullerton.edu`         | true          | 1                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `nautilus01.hsrn.nyu.edu`                 | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `nautilus02.hsrn.nyu.edu`                 | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `nrp-c11.nysernet.org`                    | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `nrp-c17.nysernet.org`                    | true          | 1                 | Startup/DNS pass | the workload image did not finish pulling before the 150-second deadline. No container failure cause is established. |
| `pas.hart2.net.internet2.edu`             | true          | 1                 | Startup/DNS pass | the workload image did not finish pulling before the 150-second deadline. No container failure cause is established. |
| `pas.loui.net.internet2.edu`              | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `pas.pitt.net.internet2.edu`              | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `ren-gp-argo-01.madren.org`               | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |
| `ry-gpu-15.sdsc.optiputer.net`            | true          | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `ry-gpu-16.sdsc.optiputer.net`            | true          | 1                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `ucsd-nrp.cern.ch`                        | true          | 1                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hcc-nrp-shor-c5930.unl.edu`              | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hcc-nrp-shor-c5226.unl.edu`              | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hcc-nrp-pki-c1703.unl.edu`               | true          | 1                 | Startup/DNS pass | the bounded workload check passed. Repeated workload success is still required before removal.                       |
| `tusk-ps.sox.net`                         | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |
| `hcc-prp-c5038.unl.edu`                   | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `hcc-chase-shor-c4709.unl.edu`            | unknown       | 0                 | No placement     | no workload qualification was possible because the bounded probe did not schedule.                                   |
| `starlightdtn108.scidmz.northwestern.edu` | true          | 0                 | Startup/DNS pass | the bounded workload check passed after sampled Ready interruptions. Sustained recovery is not established.          |

## Deployment and scheduled review

The maintained registry already includes `gp-engine.usd.edu` and six Map/CVAT render targets
that were absent from the deployed ConfigMap. A resource-version-guarded patch synchronized
those entries and the reviewed records. Readback matched both maintained files exactly. The
registry and generated workload memberships remain aligned.

Three untouched records become due before the September 21 schedule: `k8s-haosu-07`,
`k8s-haosu-15`, and `hcc-chase-shor-c4705`. They retain their full hostnames and existing dates
in the registry. Review them by September 19, September 19, and September 20 respectively.
`gp-engine.usd.edu` remains due September 22. The successful manual run does not prove that the
September 21 run will pass or establish the historical September 14 failure cause.

Raw evidence is in `/tmp/ihv-node-exclusion-review-20260917/`.

## Verification

The full gate passed in an isolated checkout: 3,997 main tests and 145 Dagster tests. The 12
focused registry tests passed. Standards and Intent reviews passed after the additional
workload probes resolved the first Standards finding. The expanded prose initially exceeded its
score limit. The corrected text passed before the successful full rerun.

The isolated checkout preserved tracked local changes and excluded unrelated untracked sensor
exports. The separate sensor-summary prose issue remains in TODO. No unrelated files were
changed or staged in the main workspace.

Job `ihv-cluster-node-review-manual-20260917` completed at 04:10:15 UTC on September 17. Its
Pod ran on `nautilus-it-cpu05.fullerton.edu`, exited 0, and reported no due reviews. The
completed verification Job remains available. All 61 earlier probe Jobs and Pods were removed,
together with the two temporary probe ConfigMaps.

The manual success updated the CronJob last-success time. Its last scheduled time remains
September 14 at 16:00 UTC. The September 21 scheduled-run check remains open.

`kubectl wait` printed `Failed to watch: context canceled`, then reported completion with
exit 0. Independent Job, container-exit, and log readbacks confirmed success. The message does
not establish a cluster failure. A watch-only follow-up records the need to capture recurrence.
