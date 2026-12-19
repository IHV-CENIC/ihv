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
