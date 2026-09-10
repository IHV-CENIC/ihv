# September 10 platform follow-up

All times are UTC. This pass used fresh Kubernetes events, node conditions, Prometheus history,
and nine disposable Jobs. Each probe had a three-minute deadline, small resource limits, no API
token, and no production volume. Evidence and reusable scripts are in `tmp/platform-20260910/`.
Keep raw object snapshots private.

## Confirmed image failure

The exact backup image reproduced `ImagePullBackOff` on `hcc-nrp-shor-c5930.unl.edu` at 17:09:

```text
short read: expected 3626 bytes but got 512: unexpected EOF
```

Image: `postgres:16.9@sha256:ddfe3e8713e3ee5b8f286082cb12512488dfbf3f5a1ecb0b74a42e6055af0a5f`.
The same image and `postgres --version` command completed on `nrp-c15.nysernet.org`. Both
probes used `imagePullPolicy: Always`. This isolates the failure from backup SQL and volume
mounting. It does not distinguish a damaged local content cache from the node's image transfer
path. A same-digest `mirror.gcr.io` probe also failed to start within its deadline. No image
source was changed in production. The existing backup node exclusion remains.

Platform work: inspect kubelet/containerd pull logs and content metadata on the Nebraska node
for this digest. Verify the source and downloaded object length before a targeted cache repair.
Do not clear the node's entire image store. Repeat the saved pull probe after repair.

## Confirmed DNS and network failure

On `starlightdtn108.scidmz.northwestern.edu`, the normal resolver probe failed 28 of 82 checks.
The checks included 80 internal/external DNS lookups and two TCP connections. The TCP-DNS
variant failed 9 of 26 checks. The control on `nrp-c15.nysernet.org` passed all 26 checks, with
its slowest lookup taking 0.283 seconds. Failed lookups on Northwestern took about five seconds
and returned `EAI_AGAIN`. Both internal Kubernetes names and external names failed.

The Pod resolver uses `10.96.0.10` with `ndots:5`. Forcing TCP DNS did not repair it. A
separate 16:19:32 event records Calico timing out while connecting to API Service
`10.96.0.1:443`. A direct connection to that API address passed during the later probe. These
results establish an intermittent node network problem, not a permanent hostname or
application-token error. They do not identify the failing network hop or prove that CoreDNS
itself is faulty.

A second pair of probes sent the same DNS question directly to all 16 CoreDNS endpoints and the
Service address. Each probe made 102 checks across UDP and TCP. Northwestern failed all six
checks to `10.244.182.140` and one UDP Service check. It passed the other 95 checks. The
control node passed all 102 checks. The failed endpoint belongs to `coredns-674b8bbfcf-ffp8w`
on `dtn-sp.testbeds.rnp.br`, whose host IP is `200.133.254.245`. This isolates a failing path
from Northwestern to the Brazil CoreDNS endpoint. It does not prove which route, firewall, or
tunnel causes the loss.

The monitoring profile now excludes this node. Platform work: inspect node routes, Calico
state, conntrack, and DNS traffic to `10.96.0.10` around 05:24, 16:19, and 17:09-17:12. Trace
traffic from `starlightdtn108.scidmz.northwestern.edu` to the Brazil endpoint. Repeat both
resolver variants after repair. Keep the exclusion until they pass consistently.

## Runtime and node instability

| Node                               | Direct evidence                                                                                                                                                                              | Action                                                                                                                           |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `nautilus-ext-gpu01.fullerton.edu` | Four IHV Jobs received containerd socket connection refusal at 16:15. The node reports GPU fallen off the bus and active NVRM RPC faults. Its boot-time metric changed 21 times in 24 hours. | Platform self-node-remediation already tainted the node. Added scoped monitor, CVAT, Dagster-health, and Weather.gov exclusions. |
| `hcc-prp-c5038.unl.edu`            | Runtime EOF errors affected Dagster health at 16:21 and two monitors at 16:36. The boot-time metric changed seven times in 24 hours.                                                         | Added monitor, CVAT, and Dagster-health exclusions.                                                                              |
| `hcc-chase-shor-c4709.unl.edu`     | At 16:52, the email Job could not find `/usr/local/nvidia/toolkit/nvidia-container-runtime`. CVAT received a runtime EOF.                                                                    | A later small runtime probe completed. Retain scoped exclusions pending a stability review.                                      |

These are container startup failures after placement. More application runtime would not fix
them. Boot-time changes are observed metric changes, not a complete reboot audit. Platform
operators must inspect node remediation and runtime installation logs before declaring repair.
Fullerton was already excluded from Dagster steps. These findings also support further node
investigation of the earlier lost step.

## Storage evidence

