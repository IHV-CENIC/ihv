# One live reference for node exclusions, December 21

On December 21 we asked for one live reference for all consumers. Then a registry change would
need no restart of each consumer. That day, 19 live objects lacked the
`service-01.nrp.mghpcc.org` exclusion, and `ihv-cluster-node-review` failed for them.

## Routes that namespace access closes

| Route                                        | Result on NRP                                                  |
| -------------------------------------------- | -------------------------------------------------------------- |
| A label or taint on each excluded node       | `patch nodes` is forbidden                                     |
| Our own mutating webhook                     | `MutatingWebhookConfiguration` is cluster-scoped and forbidden |
| A Kyverno namespace `Policy`                 | Kyverno is not installed                                       |
| A Gatekeeper mutator (`Assign`, `ModifySet`) | NRP runs Gatekeeper, but its mutators are cluster-scoped       |

## Route that works: scheduling gates

A Pod created with a scheduling gate waits as `SchedulingGated`. While it waits, the API lets a
client add node affinity terms, but not change the terms that exist. When the gate goes, the
scheduler places the Pod, and its affinity is then fixed. Our namespace can watch, patch, and
update Pods in `ihv-cenic` and `nrp-thingsboard`, and the server runs v1.35.12.

The [probe](gate-probe.log) at 00:23 UTC on December 22 used one `pause` Pod,
[gate-probe.yaml](gate-probe.yaml):

| Step                                         | Result                                                    |
| -------------------------------------------- | --------------------------------------------------------- |
| Create the Pod with the gate and a West term | `Pending`, reason `SchedulingGated`                       |
| Add a `kubernetes.io/hostname NotIn` term    | Accepted                                                  |
| Change the West term to `us-east`            | Refused: only additions are allowed                       |
| Remove the gate                              | Scheduled on `fiona-dtn-1.calit2.uci.edu` with both terms |
| Add a term after the gate is gone            | Refused: the spec is fixed                                |

Gatekeeper did not block the gate. We deleted the Pod at 00:24 UTC.
[Final spec](gate-probe-final.yaml)

## Design

- One ConfigMap holds the host list of each profile. `make cluster-nodes-sync` writes it from
  `k8s/config/cluster-node-exclusions.json`. Today it writes each marked list the same way.
- Each consumer that can carry it gets, one time, a gate and a label that names its profiles,
  and loses its static hostname list. This is one rollout per consumer, and it can ride on each
  consumer's next normal apply.
- A small controller in our namespace watches gated Pods. For each one, it adds one `NotIn`
  term with the union of the named profiles to every node selector term, then removes the gate.
  Its code ships in an image, and the ConfigMap holds parameters only.
- After that, a registry change is one ConfigMap apply. No consumer template changes, so no
  rollout starts and no drift appears. Each new Pod gets the current list.
- The node review then checks the ConfigMap against the registry, and lists running Pods on an
  excluded host as information.

## Limits

- A running Pod on a newly excluded host stays there until it restarts. Today's static lists
  have the same limit.
- Operator-built Pods cannot carry a gate: CloudNativePG, the Zalando TimescaleDB, and Helm
  charts without a Pod-spec hook. They keep static lists and today's drift check. Three of the
  19 objects in the December 21 drift are database clusters.
- The gate fails closed. While the controller is down, a new Pod of a gated consumer waits, and
  so does a Pod that a node failure moves. We would run two controller replicas with a `Lease`.
  Their own Pods would have no gate and a static list. An alert would fire on a Pod gated for
  more than 2 minutes.
- Each manifest no longer shows its effective host list. The ConfigMap and the registry do.

## Deploy, December 22

On December 22 we chose two parts that need no new controller: (A) an alert on the node that
each Pod runs on, and (B) restart CronJobs that set the current lists. The scheduling gate
stays a later option. All times are UTC.

### A: placement alert

- At 04:57, `make cluster-nodes-deploy` ran from a clean worktree at `2ea160611`. It published
  both ConfigMaps `ihv-node-exclusions` and created PrometheusRule
  `ihv-node-exclusion-placement` in `nrp-thingsboard`. [Log](deploy/deploy.log)
