---
name: node-review
description:
  Review the due records of our node exclusion registry, which keeps the workloads of IHV and
  mcp off failed nodes. Read the node state and the time rule, probe each hold, record keep,
  trim, or release, publish, and set the live hostname lists. Use when a node record is due,
  when the weekly review CronJob fails, or when we add or release an excluded node.
---

# Node review

`k8s/config/cluster-node-exclusions.json` keeps our workloads off nodes that failed them. Each
record names its holds, the profiles that exclude the node, and a `review_due` date. A review
decides each due record from evidence. Then the decision goes to the manifests, to the
`ihv-node-exclusions` claims, and to the live objects. The section Weekly review of
`k8s/config/README.md` gives the rules of evidence and each tool. Read it before step 1.

The registry lives in the IHV checkout, and `mcp` sits beside it as `../mcp`. The script
`../mcp/scripts/check_node_policy.py` renders the lists of the `mcp` manifests from the
registry, and the lint of `mcp` fails while they differ. `coder` takes no lists.

The evidence goes in `tmp/tasks/dev/node-review-MMDD/README.md`, with times in UTC. Git tracks
nothing under `tmp/`.

Use the tenant account. Check Cluster access in `k8s/README.md`. Set `NRP_CONTEXT` and verify
that the current kubectl context matches it before each live step. Check permissions for each
target first. For each namespace, use
`python3 -m common.io.cluster_access get persistentvolumeclaims -n NS --name ihv-node-exclusions`.
The publisher also checks access to create, get, exec into and delete each temporary writer
Pod. Keep the hold if a required check fails. A denial does not establish node failure or
authorize a change to cluster policy.

## Steps

1. **Scope.** Run
   `python -m k8s.nodes.review_time_rule --due YYYY-MM-DD --state --out tmp/tasks/dev/node-review-MMDD/rule.json`.
   Done when the record gives each due record its not-Ready minutes, its earliest pass, and its
   state. A node that NRP no longer lists, or that shows a fault condition such as `CPUFailed`,
   keeps its record.
2. **Probe.** `python -m k8s.nodes.live_drift index` names the consumers of each profile. For
   each hold of a due record, run `python -m k8s.nodes.native_probe` on the held node with the
   CronJob of that hold, when a copy of its run is read-only or safe to repeat. A hold whose
   workload writes data, pushes an image, or runs a CI job has no safe copy, so it stays. Done
   when each hold has a probe result, or a reason why it has none.
3. **Decide.** For the records of the class `unstable` alone, run
   `python -m k8s.nodes.decision_matrix review --rule RULE.json --evidence README --out FILE`,
   as the section Decision matrix of `k8s/config/README.md` says. Release another record only
   when its node passes the time rule of its class and each hold passed its probe. Trim the
   holds that passed. Keep the other records, with a new `review_due` at most 30 days later. A
   Ready node alone does not show that a workload recovered. Write the decisions file in the
   format of the docstring of `k8s/nodes/review_record.py`. Done when the file names each due
   record once.
4. **Record.** Run `python -m k8s.nodes.review_record --decisions FILE`, read the dry run, and
   run it again with `--write`. Then run `make cluster-nodes-sync`,
   `python -m k8s.nodes.cluster_node_exclusions check`, and
   `.venv/bin/python -m pytest tests/k8s/nodes tests/k8s/monitoring`. A test that names a
   released host gets the new list. For `mcp`, run
   `PYTHONPATH=. .venv/bin/python ../mcp/scripts/check_node_policy.py --write`, and update each
   `mcp` test that names a released host. Done when the check and the tests pass, and the
   script without `--write` exits 0.
5. **Land.** Call the Skill tool with "land" for the registry, synced manifests, tests and our
   record hunks. Repeat for any MCP changes. Verify both checked commits on their respective
   upstream branches. Use a clean detached worktree at the checked IHV SHA for publish and
   sync.
6. **Publish.** Confirm that `git diff HEAD -- k8s/config/cluster-node-exclusions.json` is
   empty. Run `k8s/nodes/publish_node_exclusions.sh`. Verify exit 0, matching `published`
   receipts in the `ihv-cenic` and `nrp-thingsboard` folders and writer cleanup. Record the
   revision and evidence directory. Each namespace switches both archives atomically. After a
   partial publish, stop before sync. Check both claims and receipts for concurrent changes.
   Resolve any conflict. Republish the same checked revision to finish and verify both copies.
7. **Sync.** Replace `DIR` with the verified evidence directory and run
   `python -m k8s.nodes.sync_live_lists --published DIR --out tmp/tasks/dev/node-review-MMDD/sync-dry --all`.
   Without `--published` the tool needs an authorized exec through
   `deployment/map-dagster-daemon` in `ihv-cenic`. Read each line, then run it with `--apply`
   and a new `--out` for approved targets. Done when each object is `current`, `ready`,
   `patched`, `absent`, `held`, or `manual`, and the record names each `held` and `manual`
   object with its next step.
8. **Report.** Give the decisions, the probe results, and the sync results to us in Pacific
   time, and update the TODO item.

## Approvals

- A review alone stops at the recommendations. Within an authorized registry update, steps 1 to
  7 are routine for CronJobs and stateless Deployments. Confirm the push destinations,
  publication and live sync are in scope first.
- A patch of a StatefulSet or a database cluster restarts a database. Ask us before a run with
  `--allow-stateful`. Without it, the object takes the lists at its next coordinated restart.
- Provisioning the dedicated claims and switching readers once require approval. Follow
  Published registry in `k8s/config/README.md`. Check storage and mount availability. Routine
  updates write only to the dedicated claims and need no image build or service restart.
- Publish with `k8s/nodes/publish_node_exclusions.sh`. `make cluster-nodes-deploy` also applies
  the review CronJob, and we run it ourselves.

## Gotchas

- The NRP admission webhooks refuse a Deployment or StatefulSet patch, also a server dry run,
  when too many Pods violate CPU, memory or GPU policy. The sync names such an object `failed`.
  Run the sync again later.
- The restart CronJobs of `proxy`, `hub`, `ihv-purpleair-sync`, and the Dagster webserver and
  daemon set their lists to the published registry at each restart, at most two days later. The
  sync can find them `current`.
- A list in the text of a ConfigMap, such as the Dagster instance settings, or a list that only
  Helm writes, such as the old `ren-gp-argo-01.madren.org` list of `hub`, has no JSON path. The
  sync names it `manual`. Its manifest or a Helm upgrade carries the change.
- `native_probe` turns off email, Slack, and webhook alerts in each copy, and keeps each probe
  Job, so the failed-Job sweeper archives a failure.
- The same webhook can refuse the create of a probe Job. `native_probe` then gives that copy
  the result `Refused` with the error, follows the other copies, and exits 1. A refused copy is
  no evidence about the node. Probe it again later, and keep its hold until a probe runs.
