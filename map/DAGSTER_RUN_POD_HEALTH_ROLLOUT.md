# Dagster run-pod health CronJob rollout

Rolled out the separate `map-dagster-run-pod-health` manifest in `ihv-cenic` on September
24, 2026. The CronJob was already healthy; this rollout updates its pinned operations and
failure-runtime images and the Python wrapper path.

## Review before apply

The live diff changed the operations image, failure-runtime image, runtime copy command, Python
module path, and `PYTHONPATH`. It did not change the schedule, alert owner, node exclusions,
selectors, resource bounds, failure policy, or service account. The live CronJob had completed
its 06:10 UTC run before the apply. The server dry run accepted the separate manifest, and 16
focused manifest, health-analysis, and failure-wrapper tests passed.

I pulled both exact image digests. The operations image contains the executable
`/map-health/check_dagster_run_pods.sh` and its Python analyzers. The failure-runtime image
contains `k8s.run_with_python_failure_logging`. Running the manifest's
`cp -R /opt/ihv-runtime/. /runtime/` command into an empty volume made the wrapper importable
with `PYTHONPATH=/runtime`, matching the main container's `/scripts` mount.

## Live result

Applied only `ingestion/dagster/k8s/dagster-run-pod-health.yaml`. The CronJob generation
advanced from 34 to 35. A post-apply `kubectl diff` returned no changes. Its 06:20 UTC
scheduled Job `map-dagster-run-pod-health-29837180` succeeded. The init container ran
failure-runtime digest
`sha256:97e52aa3487d8d65736c04cfc3f5b16022abc8572f5f5652839d99d500ae3113`, and the main
container ran operations digest
`sha256:b80d693ee0aedba30bfa5150baf24cb582b3685b08eabf7d068e36dfc327dbe6`. Both exited 0. The
health log reported zero active Dagster run Pods and no launcher health issues. The CronJob's
last successful time advanced to 06:20:15 UTC. Its alert state remained OK, and the older
failed Job remained in failure history. Kubernetes retained the new success under the
configured one-success history limit.

Before and after CronJob and Job snapshots, plus the reviewed live diff, are in
`tmp/dagster-health-rollout-20260924/`. This successful check verifies the new image and
wrapper wiring on the scheduled path. It did not exercise a deliberately failing Dagster run
Pod.