The standby PVC uses `rook-ceph-block-south-east`: `pvc-f4b56b3e-ffce-43df-9308-ef2511e6b3d1`.
Its Pod runs on `nrp-c16.nysernet.org`. At 02:34-02:39, this node's I/O full-stall rate was
0.6185-0.6456, including 0.6456 at 02:37, when the replication write timed out. Node CPU
pressure was much lower. The standby used about 0.01 CPU during that window. No CPU or memory
sizing change was made in this pass.

The `rook-south-east` backend reports intermittent `SLOW_OPS`. Its aggregate two-minute write
latency reached 17.48 seconds at 05:37. Selected OSD two-minute averages reached these values:

| OSD      | Exporter host       | Time  | Write latency, seconds |
| -------- | ------------------- | ----- | ---------------------: |
| `osd.50` | `dtn.365dc.sox.net` | 04:37 |                 285.86 |
| `osd.42` | `dtn.365dc.sox.net` | 05:08 |                 271.33 |
| `osd.8`  | `sdmz-dtn.sox.net`  | 05:09 |                 286.93 |
| `osd.15` | `sdmz-dtn.sox.net`  | 05:09 |                 266.07 |

The averages use the rate of `ceph_osd_op_w_latency_sum` divided by the rate of
`ceph_osd_op_w_latency_count`, following the
[Ceph monitoring metric convention](https://docs.ceph.com/en/latest/monitoring/). Low operation
counts can produce large short-window averages. These are measured backend stalls, but they do
not map an individual InfluxDB write to a particular OSD. At 06:19-06:24, node I/O pressure was
low. The separate 221.790-second index compaction therefore still needs a storage-operation
trace. It must not be assigned the 02:37 cause without proof.

The backup PVC uses the separate `rook-ceph-block` backend:
`pvc-e8c21682-78f7-4525-9dd6-022730578072`. Its first mount timed out on
`hcc-nrp-shor-c5226.unl.edu`. During recovery, the second Pod briefly overlapped the first
Pod's attachment, causing a multi-attach event. The next node also reported a mount timeout
before the successful backup. An outstanding CSI operation explains the later `Aborted`
message, but not why the original operation stalled. The central backend also reported
`OSD_NEARFULL`. This alone does not prove it caused the mount timeout.

Platform work: inspect RBD/CSI stage-operation logs on both backup nodes for 16:19-16:25, and
slow-operation histories for the listed southeast OSDs from 02:00-07:30. Identify the standby
image's placement groups before changing storage. Preserve all volumes and replicas. This
account cannot list PVs or read `rook-south-east` Pod logs.

## Scheduling gap remains open

The 03:51 Job did exist: `ihv-chirpstack-archive-deadman-29816871`, created at 03:51:00 and
placed on `cph-blade15.humboldt.edu`. Prometheus recorded it as Running and Succeeded. No Job
creation metric was found for 03:52-03:55. Job `29816876` was created at 03:56:44. This refines
the earlier missing-Pod observation. The whole 03:51-03:56 interval was not absent.

The CronJob was not suspended. It uses `concurrencyPolicy: Allow`. Kube-state-metrics stayed
up, and the CronJob controller queue depth stayed zero in the sampled window. Its longest
running processor peaked at 0.022 seconds. Another minute-based CronJob continued to schedule.
Controller-wide API metrics showed conflicts, but no 429 or 5xx increase in the window. Those
metrics do not identify which object conflicted.

The remaining question is why this CronJob missed four schedules. Its historical events and
controller logs are unavailable to this account. Get controller/audit records for
`nrp-thingsboard/ihv-chirpstack-archive-deadman` at 03:50-03:57, 12:11-12:18, and September 9
21:21-21:29. Check creation, status-update conflicts, admission responses, and workqueue
retries. Do not claim a scheduler-capacity fault, extend application deadlines, or weaken
freshness alerts without that evidence.

## Deployment and validation

All new exclusions have a September 17 review date. The registry owns the generated lists. The
five affected CronJob policies and weekly review inputs are deployed separately from
application code and secrets. The existing backup exclusion remains unchanged.

Fresh scheduled dead-man, email, and autoscaler checks succeeded after deployment. Weather.gov
Job `29817675` completed at 17:19:02. All nine probe Jobs and their Pods were removed after
capture. The registry and five live CronJob affinity specifications match.

The event pass also found repeated CVAT worker liveness timeouts. A direct annotation-worker
probe returned success in 9.413 seconds, close to its ten-second limit. This is a separate open
probe-cost investigation. No CVAT liveness limit was changed or node fault inferred from it.

The 44 focused checks passed. `make all` passed formatting, lint, type checks, the build, and
3,157 main tests. Its Dagster phase caught one more test that retained the old exclusion list.
After that test-only correction, `make test-dagster` passed all 122 tests, and Ruff checks
passed for the changed test. The full aggregate command was not repeated after that correction.
The new incident record passed Markdown and prose checks. `git diff --check` passed.
