# Dagster diagnostics

Run these commands from the repository root with `map/.venv/bin/python`.

`python -m ingestion.dagster.diagnostics.admitted_queue.preflight` previews an isolated S3
admission fixture. Set `--lock-prefix` to select its key prefix. Every invocation adds a UUID
so the fixture uses a fresh key. `--apply` runs admission, delayed-worker rejection, and
terminal cleanup checks against live storage. The fixture uses an ephemeral Dagster instance
and restores the lock-key environment override when it finishes.

`PYTHONPATH=. map/.venv/bin/python ingestion/dagster/diagnostics/lock_clocks/requeue-report.py --run-id RUN_ID`
inspects the selected run in the configured Dagster instance. It reports an existing active run
or previews regeneration parameters. Add `--apply` to submit through GraphQL. Select `--url`,
`--location`, and `--repository` for another deployment.

## Instance selection

`instance_configmap.py` finds the instance ConfigMap from the `dagster.yaml` mounts of both
active Deployments, and it requires the exact expected name before any read of the ConfigMap.
An unused ConfigMap volume does not select the instance. Missing mounts, remapped keys,
conflicting consumers, and a different expected name stop the selection. The alert and
admission release helpers that used it are gone. `image_pins update` now writes the Dagster
pins. The October 10
[selection record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-instance-selection-2026-10-10.md)
records the read-only qualification.
