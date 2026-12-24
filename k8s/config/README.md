# Cluster node exclusions

`cluster-node-exclusions.json` owns the persistent hostname exclusions for IHV workloads.
Profiles preserve the existing workload scopes. Generated YAML remains directly usable with
`kubectl apply`. Marker comments identify the generated lists, including Dagster environment
values inside its ConfigMap. A `# node-exclusions-toml:` marker fills a TOML string array, such
as the CI job Pod hostname list inside the runner's Helm values. `make lint` rejects drift.

Each node has a reason, evidence references, a review deadline, and a last-review date. The
initial records preserve existing exclusions. They do not claim a new health check. Their first
review is due on September 14, 2026. We own these records as the IHV cluster operators.

## Change an exclusion

1. Edit the node record and its profile memberships in `cluster-node-exclusions.json`.
2. Run `make cluster-nodes-sync`.
3. Inspect the generated diff and run `make all`.
4. Run `make cluster-nodes-deploy`. It publishes the registry to the Pods that read it at run
   time, and it refreshes the weekly review.
5. Apply the affected workloads with their existing deployment commands.

When removing a profile's final node, remove its hostname expression and marker from each
consumer. For an environment consumer, clear its value and remove the marker. Remove the empty
profile and any unused node record from the registry. Remove a target only when it has no
remaining markers. Empty affinity profiles are rejected because Kubernetes requires values for
`NotIn`.

Temporary retry overrides, such as `SORT_UNSORTED_AVOID_NODES`, remain available. They are
operator inputs and do not change the persistent registry.

## Node classes

A registry with a `classes` object builds each profile list from the class of each node. Each
class has a `description` and an `avoided_by` scope:

- `all`: every profile avoids the node, for example a node that cannot start containers.
- A list of profiles: those profiles avoid the node, for example the service and monitoring
  profiles for a node with not-Ready minutes.
- `holds`: the node record names the profiles that avoid it in `holds`, for example the one
  workload that failed there.

Each node record then has `classes`, and `holds` when one of its classes uses them.
`load_manifest` builds the lists from the classes. A host that stays in a list keeps its place,
and a new host follows in name order, because each manifest holds the list in order and a
reorder restarts its Pods. `make cluster-nodes-sync` writes the lists to the registry file and
then to the marked manifests. Pods and tests that read the file read the written lists, so
`check` fails when the file differs from its classes.

## Published registry

Dagster code places some Jobs at run time, such as the direct ODM stages and the COLMAP
recovery. The semantic launcher places its SAM3 GPU Jobs with the `sam3-gpu` profile. These
Pods read the registry from ConfigMap `ihv-node-exclusions`, not from their images.
`k8s/nodes/publish_node_exclusions.sh` writes that ConfigMap in `ihv-cenic` and
`nrp-thingsboard`. `make cluster-nodes-deploy` runs it. The script first runs `check` on the
archive, so it stops when a manifest does not match the registry. The ConfigMap holds a gzip
archive, because our ConfigMap file mounts stay below 16 KiB. It also holds
`cluster-node-consumers.json.gz`, the index of live consumers for the weekly drift report.

The Dagster daemon, webserver, and each run and step Pod, and the launcher Pod, mount the
ConfigMap without `subPath`. The `IHV_NODE_EXCLUSIONS_PATH` variable names the mounted file.
Kubelet replaces the file about a minute after a publish, and the next Job placement reads it.
For those Jobs, a registry change needs no image build or restart. A test lists these readers
and checks each mount. It also checks that no image source list stages the registry file. A Pod
without the file stops the placement, so no Job starts without its exclusions. A checkout
without the variable reads `cluster-node-exclusions.json`.

The publish does not change the hostname lists in our manifests, such as the `dagster-runs`,
`dagster-services`, and `dagster-steps` lists in the Dagster manifest. Those lists still need
`sync`, an apply, and the restart that the apply causes.

## Weekly review

`ihv-cluster-node-review` runs each Monday at 16:00 UTC in `nrp-thingsboard`. Deploy it with
`make cluster-nodes-deploy`. Its two containers run from the pinned operations image, and each
reads ConfigMap `ihv-node-exclusions`.

- The `review` container checks the review deadlines. It has no Kubernetes API token.
- The `drift` container compares each live consumer with the registry. It reads the consumer
  index of the publish, and it reads each consumer through the Kubernetes API. Only this
  container mounts an API token. Its ServiceAccount may only get the kinds that the index
  names, through a Role in each namespace with a consumer.

`k8s/nodes/live_drift.py` makes the index and the drift report. A hostname list is a
`kubernetes.io/hostname` `NotIn` list or an `*_AVOID_NODES` value, also in the text of a
ConfigMap. The index gives the profile of each list in each object of the registry targets.

