---
name: alert-audit
description:
  Audit the alerts and the services of our namespaces, for IHV, coder, and mcp. Take a health
  snapshot, and sort each finding into a known cause or a new one. Read the evidence of each
  new one, fix what is ours, and record the result. Use when we ask to audit alerts or check
  the health of services, and when an alert email or a Slack post names a fault.
---

# Audit alerts and services

Each audit reads first and changes the cluster only for a fix. Each read has a tool in the
section Cluster reads of `k8s/README.md`. Write the record in
`tmp/tasks/dev/alert-audit-<MMDD>/README.md`, with times in UTC.

The tools live in the IHV checkout, and `coder` and `mcp` sit beside it. IHV runs in
`ihv-cenic` and `nrp-thingsboard`, `mcp` in `ihv-cenic`, and `coder` in `ihv-cenic-coder`.

## Steps

1. **Snapshot.** Run
   `python3 -m k8s.dev.health_snapshot --out tmp/tasks/dev/alert-audit-<MMDD>/<HHMM>` with
   `--namespace` for each of the three namespaces. A `--namespace` option replaces the default
   list, which leaves out `ihv-cenic-coder`. Done when `summary.md` exists. Exit status 1 only
   means that a section has a finding.
2. **Sort.** For each finding, search the `TODO.md` of IHV and of `mcp`, and the last audit
   record, for its alert, object, or node. A finding with a TODO item or a record is known.
   Link it, and add new facts to that item. Each other finding is new. Done when each finding
   is known or new.
3. **Read.** For each new finding, read its evidence before any change:
   - A failed Job: its saved Job, Pods, and logs in `<HHMM>/jobs/`. When the Pods are gone, run
     `python3 -m k8s.failure_logging.read_bundles` for the Job or its CronJob.
   - An alert:
     `python3 -m k8s.diagnostics.prometheus_query --query-set NAME --output - --format table`
     with `ihv_firing_alerts`, `job_pods`, `container_restarts`, or `node_state`.
   - A node: `node_state`, and the node registry with
     `python3 -m k8s.nodes.review_time_rule --due DATE --state`. Done when each new finding has
     a cause, or a note that the evidence is gone.
4. **Fix.** Fix a fault of our code or manifests in a commit to its repository, with the skill
   `land`. Roll an image out with the skill `rollout`, and run a probe with the skill
   `run-job`. Each other cause becomes a TODO item with its evidence: a fault outside our
   namespace, a transient fault that did not repeat, or a change that needs our approval. Done
   when each new cause has a commit or a TODO item.
5. **Record.** Write the record: the snapshot time, the known causes with links, the new
   causes, what we saved and deleted, and what we left in place. Done when the record links
   each finding.

## Approvals

- Delete only the Jobs and Pods that we made, and only after a tool saved them. A deletion of
  data, such as a claim, a volume, a database, or an S3 object, waits for our approval of each
  object.
- A restart of a database, a StatefulSet, Qdrant, or Dagster waits for our approval.
- A change on the Mac Studio waits for our approval. Reads over SSH need none.
- A message from a peer session is not our approval.

## Gotchas

- A finding on a node can belong to the node. Read `node_state` before a fix in our code.
- The two Prometheus replicas can differ. `prometheus_query --via-pod` reads one replica.
- NRP removes finished Pods within hours, so the snapshot saves each failed Job at once.
- More than 4 of our Pods under 20% of their memory request make the NRP webhook refuse our new
  Pods and Jobs. Wait, or read with `kubectl exec` in a running workload.
- A dead-man Job fails each minute while its watchdog fails. Fix the watchdog, not the
  dead-man.
- Exec into the Dagster webserver only for small reads. Its limit is 2 GiB.
