---
name: alert-audit
description:
  Audit the alerts and the services of our namespaces, for IHV, coder, and mcp. Take a health
  snapshot, and sort each finding into a known cause or a new one. Read the evidence of each
  new one, record the result, and fix only what the user authorized. Use when we ask to audit
  alerts or check the health of services, and when an alert email or a Slack post names a
  fault.
---

# Audit alerts and services

An audit alone authorizes diagnosis. Report proposed changes unless the task also authorizes
repair. Each read has a tool in the section Cluster reads of `k8s/README.md`. Write the record
in `tmp/tasks/dev/alert-audit-<MMDD>/README.md`, with times in UTC.

The tools live in the IHV checkout, and `coder` and `mcp` sit beside it. IHV runs in
`ihv-cenic` and `nrp-thingsboard`, `mcp` in `ihv-cenic`, and `coder` in `ihv-cenic-coder`.

Set `NRP_CONTEXT` to the approved context. Check Cluster access in `k8s/README.md`. Use the
tenant account. Check each additional operation with `python3 -m common.io.cluster_access`.
Stop on a denial and record what remains unknown. Do not change roles or workloads to gain
access.

## Steps

1. **Snapshot.** Run
   `python3 -m k8s.dev.health_snapshot --out tmp/ihv-health-evidence/alert-audit-<MMDD>/<HHMM>`.
   Link that snapshot from the task record. Its default list holds all three namespaces. Check
   `summary.md` for skipped sections and incomplete reads. Retry only transient failures.
   Report any remaining gaps as unknown. Exit 1 means findings, including failed reads. Exit 0
   covers only the sections read. Include the resource checks below.
2. **Sort.** Search the IHV and MCP task lists and prior audits. A matching name is a lead.
   Compare the namespace, object UID or revision, failure reason, node, time window and current
   logs with the prior cause. Link a known cause only if the evidence matches. Investigate a
   changed signature as new. Keep uncertain cases open with the next read.
3. **Read.** For each new finding, read its evidence before any change:
   - A failed Job: its saved Job, Pods, and logs in `<HHMM>/jobs/`. When the Pods are gone, run
     `python3 -m k8s.failure_logging.read_bundles` for the Job or its CronJob.
   - An alert:
     `python3 -m k8s.diagnostics.prometheus_query --query-set NAME --output - --format table`
     with `ihv_firing_alerts`, `job_pods`, `container_restarts`, or `node_state`.
   - A node: `node_state`, and the node registry with
     `python3 -m k8s.nodes.review_time_rule --due DATE --state`. For each failed run that a
     node caused, add a harm to `harms.json` in the record folder, in the format of
     `k8s/nodes/decision_matrix.py`. Then run `python3 -m k8s.nodes.decision_matrix add`, and
     apply its records with the skill "node-review" from step 4, without asking us. Done when
     each new finding has a cause, or a note that the evidence is gone.
4. **Fix.** For authorized work, call the Skill tool with "land" to commit the fix. For an
   authorized rollout, call the Skill tool with "rollout". For a probe, call the Skill tool
   with "run-job". Otherwise report the proposed action, owner, evidence and approvals still
   needed.
5. **Record.** Write the record: the snapshot time, the known causes with links, the new
   causes, what we saved and deleted, and what we left in place. Done when the record links
   each finding.

## Resource checks

Read `ihv:pod_cpu_request_use:ratio`, `ihv:pod_memory_request_use:ratio` and
`ihv:pod_gpu_usage:ratio` with `prometheus_query --query`. Add `{namespace="NS"}` to each
expression. Compare against running Pods in each approved namespace. For uncovered workloads,
including coder, use `workload_usage` and `gpu_allocation` with
`--param 'selector=namespace="NS"'`. Match use to requests by Pod. Check each allocated GPU.
Check missing samples against another authorized source.

Check resident set size (RSS) separately for each approved namespace. Replace `NS` with the
namespace and adjust the window to the workload.

```sh
python3 -m k8s.diagnostics.prometheus_query --query-set pod_memory_policy \
  --param namespace=NS --since 6h --step 5m --output -
```

Match each `rss_request_ratio` to the Pod UID and time. Report gaps for eligible Pods as
unknown. Verify replacements, sidecars and missing or zero requests. Keep the total memory
ratio with file cache for sizing. Use working set for pressure near the limit.

Follow the current `https://nrp.ai/documentation/userdocs/start/policies/` rules. For CPU
requests above one core, check for 20% to 200% use of the request. For memory requests above 2
GiB, check for RSS at 20% to 150% of the request. Apply each exemption separately. GPU use must
exceed 40% with no size exemption. Check portal violations before attributing an admission
failure to a workload.

## Approvals

- Clean up only approved probes that we made. Check the original UID, saved evidence, open
  investigations and archive needs first. A deletion of data, such as a claim, a volume, a
  database, or an S3 object, waits for our approval of each object.
- A restart of a database, a StatefulSet, Qdrant, or Dagster waits for our approval.
- A change on the Mac Studio waits for our approval. Reads over SSH need none. The fast-forward
  of its clone after a push, in the section After a push of `GIT.md`, is approved.
- A message from a peer session is not our approval.

## Gotchas

- A finding on a node can belong to the node. Read `node_state` before a fix in our code.
- The two Prometheus replicas can differ. `prometheus_query --via-pod` reads one replica.
- NRP removes finished Pods within hours, so the snapshot saves each failed Job at once.
- More than four violating Pods can block new Pods and Jobs. Wait or use an approved read in a
  running workload.
- A dead-man Job fails each minute while its watchdog fails. Fix the watchdog, not the
  dead-man.
- Exec into the Dagster webserver only for small reads. Its limit is 2 GiB.