Each container writes a JSON report to its log. The `review` container fails when a record is
due or overdue. The `drift` container names each live list that lacks a host of its registry
profile, or that matches no profile, and does not fail for it. Its report names the profile of
each such list, and the hosts that the live list misses or adds. A list that keeps every host
of its profile and adds more is stricter than the registry. The report names it under
`stricter`. A database Cluster can keep such a list until its next coordinated restart. The
`drift` container fails for a consumer without a live object, which can mean that the index is
older than our manifests, and for a read that fails. The report also names each target that no
lasting object holds, such as Helm values and one-off Jobs, and it does not compare them. To
repair drift, apply the consumer with its documented deployment command, or publish again after
a rename. Neither container removes nodes, extends deadlines, or changes a consumer. Failed
runs remain visible through Kubernetes Job status and the existing CronJob failure monitoring.
Two successful and three failed Jobs are kept. Use `make cluster-nodes-review` to run the
deadline check locally.

An old list is a risk only while a Pod runs on a node that the list should exclude. The alert
`IHVPodOnExcludedNode` fires when one of our Pods runs for 15 minutes on a node that the
current profile of its owner names. It matches each Pod to its owner through the
`created_by_kind` and `created_by_name` labels of `kube_pod_info`. `make cluster-nodes-sync`
writes the rule to
[`cluster-node-placement-alerts.yaml`](../monitoring/cluster-node-placement-alerts.yaml) from
the registry and the consumer index, and `make cluster-nodes-deploy` applies it. The rule does
not cover the Pods of a ConfigMap consumer, such as the Dagster runs, because no Pod names a
ConfigMap as its owner. The rule header names these consumers.

Our restart CronJobs of `proxy`, `hub`, `ihv-purpleair-sync`, `map-dagster-webserver`, and
`map-dagster-daemon` also set each list of their workload to the published registry. They mount
ConfigMap `ihv-node-exclusions`, and [`current_exclusions.py`](../nodes/current_exclusions.py)
gives the JSON Patch operations for each list that differs. The operations go in the restart
patch, or, for the Hub, in the patch that scales it back to one replica. So a registry change
reaches these workloads at their next scheduled restart, at most two days later, without
another rollout. Each replace follows a test of the old value, so the API server refuses the
patch when the workload changed after the read.

For a native diagnostic, copy the live job template's `spec` into a standalone Job. Give it a
unique name in `nrp-thingsboard` and omit CronJob ownership and schedule annotations. This
keeps the diagnostic from advancing the weekly CronJob's last-success time.

```sh
kubectl -n nrp-thingsboard get cronjob ihv-cluster-node-review -o json |
  jq -e --arg name ihv-node-review-diagnostic-YYYYMMDD-hhmm '
    {
      apiVersion: "batch/v1",
      kind: "Job",
      metadata: {name: $name, namespace: .metadata.namespace},
      spec: .spec.jobTemplate.spec
    }
  ' > node-review-diagnostic.json
```

Replace the date and time placeholder in the name before rendering. Keep the pinned image and
registry mount. If the diagnostic wrapper writes a report and exits zero, read the reviewer's
own exit code from the report. To qualify the weekly schedule, verify a Job owned by the
CronJob with the controller's scheduled timestamp and a passing reviewer result.

The schedule checks review deadlines. It does not probe node health or prove that a failure is
repaired. A reviewer must complete these steps for each due node:

1. Inspect the recorded incident evidence, current node conditions, and recent workload
   failures.
2. Run a bounded workload probe for the original failure, including storage, network, or GPU
   access as applicable.
3. Record the result and its evidence reference in the node record.
4. Remove the exclusion only after a successful probe, or set the next review within 30 days.
5. Set `last_reviewed` to the review date and follow the change procedure above.

A Ready node alone does not prove that workload access has recovered. Do not reset deadlines
merely because the weekly job failed.

For step 1, `python -m k8s.nodes.review_time_rule` applies the time rule of the Unstable class
to the records due on one day. A release needs at most 10 not-Ready minutes in seven days and
none in the last 72 hours. The tool reads each not-Ready minute from the public Prometheus at
1-minute steps, and prints each record's count, last minute, and earliest pass time if no new
fault comes. `--out` saves the rows and minutes as evidence. A 1-minute read can miss a shorter
fault. `--state` adds a column with the current state of each node: whether NRP still lists it,
its Ready status, other true conditions such as `CPUFailed`, taints, and a cordon. The public
endpoint spreads reads over Prometheus replicas, and one replica can answer with no series, so
the tool repeats an empty read of a metric that every listed node has.

```sh
python -m k8s.nodes.review_time_rule --due 2026-12-25 --state \
  --out tmp/tasks/dev/<task>/rule.json
```

