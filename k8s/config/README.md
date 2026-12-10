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
4. Apply the affected workloads with their existing deployment commands.
5. Run `make cluster-nodes-deploy` to refresh the scheduled review inputs.

When removing a profile's final node, remove its hostname expression and marker from each
consumer. For an environment consumer, clear its value and remove the marker. Remove the empty
profile and any unused node record from the registry. Remove a target only when it has no
remaining markers. Empty affinity profiles are rejected because Kubernetes requires values for
`NotIn`.

Temporary retry overrides, such as `SORT_UNSORTED_AVOID_NODES`, remain available. They are
operator inputs and do not change the persistent registry.

## Weekly review

`ihv-cluster-node-review` runs each Monday at 16:00 UTC in `nrp-thingsboard`. Deploy it with
`make cluster-nodes-deploy`. It reads the registry from a data ConfigMap and runs the review
script from the pinned operations image. It needs no Kubernetes API token or cluster
permissions.

The job writes a JSON report to its pod log. It fails when a record is due or overdue. It does
not remove nodes or extend deadlines. Failed runs remain visible through Kubernetes Job status
and the existing CronJob failure monitoring. Two successful and three failed Jobs are kept. Use
`make cluster-nodes-review` to run the same deadline check locally.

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

For step 2, `python -m k8s.nodes.native_probe` copies a live CronJob's Job template to one
standalone Job per held node. Only the node affinity changes, and every container gets env
values that turn off email, Slack, and webhook alerts. Alert state stays in a file in the probe
Pod, not on the live CronJob. A failed command still saves its log. `--container` with
`--command-json` replaces one container's command, for example to import a module without
sending a message. Use it only for a CronJob whose run is read-only or safe to repeat. The
runner saves each Job, its Pods, their events, and logs below `--out`, and writes
`results.json`. It never deletes a probe Job, so the failed-Job sweeper can archive a failure.
It exits with status 1 when a probe fails or a minute-level source CronJob stops scheduling.

```sh
python -m k8s.nodes.native_probe --namespace ihv-cenic --cronjob map-postgis-tls-health \
  --prefix postgistls-probe-ab12cd --node node-a.example --node node-b.example \
  --out tmp/tasks/dev/<task>/probes
```

## Review input and placement

The review ConfigMap contains the registry. Updating that input does not deploy workload
placement. Each affected workload still needs its documented deployment and qualification.
Preserve the maintained exclusions and review dates during synchronization.

The earlier October 10 input update copied all 52 maintained node records and five missing
profiles. Mounted-file hashes and the exact deadline report passed. Its report found three
overdue SAM3 records. That synchronization changed no exclusion or date. See the
[synchronization record](../../tmp/tasks/k8s/monitoring/node-review-config-closeout-2026-10-10.md).

The later October 10 bounded workload review retains all three SAM3 exclusions. The original
CPU dirt segment matches its healthy control. The A10 Jobs cannot obtain GPU admission before
their native deadlines. The review sets October 17 as the next date, with cause unknown. See
the [workload review](../../tmp/tasks/k8s/monitoring/sam3-exclusion-review-2026-10-10.md). The
updated mounted inputs and exact deadline report pass. The weekly schedule remains unchanged.

The October 12 review retains all 48 due exclusions after bounded native controls. Twenty-nine
controls pass. Eighteen reach their deadline, and one sandbox never starts its container. These
results do not qualify the original full workload paths. Each retained record includes its
prior reason and the new evidence. The next review is October 19. The mounted checker passes
with zero due records. See the
[review](../../tmp/tasks/k8s/monitoring/evidence/2026-10-12-alert-node-review.json).

A later October 12 CVAT autoscaler timeout is followed by node self-remediation and
out-of-service quarantine. Add `k8s-haosu-18.sdsc.optiputer.net` only to the autoscaler
profile. Subsequent natural runs pass elsewhere. Preserve its other memberships. Ready=True
alone does not qualify the quarantined node. See the
[scoped record](../../tmp/tasks/k8s/monitoring/evidence/2026-10-12-cvat-autoscaler-node-quarantine.json).
