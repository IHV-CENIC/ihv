# September 10 platform follow-up

All times are UTC. This pass used fresh Kubernetes events, node conditions, Prometheus history,
and twelve disposable Jobs. Each probe had a three-minute deadline, small resource limits, no
API token, and no production volume. Evidence and reusable scripts are in
`tmp/platform-20260910/`. Keep raw object snapshots private.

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

A later same-node pull succeeded without a cache change. Direct registry probes identified the
3,626-byte object as the Linux amd64 manifest:
`sha256:980e5d98958b0918ff1bbb63d5f3e883debe74130ea137d11ac1f8e40a84d6dc`. Its downloaded
length and SHA-256 matched. Three downloads of its 9,888-byte config also matched. This
establishes recovery, but does not identify or repair the earlier transfer fault. Keep the
exclusion pending repeated successful pulls and a node runtime review.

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
not map an individual InfluxDB write to a particular OSD.

Public PV metrics now identify the standby's exact RBD image in pool `rbd`:
`csi-vol-9ac22c1a-2255-4d50-b50b-d09f75d9d0a7`. Its CSI volume handle is
`0001-000f-rook-south-east-0000000000000002-9ac22c1a-2255-4d50-b50b-d09f75d9d0a7`. The image's
two-minute average write latency rose from 0.052 seconds at 06:20 to 20.567 seconds at 06:23
and 23.443 seconds at 06:24. This directly links the standby volume to storage delays during
the 221.790-second index compaction, despite low node-wide I/O pressure. It does not identify
the responsible OSD or prove the duration of an individual application write.

Unlike the OSD metric above, RBD latency uses nanoseconds. Divide the rate of
`ceph_rbd_write_latency_sum` by the rate of `ceph_rbd_write_latency_count`, then by one
billion. The
[Ceph exporter source](https://github.com/ceph/ceph/blob/main/src/pybind/mgr/prometheus/module.py)
defines these units.

The image's reported completed-write counter stayed at 104,381 from 02:16 through 02:47, then
rose to 104,578 at 02:48. Other southeast images also showed little reported progress. This
cannot yet distinguish stalled writes from stale exporter data. The node's `rbd1` device
reported a 46.279-second average completed-write time at 02:48. This supports a storage stall,
but the device-to-image mapping still needs confirmation.

The backup PVC uses the separate `rook-ceph-block` backend:
`pvc-e8c21682-78f7-4525-9dd6-022730578072`. Its CSI volume handle is
`0001-0004-rook-0000000000000001-f4857f39-a586-40c5-8533-7baef4becad4`. Its first mount timed
out on `hcc-nrp-shor-c5226.unl.edu`. During recovery, the second Pod briefly overlapped the
first Pod's attachment, causing a multi-attach event. The next node also reported a mount
timeout before the successful backup. An outstanding CSI operation explains the later `Aborted`
message, but not why the original operation stalled. The central backend also reported
`OSD_NEARFULL`. This alone does not prove it caused the mount timeout.

Platform work: inspect RBD/CSI stage-operation logs on both backup nodes for 16:19-16:25, and
slow-operation histories for the listed southeast OSDs from 02:00-07:30. Identify the standby
image's placement groups and exporter freshness before changing storage. Preserve all volumes
and replicas. This account cannot list PVs or read `rook-south-east` Pod logs.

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

Historical `kube_cronjob_info` confirms `Allow` during the gap. A fresh API watch from 17:37:19
to 17:41:11 captured all five expected Jobs from 17:37 through 17:41. Their creation delays
were zero seconds except for the 17:40 Job, which was four seconds late. The gap did not recur
during this watch. Absence from historical metrics alone cannot prove that creation failed.

The Kubernetes v1.33.8 controller requeues failures, including status-update errors. See the
[versioned controller source](https://github.com/kubernetes/kubernetes/blob/v1.33.8/pkg/controller/cronjob/cronjob_controllerv2.go).
IHV writes alert state with a metadata-only annotation patch. The patch does not overwrite
CronJob status. Annotation contention remains an unproven hypothesis, so no state backend or
schedule deadline was changed.

The remaining question is whether these four Jobs were absent or omitted from metric history.
The CronJob's historical events and controller logs are unavailable to this account. Get
controller/audit records for `nrp-thingsboard/ihv-chirpstack-archive-deadman` at 03:50-03:57,
12:11-12:18, and September 9 21:21-21:29. Check creation, status-update conflicts, admission
responses, and workqueue retries. Do not claim a scheduler-capacity fault, extend application
deadlines, or weaken freshness alerts without that evidence.

## Deployment and validation

All new exclusions have a September 17 review date. The registry owns the generated lists. The
five affected CronJob policies and weekly review inputs are deployed separately from
application code and secrets. The existing backup exclusion remains unchanged.

Fresh scheduled dead-man, email, and autoscaler checks succeeded after deployment. Weather.gov
Job `29817675` completed at 17:19:02. All twelve probe Jobs and their Pods were removed after
capture. The temporary local API proxy was stopped. The registry and five live CronJob affinity
specifications match.

The event pass also found repeated CVAT worker liveness timeouts. A direct annotation-worker
probe returned success in 9.413 seconds, close to its ten-second limit. This is a separate open
probe-cost investigation. No CVAT liveness limit was changed or node fault inferred from it.

The 44 focused checks passed. After correcting the remaining stale exclusion expectation, the
full authoritative command completed successfully:

```sh
INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all
```

This passed formatting, lint, type checks, the build, 3,157 main tests, and 122 Dagster tests.
The log is `tmp/platform-20260910/deeper/make-all.log`. The final incident edits also passed
Markdown checks. `git diff --check` passed.

## October 10 worker investigation disposition

The
[October 10 investigation closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/cvat-investigations-closeout-2026-10-10.md)
supersedes the open probe-cost wording. Current workers use a 60-second limit, and a bounded
annotation-worker probe passes. Preserve the historical trace and reopen for new probe timeouts
or related restart increases. No limit changes in this closeout.

## Diagnostic commands

The `k8s/diagnostics/platform/` scripts ran this pass. Commit `4c176d03` holds them. They read
and wrote the `tmp/platform-20260910/` evidence:

- `probes.py`, `probe-variants.py`, `create-dns-path.py`, and
  `deeper/create-transfer-comparison.py` created the disposable probe Jobs. `dns-path-probe.py`
  and `deeper/image-transfer.py` were programs that those Jobs ran.
- `collect-probes.py`, `summarize.py`, and `deeper/watch-schedule.py` collected the probe Pods,
  warning events, node state, and dead-man scheduling.
- `mitigate.py` added four node exclusions to `k8s/config/cluster-node-exclusions.json`. It
  added those nodes to the `monitoring` profile, and three of them to the `cvat-autoscaler` and
  `dagster-health` profiles. It also created a `weather-gov` profile and added a node exclusion
  to `sensors/thingsboard/k8s/weather-gov-observation-sync.yaml`.
- `deploy.py` applied the node affinity from the manifest of each of five CronJobs, and
  `verify-live.py` compared them with their manifests.

For a new Ceph and DNS probe, use `k8s/diagnostics/cron_alerts/probe.py`. Change node
exclusions with `k8s/nodes/cluster_node_exclusions.py`.
