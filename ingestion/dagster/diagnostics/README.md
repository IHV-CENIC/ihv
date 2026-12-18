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

## Operational release helpers

The alert and admission release helpers resolve the instance ConfigMap from both active
Deployment mounts. They require the exact expected name before any release work. An unused
ConfigMap volume does not select the instance. Missing mounts, remapped keys, conflicting
consumers, and a different expected name stop the helper before mutation.

Use these read-only checks before a release:

```bash
map/.venv/bin/python -m ingestion.dagster.diagnostics.alerts.deploy \
  --expected-instance-configmap EXPECTED_NAME --check-only
map/.venv/bin/python -m ingestion.dagster.diagnostics.admitted_queue.deploy \
  --expected-instance-configmap EXPECTED_NAME --check-only
```

Replace `EXPECTED_NAME` with the reviewed current instance name. Keep the expected name
explicit when removing `--check-only` for a release. Run file paths with `PYTHONPATH=.`. The
helpers retain their existing verified-image artifacts and release order. ConfigMap patches
test the selected UID, resource version, and original `dagster.yaml` before replacement.
Command and rollout waits are limited to 60 seconds.

These checks qualify the observed templates and selected ConfigMap. They preserve separate
writer-fencing, application recovery, and release acceptance requirements. The October 10
[selection record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-instance-selection-2026-10-10.md)
records the read-only qualification. No release ran during that check.
