# September 16 node-review evidence audit

Observed at 03:34 UTC on September 17, which was September 16 in Los Angeles.

## Current result

The deployed checker returned exit 1 with 30 due records for September 16. The same payload
returned exit 1 with 40 due records for September 17 UTC. Ten existing review dates became due
at midnight UTC. No review dates were changed.

The CronJob uses `0 16 * * 1` in `Etc/UTC`. Its last scheduled time is September 14 at 16:00
UTC. Its last successful time is September 7 at 16:00:22 UTC. The next scheduled run is
September 21 at 16:00 UTC. No review Jobs remain. No Pod or event remains for Job
`ihv-cluster-node-review-29823360`.

The current payload reproduces the overdue-review failure. It cannot reproduce the historical
container execution without the missing logs and termination state. The historical cause
remains unknown. The previous Prometheus evidence establishes that the Job started and failed.
See the [previous investigation](2026-09-15-health-and-alert-reconciliation.md).

## Registry drift

The deployed script matches the maintained script. The deployed registry omits the maintained
`map-postgis-existing` profile, its `gp-engine.usd.edu` record, and six Map/CVAT render
targets. The missing node record is due September 22. It does not explain the 30 overdue
records. The maintained workload exclusion check passes. No deployment or placement policy was
changed.

Reconcile this drift with the pending exclusion review. Verify deployed ConfigMap contents
after synchronization. Keep the `gp-engine.usd.edu` review requirement.

## Evidence gaps for the original 30 records

All 30 records have no `last_reviewed` date. Their evidence lists point to workload manifests.
Those manifests establish configured avoidance, but they do not establish the original failure.
A hostname search across `k8s/monitoring/incidents/*.md` found matches for only two nodes. This
search does not establish that evidence is absent from Git history or other records.

The table records discovery status, not completed retain/remove decisions. Keep existing policy
pending incident-history review and appropriate tenant workload checks. Do not advance dates
based on this search.

| Node                                   | Incident-note evidence                                                       | Review status |
| -------------------------------------- | ---------------------------------------------------------------------------- | ------------- |
| `bak-hpc1.csub.edu`                    | No hostname match in incident notes                                          | Pending       |
| `bak-hpc2.csub.edu`                    | No hostname match in incident notes                                          | Pending       |
| `dtn-sp.testbeds.rnp.br`               | DNS path evidence and a successful CVAT Job; neither proves Dagster recovery | Pending       |
| `gpn-cisco1-nautilus.greatplains.net`  | No hostname match in incident notes                                          | Pending       |
| `gpn-cisco2-nautilus.greatplains.net`  | No hostname match in incident notes                                          | Pending       |
| `gpn-fiona-mizzou-7.rnet.missouri.edu` | No hostname match in incident notes                                          | Pending       |
| `gpu-17.nrp.mghpcc.org`                | No hostname match in incident notes                                          | Pending       |
| `hcc-nrp-shor-c5834.unl.edu`           | No hostname match in incident notes                                          | Pending       |
| `hpc-nrp-g1.nmsu.edu`                  | No hostname match in incident notes                                          | Pending       |
| `k8s-3090-01.clemson.edu`              | PostGIS crash recovery; no monitoring-exclusion cause                        | Pending       |
| `k8s-3090-01.usd.edu`                  | No hostname match in incident notes                                          | Pending       |
| `k8s-a100-01.suncorridor.org`          | No hostname match in incident notes                                          | Pending       |
| `k8s-chase-ci-02.calit2.optiputer.net` | No hostname match in incident notes                                          | Pending       |
| `k8s-chase-ci-05.calit2.optiputer.net` | No hostname match in incident notes                                          | Pending       |
| `k8s-haosu-17.sdsc.optiputer.net`      | No hostname match in incident notes                                          | Pending       |
| `k8s-haosu-18.sdsc.optiputer.net`      | No hostname match in incident notes                                          | Pending       |
| `k8s-haosu-23.sdsc.optiputer.net`      | No hostname match in incident notes                                          | Pending       |
| `msu-nrp.aglt2.org`                    | No hostname match in incident notes                                          | Pending       |
| `nautilus-it-gpu05.fullerton.edu`      | No hostname match in incident notes                                          | Pending       |
| `nautilus-it-gpu06.fullerton.edu`      | No hostname match in incident notes                                          | Pending       |
| `nautilus01.hsrn.nyu.edu`              | No hostname match in incident notes                                          | Pending       |
| `nautilus02.hsrn.nyu.edu`              | No hostname match in incident notes                                          | Pending       |
| `nrp-c11.nysernet.org`                 | No hostname match in incident notes                                          | Pending       |
| `nrp-c17.nysernet.org`                 | No hostname match in incident notes                                          | Pending       |
| `pas.hart2.net.internet2.edu`          | No hostname match in incident notes                                          | Pending       |
| `pas.loui.net.internet2.edu`           | No hostname match in incident notes                                          | Pending       |
| `pas.pitt.net.internet2.edu`           | No hostname match in incident notes                                          | Pending       |
| `ren-gp-argo-01.madren.org`            | No hostname match in incident notes                                          | Pending       |
| `ry-gpu-16.sdsc.optiputer.net`         | No hostname match in incident notes                                          | Pending       |
| `ucsd-nrp.cern.ch`                     | No hostname match in incident notes                                          | Pending       |

The Brazil DNS evidence isolates a path from Northwestern to a CoreDNS endpoint. It does not
prove a node-wide failure in Brazil. See the
[September 10 follow-up](2026-09-10-platform-followup.md). The later successful Brazil CVAT Job
does not validate Dagster workloads or their storage paths. The Clemson PostGIS recovery does
not validate monitoring workloads. See the
[September 12 investigation](2026-09-12-alert-investigation.md).

## Remaining verification

Complete the evidence-based exclusion review, including the ten records newly due September 17.
Synchronize the maintained registry and deployed review ConfigMap after recording decisions.
Verify the September 21 scheduled run and retain its logs and termination state. A manually
triggered success would not verify the scheduled controller path.

Evidence is stored in `/tmp/ihv-node-review-task-20260916/`. The directory contains the initial
diff, live objects, both dated checker reports, and the per-node incident search index. No
runtime code changed, so no new regression test was added.

## Validation scope

The registry consistency check and scoped prose checks passed. The checker replay correctly
returned exit 1 for outstanding reviews. These results do not establish node recovery. Semantic
code review was skipped because this slice changes evidence records only. It does not change
runtime code, exclusion decisions, or deployed configuration.

`direnv exec . make lint` passed its earlier checks, including all three Mypy groups. Its final
prose check failed on the pre-existing em dash in
[sensor-data-summary.txt](../../../tmp/tasks/sensors/evidence/sensor-data-summary.txt). The
separate TODO item already tracks that unrelated file. It was left unchanged. The new incident
note passed Markdown validation with the repository configuration.
