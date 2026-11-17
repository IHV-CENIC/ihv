# Node exclusion review: November 17, 2026 (UTC)

The checker uses UTC dates. This review ran on November 16 in Pacific time.

Retain all 52 overdue node exclusions after current node reads and bounded probes. No exclusion
or profile membership changes. The original workloads still lack full qualification. Review
these decisions again by November 24.

## Current evidence

Sixteen nodes have current health or scheduling blocks. They received no probe that could
bypass those blocks. Thirty-two normal scheduler probes passed. Four dependency probes reached
their unchanged 180-second deadline. Both controls passed on the current daemon node.

The probes used immutable images, normal hostname scheduling and 1 CPU with 2 GiB of memory.
They had no API token, production volume, GPU allocation, source data or notification access.
The reviewer probes establish Python startup and cluster DNS. The dependency probes establish
Dagster client imports and database DNS. Neither probe qualifies the original workload.

The current node read reports NVIDIA A10 devices on `hcc-nrp-shor-c5809.unl.edu` and
`hcc-nrp-shor-c6017.unl.edu`. Older absence claims do not describe this current read. GPU
allocation, inference and output checks remain unqualified. Prior failures remain historical
evidence unless the current check reproduces them.

The [per-node records](../../../tmp/tasks/k8s/node-exclusion-review-2026-11-16/decisions.json)
retain each original reason, evidence links, memberships, current node state and probe result.
The [summary](../../../tmp/tasks/k8s/node-exclusion-review-2026-11-16/decision-summary.json)
records 52 retain decisions and zero releases.

