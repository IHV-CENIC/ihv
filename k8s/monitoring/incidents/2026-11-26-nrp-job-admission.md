# NRP Job admission and resource use

On November 26, 2026, `job.nrp-nautilus.io` denied a server dry run of the Central alert-audit
reader. The reader requests one CPU and 256 MiB of memory. The webhook reported low resource
use for the submitting account and linked to its portal. This denial blocks native verification
of the backups and several other pending Jobs. The separate November 25 webhook outage returned
HTTP 503.

At 16:30 UTC the webhook again denied the Central reader. It also denied a server dry run of
the weekly node reviewer in `nrp-thingsboard`, which requests 100 millicores and 64 MiB. Both
responses named the same account utilization gate. See the
[two dry-run results](../../../tmp/tasks/dev/node-review-1629-20261126-GNePp2/README.md).

The two project namespaces had 61 active Pods with a matching NRP username annotation. Both
named Prometheus replicas supplied at least 55 one-minute samples for 60 of those Pods. The
comparison divided measured CPU rate and memory working set by the live requests.

Fifteen Pods requested more than one CPU or 2 GiB. Both replicas showed that 11 used less than
20% of requested CPU on average. Three used less than 20% of requested memory. These samples
identify candidates for review. The portal violation list and evaluation window still need
confirmation. See the
[NRP cluster policy](https://nrp.ai/documentation/userdocs/start/policies/).

The East seed shows why the current idle period cannot set resources for the whole Job. Its
writer peaked at 1.085 CPU cores earlier in the run and has yet to merge the checksum reports.
West reader slot 0 reached about two cores. An East reader peaked at 1.060 cores. Four readers
reached over 90% of the 2 GiB request in working-set samples.

All six Pods had zero sampled memory limit events. Keep the active seed and its independent
readback in progress.

## Request checks for Kafka, ThingsBoard, and InfluxDB

Both replicas returned three days of five-minute samples. The analysis starts at each current
Pod's start time when the Pod is newer than the query window. Kafka broker 2 reached 1.283 CPU
cores and 2.986 GiB of total memory use. The broker template has a two-core limit after an
earlier readiness failure at one core.

The ThingsBoard core and rule-engine autoscalers target 65% of requested CPU. Lower CPU
requests would lower their scaling threshold. The InfluxDB primary peaked at 0.530 GiB of
working-set memory in this window. Its larger memory budget dates to recovery from repeated
probe and OOM failures. Qualify startup and recovery phases before changing either budget.

The NRP account portal displays a sign-in prompt in the available session.

Use the [NRP account portal](https://nrp.ai/userinfo/) to match the exact Pods before changing
requests. Test any new worker sizing with the complete copy, proof merge, and independent
readback. Repeat the exact native reader dry run to verify admission recovery.

## Admission recovery

At 17:46 UTC the original Central reader specification passed server dry run. Its native Job
finished at 17:47:08 UTC and verified both private versions from the 16:21 UTC backup. The
East-only shared-media reader also passed dry run. The Dagster smoke Job finished on the
published image. Its two Deployment image changes and launcher ConfigMap passed server dry run.
The cause of the earlier utilization denial remains open. See the
[native and dry-run results](../../../tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/README.md).

## Admission denied again at 22:05 UTC

The mirror fixture's dry run received another low-utilization denial. The published portal code
uses per-container 24-hour median CPU and resident memory. Both replicas identify four
candidates with matching Pod ownership annotations. Two Kafka Pods were below the CPU
threshold, and both InfluxDB Pods were below the resident memory threshold. The same replay
finds three candidates before the 17:46 acceptance. Kafka 1 and West seed reader 0 crossed the
CPU threshold before the new denial. Five seed Pods qualify by usage and have matching Job
annotations. The portal uses a separate Job database to determine their account. Its signed-in
list and live settings remain unverified. See the
[paired samples and ownership checks](../../../tmp/tasks/dev/nrp-admission-2207-20261126-gLAfTn/README.md).

## November 27 Pod audit

The 100-millicore reviewer still failed server dry run at 07:01 UTC. The inventory showed 100
running Pods across three project namespaces. All had controllers, and none requested a GPU.
Both replicas provided complete samples for 97 active Pod UIDs.

Kafka brokers 0 and 1 and both InfluxDB Pods again crossed the published thresholds. The East
seed's five readers reserved 10 CPU and 10 GiB while they waited for possible follow-up
assignments. The writer was still merging their first set of reports. The two ThingsBoard
recovery copies also have low memory use and remain in streaming recovery. The account portal
still requires sign-in to confirm the exact violations. See the
[Pod audit](../../../tmp/tasks/dev/pod-utilization-HtYj66pF/README.md).

## November 25 Kueue outage

Both Prometheus replicas recorded 11,912 Job CREATE errors. The raw counter totals match the
Kueue Job webhook HTTP 503 call errors on each API server. The separate account webhook
recorded zero policy rejections in that interval.
[Versioned Kueue webhook chart](https://github.com/kubernetes-sigs/kueue/blob/v0.20.2/charts/kueue/templates/webhook/manifests.yaml).

The Kueue Deployment reported zero available replicas from 12:08:30 to 13:48:30 UTC. Its two
managers recorded 15 exit-137 restarts near failed liveness probes. The project account cannot
read the manager logs or the endpoint history. The cause of the failed probes still needs the
platform records. See the
[Kueue and API server timeline](../../../tmp/tasks/dev/admission-webhook-recheck-20261126-wr86sS/README.md).

Both replicas show zero CPU throttling around all 15 terminations. The largest two-minute CPU
sample was 0.307 cores against a six-core limit. Other Pods continued passing liveness probes
on both nodes. The upstream liveness handler is a ping. Readiness checks the certificate setup
and webhook listener. Confirm the deployment's effective probes and the kubelet HTTP results.
See the
[restart controls](../../../tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/kueue-pressure.md).

- [Pod and replica comparison](../../../tmp/tasks/dev/nrp-admission-account-1533-20261126-cdH2f4/comparison.json)
- [Full seed sample and summary](../../../tmp/tasks/dev/nrp-admission-account-1533-20261126-cdH2f4/summary.json)
- [Three-day workload comparison](../../../tmp/tasks/dev/nrp-sizing-history-1541-20261126-CqjI2b/size-summary.json)