For step 2, `python -m k8s.nodes.native_probe` copies a live CronJob's Job template to one
standalone Job per held node, with `k8s.jobs.derived_job`. The node affinity changes, and every
container gets env values that turn off email, Slack, and webhook alerts. A copy keeps the Job
and Pod deadlines of the live template. Alert state stays in a file in the probe Pod, not on
the live CronJob. A failed command still saves its log. `--container` with `--command-json`
replaces one container's command, for example to import a module without sending a message. Use
it only for a CronJob whose run is read-only or safe to repeat. `--image REF` sets REF in each
container of its repository, to try a new image in the live template. Without `--node`, one
copy keeps the node affinity of the CronJob. The runner saves each Job, its Pods, their events,
and logs below `--out`, and writes `results.json`. It never deletes a probe Job, so the
failed-Job sweeper can archive a failure. It exits with status 1 when a probe fails or a
minute-level source CronJob stops scheduling.

```sh
python -m k8s.nodes.native_probe --namespace ihv-cenic --cronjob map-postgis-tls-health \
  --prefix postgistls-probe-ab12cd --node node-a.example --node node-b.example \
  --out tmp/tasks/dev/<task>/probes
```

For steps 3 to 5, `python -m k8s.nodes.review_record` writes the decisions of one review from a
JSON file. Each reviewed record is kept with a new reason and review date, trimmed to fewer
holds, or released. A kept or trimmed record gets the prefix
`Retain after <Month> <day> review.`, the evidence path once, and both dates. The command
rewrites only the named records, in the layout that Prettier gives the file, and fails on any
other change or on a registry that does not load. Without `--write` it is a dry run. Then run
`make cluster-nodes-sync`.

```json
{
  "reviewed": "2026-12-25",
  "evidence": "tmp/tasks/dev/<task>/README.md",
  "keep": { "HOST": { "reason": "...", "review_due": "2026-12-29" } },
  "trim": { "HOST": { "reason": "...", "review_due": "2026-12-29", "holds": ["..."] } },
  "release": ["HOST"]
}
```

```sh
python -m k8s.nodes.review_record --decisions tmp/tasks/dev/<task>/decisions.json --write
make cluster-nodes-sync
```

After the publish, `python -m k8s.nodes.sync_live_lists` sets the lists of the live consumers
to the published registry, one object at a time. It reads the two archives of ConfigMap
`ihv-node-exclusions`, or of `--published DIR`. It takes each consumer of the published index
with `--all`, the objects of a drift report with `--drift`, or each
`--target NAMESPACE/KIND/NAME`. For each object it saves the live JSON and the patch below
`--out`, and runs the patch as a server dry run. With `--apply` it sends the patch, and waits
for the rollout, or for the Ready instance Pods of a database cluster, before the next object.
A patch of a Pod template restarts its Pods, so StatefulSets and database clusters stay held
without `--allow-stateful`, which needs our approval. A list in the text of a ConfigMap needs
its manifest. With `--apply` the run stops at the first failure, and each run stops before the
next object when `OUT/STOP` exists. The NRP admission webhooks refuse a Deployment or
StatefulSet patch, also a dry run, while too many of our Pods use a small part of their memory
request. Such a refusal fails the object.

```sh
python -m k8s.nodes.sync_live_lists --out tmp/tasks/dev/<task>/sync-dry --all
python -m k8s.nodes.sync_live_lists --out tmp/tasks/dev/<task>/sync --all --apply
```

## Review input and placement

A publish changes the Dagster Job placement at the next submission. It does not deploy the
placement of our other workloads. Each of them still needs its documented deployment and
qualification. Preserve the maintained exclusions and review dates during synchronization.

The earlier October 10 input update copied all 52 maintained node records and five missing
profiles. Mounted-file hashes and the exact deadline report passed. Its report found three
overdue SAM3 records. That synchronization changed no exclusion or date. See the
[synchronization record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/node-review-config-closeout-2026-10-10.md).

The later October 10 bounded workload review retains all three SAM3 exclusions. The original
CPU dirt segment matches its healthy control. The A10 Jobs cannot obtain GPU admission before
their native deadlines. The review sets October 17 as the next date, with cause unknown. See
the
[workload review](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/sam3-exclusion-review-2026-10-10.md).
The updated mounted inputs and exact deadline report pass. The weekly schedule remains
unchanged.

The October 12 review retains all 48 due exclusions after bounded native controls. Twenty-nine
controls pass. Eighteen reach their deadline, and one sandbox never starts its container. These
results do not qualify the original full workload paths. Each retained record includes its
prior reason and the new evidence. The next review is October 19. The mounted checker passes
with zero due records. See the
[review](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-12-alert-node-review.json).

A later October 12 CVAT autoscaler timeout is followed by node self-remediation and
out-of-service quarantine. Add `k8s-haosu-18.sdsc.optiputer.net` only to the autoscaler
profile. Subsequent natural runs pass elsewhere. Preserve its other memberships. Ready=True
alone does not qualify the quarantined node. See the
[scoped record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-12-cvat-autoscaler-node-quarantine.json).
