# Node exclusion review: October 5, 2026

Retain sixteen exclusions after fresh scheduling checks. All sixteen probes stayed Pending
without node assignment or container startup. Each reported `FailedScheduling`. Review these
nodes again by October 12. The remaining 31 due reviews keep their existing dates and
exclusions. No profile membership or workload placement changed.

## Retain decisions

The initial node and workload inventories were captured at 06:39 Pacific. A second node read
confirmed the blockers after the probes. Ten nodes report Ready=True but have blocking
NoSchedule taints. Six report Ready=Unknown. All probes used normal hostname scheduling, 1 CPU,
2 GiB memory, and a pinned Python image. They had no API token or taint tolerations. These
checks establish current scheduling blocks. They do not reproduce the earlier application
failures or qualify node recovery.

| Node                                   | Ready   | Blocking NoSchedule taints                                                                                                                        |
| -------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bak-hpc1.csub.edu`                    | True    | `nautilus.io/issue=1731`                                                                                                                          |
| `bak-hpc2.csub.edu`                    | True    | `nautilus.io/issue=1731`                                                                                                                          |
| `dtn-sp.testbeds.rnp.br`               | True    | `nautilus.io/issue=1739`                                                                                                                          |
| `hcc-chase-shor-c4705.unl.edu`         | True    | `remediation.medik8s.io/self-node-remediation=`                                                                                                   |
| `k8s-3090-01.usd.edu`                  | True    | `remediation.medik8s.io/self-node-remediation=`                                                                                                   |
| `k8s-chase-ci-02.calit2.optiputer.net` | True    | `remediation.medik8s.io/self-node-remediation=`                                                                                                   |
| `k8s-chase-ci-05.calit2.optiputer.net` | Unknown | `node.kubernetes.io/unreachable=`, `node.kubernetes.io/unschedulable=`                                                                            |
| `k8s-haosu-17.sdsc.optiputer.net`      | Unknown | `nautilus.io/issue=1713`, `remediation.medik8s.io/self-node-remediation=`, `node.kubernetes.io/unreachable=`, `node.kubernetes.io/unschedulable=` |
| `nautilus-ext-gpu01.fullerton.edu`     | True    | `remediation.medik8s.io/self-node-remediation=`                                                                                                   |
| `nautilus02.hsrn.nyu.edu`              | Unknown | `remediation.medik8s.io/self-node-remediation=`, `node.kubernetes.io/unreachable=`, `node.kubernetes.io/unschedulable=`                           |
| `ucsd-nrp.cern.ch`                     | True    | `nautilus.io/reservation=sense`                                                                                                                   |
| `hcc-chase-shor-c4709.unl.edu`         | Unknown | `node.kubernetes.io/unreachable=`                                                                                                                 |
| `k8s-haosu-15.sdsc.optiputer.net`      | True    | `remediation.medik8s.io/self-node-remediation=`                                                                                                   |
| `gpu-01.csusb.edu`                     | True    | `nautilus.io/reservation=csusb`                                                                                                                   |
| `cph-blade12.humboldt.edu`             | Unknown | `nautilus.io/issue=1744`, `node.kubernetes.io/unreachable=`, `node.kubernetes.io/unschedulable=`                                                  |
| `cph-blade16.humboldt.edu`             | Unknown | `nautilus.io/issue=1744`, `node.kubernetes.io/unreachable=`, `node.kubernetes.io/unschedulable=`                                                  |

The
[per-node record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-05-node-review.json)
preserves the prior reasons, review dates, node conditions, Pod identities, and scheduler
messages. Existing workload exclusions stay in place. Each retained record links both review
files.

## West monitoring checks

Read-only probes ran both archive and backup heartbeat checks on
`patternlab.calit2.optiputer.net`, `ry-gpu-15.sdsc.optiputer.net`, and
`ry-gpu-16.sdsc.optiputer.net`. They used each monitor's deployed immutable image, resource
values, and existing token reference. Image policy Always exercised registry resolution. It
does not prove every layer required a fresh download.

All six corrected checks completed with zero exit codes. Each loaded the maintained monitor
module, fetched its authenticated heartbeat, and evaluated freshness under the existing
180-second limit. These commands did not call notification or state-write functions. They had
no Kubernetes API token, SMTP credential reference, or production storage mounts.

Three initial archive probes failed because their older deployed evaluator does not accept
`expected_watchdog_id`. The heartbeat reads completed before that unsupported call. Corrected
probes used the deployed signature and passed. The saved initial errors are harness evidence,
not node failures. The backup probes passed on their first attempt.

These successes establish bounded startup and heartbeat reads on this day. They do not qualify
reference embedding, alert delivery, Dagster active runs, or CVAT imports. Keep the three node
records due until their remaining workload paths pass. The six exact heartbeat results and all
three harness errors are in the per-node record.

## Scoped ConfigMap update

The local registry contains 51 nodes and 40 targets. The deployed registry contains 46 nodes
and 29 targets. Fourteen of the reviewed records already exist in the deployed ConfigMap. The
applied patch changed only those records, with UID and resource-version tests. The other two
reviewed nodes remain in the pending Map recovery profile.

Readback preserves all deployed profiles, target lists, script bytes, and unreviewed records.
Keep the pending SAM profiles, Map recovery profile, and Fresno restore entry under their
separate drift task. Source and deployed review commands both report the same 31 due nodes.
Their exit status remains 1 because those reviews are unfinished. This review does not clear
the scheduled review alert or prove a successful scheduled run.

## Placement and file pause

Normal sensor, backup, and monitoring templates retain their West rules. Regional mirror
constraints remain independent. The October 5 natural reference ingest Job completed on West.
Sync, sorter, and health schedules remain suspended under our requested Pacific file pause.
Successful monitoring probes do not establish filesystem recovery.

Keep the parent placement task in progress until the remaining node reviews and natural sorter
and sync execution checks pass. See the
[placement record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-compute-preference-2026-10-01.md)
and [file winddown](2026-10-04-pacific-cephfs-winddown.md).

Private definitions, logs, inventories, events, cleanup records, and the immutable baseline are
in `/tmp/ihv-west-task-20261005T133947Z/`. No Secret resource was read.

## Deployed payload and final preservation

Job `ihv-node-review-payload-check-20261005` mounted the updated ConfigMap and completed on
`pas.lasv.net.internet2.edu` in West at 07:04:57 Pacific. Its wrapper ran the actual review
command. The native checker exited 1 and reported exactly the expected 31 due nodes. The
wrapper exited zero because that report matched the expected unfinished backlog. This is a
payload check, not a successful natural weekly review.

All 106 claim names and UIDs match the initial two-namespace inventory. Every Deployment,
StatefulSet, and CronJob specification also matches. Exactly fourteen deployed node records
changed. All pending registry drift, unreviewed records, profiles, targets, and script bytes
remain unchanged. The final source registry preserves those sixteen retain decisions.

Normal guarded deletion removed the sixteen blocked probes, nine monitoring Jobs, and the
payload check after evidence capture. Cleanup readback must contain no probe Pod or Job. No
force deletion, taint override, claim change, production rollout, or notification call
occurred.

## Validation and review

All 35 focused registry, ingestion-manifest, and scheduled-monitoring tests passed.
`direnv exec . make lint build test` passed with 4,502 main tests, 148 Dagster tests, and 38
skips. This runs the aggregate checks without the mutating format step. Markdown checks also
passed. No runtime source changed, so separate coverage was not required.

The frozen slice passed both review axes. Standards found no violation or actionable smell.
Intent found no implementation blocker. Its remaining acceptance steps were the scoped
ConfigMap deployment and native payload readback, which now pass. The parent task still retains
the 31 due reviews and paused natural sorter and sync checks.
