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
4. Commit the checked changes. Follow [Published registry](#published-registry) to publish the
   checked revision. Use `make cluster-nodes-deploy` only when the review and monitoring
   deployment is also in scope.
5. Apply the affected static lists with the approved deployment commands.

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

## Decision matrix

A node record comes from fixed rules, not from a case-by-case ask, our rule of January 2, 2027.
[`decision_matrix.py`](../nodes/decision_matrix.py) applies them, and a record that it gives
goes live without our approval: publish, then set the lists of CronJobs and stateless
Deployments. A StatefulSet or a database still waits for our approval of its restart.

A triage of a failed run writes `harms.json` beside its record in `tmp/tasks/<area>/<task>/`,
with one harm for each failed run of our Pods that it traced to a node. The docstring of the
module gives the format and the kinds of harm. A harm counts when it falls in the last seven
days and outside planned work. Planned work is a planned reboot or an NRP cordon window, and
the 15 minutes after it. Harms of one node less than 10 minutes apart count once. Harms at
three or more sites within 15 minutes are a cluster event, not a node fault. The zone label of
each node gives its site.

| Row           | Counted harms in seven days                          | Class      | Review  |
| ------------- | ---------------------------------------------------- | ---------- | ------- |
| `issue`       | NRP tainted, cordoned, or removed the node           | `unusable` | 7 days  |
| `unreachable` | a probe on the node failed again to reach a service  | `unusable` | 14 days |
| `gpu`         | the GPU or its driver failed                         | `gpu`      | 30 days |
| `repeated`    | 2 or more node harms: runtime, network, or not Ready | `unstable` | 7 days  |
| `single`      | 1 node harm, a cause that we cannot yet place        | `unstable` | 3 days  |
| `workload`    | one workload failed twice while others passed        | `workload` | 14 days |

A host takes each row that it matches, and `unusable` covers `unstable`. A host without a
record gets one with the earliest review of its rows. A host with a record gets the classes
that it lacks, and the earlier of the two review dates. A host that already has each class
keeps its record as it is.

The review of a record of the class `unstable` alone needs no probe. The record goes when its
node passes the time rule and has no counted harm since its last review. Else it stays for
twice its last period, at most 30 days. A record with another class keeps the probe review of
[Weekly review](#weekly-review).

```sh
python -m k8s.nodes.decision_matrix add --evidence tmp/tasks/dev/<task>/README.md \
  --out tmp/tasks/dev/<task>/decisions.json
python -m k8s.nodes.decision_matrix review --rule tmp/tasks/dev/<task>/rule.json \
  --evidence tmp/tasks/dev/<task>/README.md --out tmp/tasks/dev/<task>/review.json
python -m k8s.nodes.review_record --decisions tmp/tasks/dev/<task>/decisions.json --write
```

Without `--harms`, the command reads each `tmp/tasks/*/*/harms.json`. Without `--nodes`, it
reads the zone labels with `kubectl get nodes`. The report names each harm that it left out,
and why.

## Published registry

Dagster places Jobs for direct ODM and COLMAP recovery. The semantic launcher places SAM3 GPU
Jobs. Each placement reads the current exclusion list from a read-only directory on the
`ihv-node-exclusions` claim. A routine publish changes the next placement without an image
build or service restart. A missing registry stops placement. A checkout without
`IHV_NODE_EXCLUSIONS_PATH` reads `cluster-node-exclusions.json`.

### Prepare the claims and switch readers once

1. Confirm approval to provision storage and switch the workloads. Check the tenant identity,
   both namespaces and [cluster access](../README.md#cluster-access). Set `NRP_CONTEXT` to the
   reviewed current context. Check permission to create claims before provisioning.
2. Provision [the dedicated claims](cluster-node-claims.yaml) once. Each namespace, `ihv-cenic`
   and `nrp-thingsboard`, needs its own 1 GiB `ReadWriteMany` claim on `rook-cephfs`. Confirm
   the name, owner label `app.kubernetes.io/managed-by=ihv-node-publisher` and `Bound` state.
   Keep unrelated files and workloads off these claims.
3. Publish and verify both copies before switching a reader. Apply the approved workload
   manifests, including the Dagster launcher settings, then check readiness and mounted files.
   Moving an existing Deployment to a different volume requires a rollout. Keep the previous
   source available until its last reader has switched.
4. Check storage availability when a Pod cannot start or read the list. Mount the directory
   read-only at both the volume and container, without `subPath`. Job placement keeps
   `IHV_NODE_EXCLUSIONS_PATH=/etc/ihv/node-exclusions/cluster-node-exclusions.json.gz`. Review
   and restart Jobs use `/registry`.

### Publish a checked update

Run [the publisher](../nodes/publish_node_exclusions.sh) from a clean checkout of the checked
commit. It takes the registry, targets and tools from one Git revision and checks the generated
lists. To validate locally, run `k8s/nodes/publish_node_exclusions.sh --export NEW_FOLDER`.
This writes two local archives and makes no cluster change.

For an approved publish, run `k8s/nodes/publish_node_exclusions.sh` without arguments. Keep the
printed revision and evidence directory under `tmp/tasks/dev/node-publish/`. In both namespaces
[the publisher](../nodes/publish_registry.py) checks the dedicated claim and access to read it,
create, get and delete its writer Pod, and use `pods/exec`. Resolve a refusal before retrying.

Each temporary writer stages and verifies `cluster-node-exclusions.json.gz` and
`cluster-node-consumers.json.gz` together. Only the publisher writes to the claims. Both copies
must pass before the first switch. A single rename of
[the current link](../nodes/registry_files.py) switches both paths atomically within one
namespace. The previous generation stays on disk. Each writer checks the published bytes.
Verify matching `published` receipts in the two namespace folders and successful writer
cleanup.

A failure can leave the namespaces on different generations. Stop before live sync. Inspect the
`previous` and `published` receipts, check both claims and confirm writer cleanup. If a
different publisher has advanced the registry, reconcile the revisions first. Otherwise
republish the same checked commit after recovery. Verify both receipts and readbacks again.

The host lists in manifests, including `dagster-runs`, `dagster-services` and `dagster-steps`,
still require synchronization and an approved apply. A Pod template change can restart Pods.

## Weekly review

`ihv-cluster-node-review` runs each Monday at 16:00 UTC in `nrp-thingsboard`. Deploy it with
`make cluster-nodes-deploy`. Its two containers run from the pinned operations image, and each
reads the `ihv-node-exclusions` claim at `/registry`.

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

A workload without a list is a risk too. The alert `IHVOwnerWithoutNodeList` fires when a
Deployment, StatefulSet, DaemonSet, or CronJob in our namespaces exists for 1 hour without a
registry list. The consumer index names each owner with a list, and
[`node-coverage-exceptions.json`](node-coverage-exceptions.json) names each known owner without
one, with the reason. `make cluster-nodes-sync` writes the rule to
[`cluster-node-coverage-alerts.yaml`](../monitoring/cluster-node-coverage-alerts.yaml), and
`make cluster-nodes-deploy` applies it. The sync stops when an exception names an owner that
the index also names, so remove the exception when its owner gets a list. The rule reads the
`*_created` series of kube-state-metrics, so it needs no read access to the objects. A one-off
Job or Pod has no durable owner, and the rule leaves it out.

Reserved nodes need no list. NRP taints each node that it reserves for a group with
`nautilus.io/reservation=<group>:NoSchedule`, and the taint keeps every Pod off the node unless
the Pod tolerates it. None of our workloads tolerates it:
`tests/k8s/nodes/test_reservation_tolerations.py` fails on a tracked manifest that does. The
alert `IHVPodOnReservedNode`, in the same rule file, fires when one of our Pods runs for 15
minutes on a reserved node anyway, for example after a live patch added a toleration. On
December 29, 2026, the InfluxDB primary and standby ran on nodes of the `osdf` and `csuf`
groups that way.

Our restart CronJobs of `proxy`, `hub`, `ihv-purpleair-sync`, `map-dagster-webserver`, and
`map-dagster-daemon` also set each list of their workload to the published registry. They mount
the `ihv-node-exclusions` claim at `/registry`.
[`current_exclusions.py`](../nodes/current_exclusions.py) gives the JSON Patch operations for
each list that differs. The operations go in the restart patch, or, for the Hub, in the patch
that scales it back to one replica. So a registry change reaches these workloads at their next
scheduled restart, at most two days later, without another rollout. Each replace follows a test
of the old value, so the API server refuses the patch when the workload changed after the read.
A replaced list keeps the place of each host that stays and adds new hosts in name order, as
`make cluster-nodes-sync` does in the manifests. A live list that missed a sync can still hold
the hosts of its manifest in another order, because the manifest added them in more than one
sync. A list order changes no scheduling, so `python3 -m k8s.images.apply_image_pin` gives each
such list its live order before the diff, and the reorder does not hold an image rollout.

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

For a node with image pull stalls, `k8s.nodes.pull_path_probe` in the failure runtime times
each step of a pull: DNS, TCP, and TLS to each registry, the token, the manifest, and the
download of the largest layer of a pinned image by second, with its redirect host. Our GitLab
registry sends blobs to `s3-west.nrp-nautilus.io`, and Docker Hub to CloudFront. Both images
share the same 15.7 MB base layer, so a node downloads one blob over two paths. A download
without a byte for 15 s stalls. Run it in a copy of a read-only CronJob on each node, and on a
few control nodes:

```sh
python -m k8s.nodes.native_probe --namespace ihv-cenic --cronjob ihv-failed-job-archive \
  --prefix pullpath-probe-ab12cd --node node-a.example --node control-b.example \
  --container archive --command-json '["python3", "-m", "k8s.nodes.pull_path_probe"]' \
  --out tmp/tasks/dev/<task>/pull-path
```

Each Pod log is one JSON document. A probe exits 1 when a step fails or a download stalls. A
probe whose own image pull stalls is evidence too: its events keep the kubelet error.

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

After both namespaces pass verification, `python -m k8s.nodes.sync_live_lists` sets the lists
of live consumers one object at a time. By default it reads both archives through
`kubectl exec` on `deployment/map-dagster-daemon` in `ihv-cenic`. Check access before the read.
To use the verified publisher output instead, pass `--published DIR` with its evidence
directory. For `--apply`, both publication receipts must match the archives. A local export
alone supports a dry run.

The command takes each consumer of the published index with `--all`, the objects of a drift
report with `--drift`, or each `--target NAMESPACE/KIND/NAME`. For each object it saves the
live JSON and the patch below `--out`, and runs the patch as a server dry run. With `--apply`
it sends the patch, and waits for the rollout, or for the Ready instance Pods of a database
cluster, before the next object. A patch of a Pod template restarts its Pods, so StatefulSets
and database clusters stay held without `--allow-stateful`, which needs our approval. A list in
the text of a ConfigMap needs its manifest. With `--apply` the run stops at the first failure,
and each run stops before the next object when `OUT/STOP` exists. The NRP admission webhooks
refuse a Deployment or StatefulSet patch, also a dry run, while too many of our Pods use a
small part of their memory request. Such a refusal fails the object.

```sh
python -m k8s.nodes.sync_live_lists --out tmp/tasks/dev/<task>/sync-dry --all
python -m k8s.nodes.sync_live_lists --out tmp/tasks/dev/<task>/sync --all --apply
```

## Review input and placement

A publish changes Dagster and SAM3 placement at the next submission. Workloads with static
hostname lists still need their documented deployment and qualification. Preserve the
maintained exclusions and review dates during synchronization.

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