- Pipeline 99373 published
  `ihv-operations@sha256:d848c258fde21d47f67e57016d222291bdf1e2b78c5130c43eb1fd65bee67b49`. We
  pinned it in `k8s/monitoring/cluster-node-review.yaml` and applied the CronJob at 05:05.
- Job `ihv-cluster-node-review-1222` passed. It checked 81 consumers and found no drift, no
  absent consumer, and no review due. [Log](deploy/review-job.log)

### B: restart CronJobs

API pipeline 99376 at `0419ab22f` published
`ihv-failure-runtime@sha256:94a67d782a00c8b562c4bf441e0dc25bcbd149f12fdc07b0ced312414bd9af7e`.
Of its inputs, only `k8s/nodes/current_exclusions.py`,
`k8s/nodes/restart_with_current_exclusions.sh`, `k8s/nodes/live_drift.py`, and the Dockerfile
changed after `f58b4a4bc`, the source of `c4ffff29`.

The probes in [runtime/probes/](runtime/probes/) turn off every alert channel. They ran from
05:32 to 05:36.

| Probe                               | Result                                                                                                                                                                                                          |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bash, `wrapper-race-probe-94a6`     | The same lines as on `c4ffff29`. 200 failure runs left 0 temp files. [Log](runtime/probes/bash-94a6-log.txt)                                                                                                    |
| rclone, `keys-probe-rclone-94a6`    | The command saw no S3 key and got `TERM`, and the delete took 7 s. The bundle holds the same four files as on `c4ffff29`. [Readback](runtime/probes/rclone-94a6-readback.txt)                                   |
| Python, `keys-probe-python-94a6`    | The command saw no S3 key and got `TERM`, and the delete took 14 s. The bundle holds the same four files with the same sizes as on `c4ffff29`. [Readback](runtime/probes/python-94a6-readback.txt)              |
| Archive, `archive-probe-94a6`       | One sweep from the CronJob template, without its owner, archived 2 dead-man Jobs and completed. [Log](runtime/probes/archive-94a6-log.txt)                                                                      |
| Exclusions, `exclusions-probe-94a6` | A Job from the `jhub-proxy-restart` template read Deployment `proxy` through `k8s.nodes.current_exclusions` and printed `[]`: 0 lists to set. It patched nothing. [Log](runtime/probes/exclusions-94a6-log.txt) |

So `94a67d78` qualifies, and `QUALIFIED_RUNTIME_IMAGE` names it.

- `image_pins update` moved 40 references in 31 files. The image and node tests passed 456.
  [Pins](runtime/rollout/pins-update.txt) [Tests](runtime/receipts/rollout-image-tests.txt)
- From 05:39:52, [apply_runtime_pin.py](runtime/rollout/apply_runtime_pin.py) applied 26
  CronJobs and the Deployment `ihv-purpleair-sync`, each after `kubectl diff` showed only its
  image lines. The Deployment rolled to `k8s-chase-ci-07.calit2.optiputer.net`.
  [Report](runtime/rollout/report.txt) [Applies](runtime/rollout/apply.txt)
- The script held `jhub-proxy-restart`, `jhub-hub-restart`, `ihv-purpleair-sync-restart`, and
  `map-dagster-restart`, because they also take change B. Their diffs showed only the B lines:
  the restart step, the `/registry` mount, the ConfigMap volume, and the image. We applied the
  four files by 05:41:25. Their Roles and ServiceAccounts stayed unchanged.
  [Diffs](runtime/rollout/) [Applies](runtime/rollout/restart-apply.txt)
- At 05:41:43, `kubectl set image` moved the init container of `ihv-sort-unsorted-nightly`. A
  server dry run showed only that image line. [Log](runtime/rollout/sorter-set-image.log)
- The same script then applied `ihv-mcp-restart` and `qdrant-restart` from `mcp` commit
  `0d62083`. [Applies](runtime/rollout/mcp-apply.txt)

After the applies, 36 live objects run `94a67d78`, and none runs `c4ffff29`.
[Live](runtime/rollout/live-after.txt)