| Node                                      | Current Ready | Bounded check                        | Decision |
| ----------------------------------------- | ------------- | ------------------------------------ | -------- |
| `bak-hpc1.csub.edu`                       | True          | reviewer-runtime: passed             | Retain   |
| `bak-hpc2.csub.edu`                       | True          | reviewer-runtime: passed             | Retain   |
| `bw6600-01.ts.fresnostate.edu`            | True          | No probe: health or scheduling block | Retain   |
| `cph-blade12.humboldt.edu`                | Unknown       | No probe: health or scheduling block | Retain   |
| `cph-blade16.humboldt.edu`                | Unknown       | No probe: health or scheduling block | Retain   |
| `dtn-sp.testbeds.rnp.br`                  | True          | No probe: health or scheduling block | Retain   |
| `gp-engine.usd.edu`                       | True          | reviewer-runtime: passed             | Retain   |
| `gpn-cisco1-nautilus.greatplains.net`     | True          | dagster-dependency: passed           | Retain   |
| `gpn-cisco2-nautilus.greatplains.net`     | True          | dagster-dependency: passed           | Retain   |
| `gpn-fiona-mizzou-7.rnet.missouri.edu`    | True          | dagster-dependency: passed           | Retain   |
| `gpu-01.csusb.edu`                        | True          | No probe: health or scheduling block | Retain   |
| `gpu-17.nrp.mghpcc.org`                   | True          | dagster-dependency: passed           | Retain   |
| `hcc-chase-shor-c4705.unl.edu`            | True          | No probe: health or scheduling block | Retain   |
| `hcc-chase-shor-c4709.unl.edu`            | True          | dagster-dependency: passed           | Retain   |
| `hcc-nrp-sec-c1109.unl.edu`               | True          | reviewer-runtime: passed             | Retain   |
| `hcc-nrp-shor-c5809.unl.edu`              | True          | reviewer-runtime: passed             | Retain   |
| `hcc-nrp-shor-c5834.unl.edu`              | True          | reviewer-runtime: passed             | Retain   |
| `hcc-nrp-shor-c5930.unl.edu`              | True          | reviewer-runtime: passed             | Retain   |
| `hcc-nrp-shor-c6017.unl.edu`              | True          | reviewer-runtime: passed             | Retain   |
| `hcc-prp-c5038.unl.edu`                   | True          | dagster-dependency: passed           | Retain   |
| `hpc-nrp-g1.nmsu.edu`                     | True          | dagster-dependency: passed           | Retain   |
| `k8s-3090-01.clemson.edu`                 | True          | reviewer-runtime: passed             | Retain   |
| `k8s-3090-01.usd.edu`                     | True          | dagster-dependency: deadline         | Retain   |
| `k8s-a100-01.suncorridor.org`             | True          | dagster-dependency: passed           | Retain   |
| `k8s-chase-ci-02.calit2.optiputer.net`    | Unknown       | No probe: health or scheduling block | Retain   |
| `k8s-chase-ci-05.calit2.optiputer.net`    | True          | No probe: health or scheduling block | Retain   |
| `k8s-chase-ci-07.calit2.optiputer.net`    | True          | dagster-dependency: passed           | Retain   |
| `k8s-haosu-15.sdsc.optiputer.net`         | True          | reviewer-runtime: passed             | Retain   |
| `k8s-haosu-17.sdsc.optiputer.net`         | True          | reviewer-runtime: passed             | Retain   |
| `k8s-haosu-18.sdsc.optiputer.net`         | True          | No probe: health or scheduling block | Retain   |
| `k8s-haosu-23.sdsc.optiputer.net`         | True          | reviewer-runtime: passed             | Retain   |
| `msu-nrp.aglt2.org`                       | True          | dagster-dependency: deadline         | Retain   |
| `nautilus-ext-gpu01.fullerton.edu`        | True          | dagster-dependency: passed           | Retain   |
| `nautilus-it-gpu05.fullerton.edu`         | True          | dagster-dependency: passed           | Retain   |
| `nautilus-it-gpu06.fullerton.edu`         | True          | dagster-dependency: deadline         | Retain   |
| `nautilus01.hsrn.nyu.edu`                 | True          | dagster-dependency: passed           | Retain   |
| `nautilus02.hsrn.nyu.edu`                 | Unknown       | No probe: health or scheduling block | Retain   |
| `node-1-1.sdsc.optiputer.net`             | True          | reviewer-runtime: passed             | Retain   |
| `nrp-01.laccd.edu`                        | Unknown       | No probe: health or scheduling block | Retain   |
| `nrp-c11.nysernet.org`                    | True          | dagster-dependency: passed           | Retain   |
| `nrp-c17.nysernet.org`                    | True          | dagster-dependency: passed           | Retain   |
| `nrp-fiona-001.sdmz.amnh.org`             | Unknown       | No probe: health or scheduling block | Retain   |
| `pas.hart2.net.internet2.edu`             | True          | dagster-dependency: passed           | Retain   |
| `pas.loui.net.internet2.edu`              | True          | dagster-dependency: deadline         | Retain   |
| `pas.pitt.net.internet2.edu`              | True          | dagster-dependency: passed           | Retain   |
| `patternlab.calit2.optiputer.net`         | True          | reviewer-runtime: passed             | Retain   |
| `ren-gp-argo-01.madren.org`               | True          | dagster-dependency: passed           | Retain   |
| `ry-gpu-15.sdsc.optiputer.net`            | True          | No probe: health or scheduling block | Retain   |
| `ry-gpu-16.sdsc.optiputer.net`            | True          | No probe: health or scheduling block | Retain   |
| `starlightdtn108.scidmz.northwestern.edu` | True          | reviewer-runtime: passed             | Retain   |
| `tusk-ps.sox.net`                         | Absent        | No probe: health or scheduling block | Retain   |
| `ucsd-nrp.cern.ch`                        | True          | No probe: health or scheduling block | Retain   |

## Review Job and remaining dates

The live review ConfigMap has a smaller profile and target registry than the source registry.
Update only the 52 reviewed node records. Preserve the live script, profiles, targets and
process policy. A fresh bounded review Job must read that ConfigMap and return zero before this
task can close. The Monday schedule and its 120-second deadline stay unchanged.

The `gp-argo.usd.edu` review remains due November 20. The separate Splat GPU process fault on
`ry-gpu-08.sdsc.optiputer.net` remains due November 22. This review does not extend either
date. Review both before their deadlines. A current successful review cannot prove the next
Monday run will pass after those dates.

## Native validation

The fresh original-template review Job succeeds in 20 seconds under the unchanged 120-second
deadline. It reads the updated ConfigMap and reports no due node or process reviews on November
17 UTC. The CronJob keeps its UID, schedule, script and image. Prometheus records the new
success time, and the critical stale alert clears.

The patch preserves the live profiles, targets, process policy and script bytes. Every
placement exclusion remains in place. This native success qualifies the current review. The
next Monday run remains unproved and still requires the earlier deadline reviews.
