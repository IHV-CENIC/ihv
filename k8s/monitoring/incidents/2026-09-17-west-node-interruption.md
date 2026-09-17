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
