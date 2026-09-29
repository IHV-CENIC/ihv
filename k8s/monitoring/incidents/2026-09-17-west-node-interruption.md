# West node interruption review

## Evidence and limits

Saved namespace events place the JavaScript Pod on `nautilus-ext-gpu01.fullerton.edu` at
02:54:04 UTC on September 16. It received NodeNotReady at 02:57:58 UTC. The rule-engine Pod
received the same event one second later. Replacement JavaScript startup occurred on
`chi-dgx-node01.csuchico.edu` at 02:59:50 UTC. Taint eviction and ConfigMap registration
failures followed on the affected node.

These events establish the interruption and replacement, not the underlying node cause. The
September 17 namespace-event readback contains no matching recurrence. Current tenant
permissions deny direct node reads. No elevated identity or administrator action was used.
Existing exclusions remain unchanged. The saved events are in
`/tmp/ihv-west-services-20260915/events-after-eviction.json`.

Reopen the node diagnosis on a natural recurrence. Capture namespace events, affected Pod UIDs,
termination states, placement, and application logs before cleanup. Correlate available
monitoring data with those timestamps. Do not infer node repair from replacement readiness.

## September 28 transition check

A later node-list readback shows `Ready=True` with a transition at 23:05:04 UTC on
September 28. Network, GPU, and NVRM conditions also reported recovery near that time. One
intermediate list showed a remediation `NoSchedule` taint; a later list did not. Current Pod
snapshots in both IHV tenant namespaces contain no Pod on the node. Their event snapshots
contain no matching node-specific event for this transition. These records show another state
change but do not identify a tenant workload interruption or its node-side cause. Keep the
original incident open and capture Pod evidence if a future IHV workload is affected.

## September 28 field-capture interruption

A later namespace-event snapshot found a live IHV workload on the node. Pod
`map-field-capture-api-74fbc97d57-fcjjb` started its migration and API containers on
`nautilus-ext-gpu01.fullerton.edu` at 23:29 UTC. It received `NodeNotReady` at 23:35:22 UTC.
The taint eviction controller marked it for deletion at 23:37:24 UTC. Replacement Pod
`map-field-capture-api-74fbc97d57-6dsb5` started on `pas.jack.net.internet2.edu` at 23:37 UTC.
The Deployment became available at 23:37:54 UTC. Its replacement Pod is now Ready, and its
current API log has successful `/healthz` responses. These records show workload interruption
and replacement recovery. They do not establish the effect on user requests.

An event for another field-capture Pod, `map-field-capture-api-74fbc97d57-qtkt4`, reports a
`FailedKillPod` at 23:34:13 UTC. Calico could not delete its sandbox network because a request
to the Kubernetes service IP `10.96.0.1:443` timed out. This is a node-network cleanup symptom,
not a proven cause of the Ready transitions. Both old Pods were gone before this capture, so
their termination states and application logs are unavailable. Cluster-wide node events are not
readable with the tenant identity.

A node-list snapshot shows another `Ready=True` transition at 00:22:38 UTC on September 29. The
remediation `NoSchedule` taint was still present on the next readback. The normal probe
template does not tolerate that taint, so no probe Job was launched. The node cause remains
open. Retain its monitoring, Dagster health and steps, CVAT autoscaler, and weather-gov
exclusions. Recheck each path after node stability returns; review by October 1. The event,
node, replacement Pod, Deployment, and current log snapshots are in
`/tmp/ihv-sections-1-2-20260928/node-review/`.

Both review axes passed. We deployed the retained node record. The live ConfigMap matches the
local registry byte for byte with SHA-256
`6fdccccaa00fae7ddae38dbdfec9249387aff49dc16777138324a2c44e823a9c`. The review CronJob and
Prometheus rule were unchanged. The deployed registry has 15 due records.

## JavaScript availability repair

The live HPA allowed one JavaScript replica despite the Deployment's declared two replicas.
Live readback confirmed one desired and one ready replica. The Pod template had no host-spread
constraint. This configuration left no second executor when that host became unavailable.

The HPA minimum is now two. The Pod template uses the existing core and rule-engine pattern:
hostname topology spreading, maximum skew one, and `DoNotSchedule`. West remains a preference.
This protects placement across available host domains. It does not establish regional failover
or guarantee availability when only one eligible host remains. See the
[Kubernetes scheduling documentation](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/).

The regression failed on the old HPA minimum and passed after the change. All 25 focused
native-manifest tests passed. The live HPA scaled to two before the template rollout. Both
replacement Pods are ready with zero restarts on separate Fullerton hosts:
`nautilus-it-cpu06.fullerton.edu` and `nautilus-it-cpu05.fullerton.edu`. Both joined
`js-executor-group`, received separate partition assignments, and loaded scripts. Rollout
rebalance messages ended with successful group joins at 06:42:15 UTC on September 17. The
Deployment UID is unchanged. Its specification differs only in replica count and host
spreading. The full gate passed 4,001 main tests and 145 Dagster tests. Semantic review is in
progress. Evidence is in `/tmp/ihv-west-interruption-20260917/`.
