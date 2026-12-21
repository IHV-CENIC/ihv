# Alert fixes, December 21

We approved four fixes from the
[recheck at 22:45](../alert-audit-1219/README.md#recheck-at-2245-on-december-21) at 23:01.
Times are UTC.

## Drill PDB

`label-studio-postgres-drill-1220` is hibernated, so its PDB
`label-studio-postgres-drill-1220-primary` had no available Pod, and
`KubePdbNotEnoughHealthyPods` fired. At 23:01:04 a JSON patch with a resource-version test set
`spec.enablePDB` from `true` to `false`, as on the four other hibernated clusters. The operator
removed the PDB. The cluster stays hibernated with no Pod, and its claim
`label-studio-postgres-drill-1220-1` keeps UID `53546844-953c-4d8e-bccb-9e8ebc2deea1`, 2 GiB,
`Bound`. The drill manifest
[restore-drill.yaml](../../yolo/label-studio-pilot-1220/restore-drill.yaml) now sets the same
value. [Before](drill/cluster-before.yaml) [After](drill/after.txt)

## Cleanup

From 23:01:49 to 23:01:58 we deleted 8 failed Jobs and the CI build Pod of project 6066. Each
delete ran only when the live UID matched the saved UID. Their Job and Pod YAML and logs are in
[failed/](../alert-audit-1219/recheck-1221-2245/failed/). [Targets](cleanup/targets.tsv)
[Delete log](cleanup/delete.log)

We kept `trial-aug7-bnorth-edge-1221`, which belongs to the ODM heading trial, and the two node
review Jobs, which hold the drift evidence.

## kvrocks

`cvat-kvrocks-0` restarted 6 times on `ucm-fiona01.ucmerced.edu`, which the `core-services`
profile excludes. The kvrocks block of `vision/cvat/k8s/cvat-values.yaml` had only the West
region rule, and no `node-consumer` line named the StatefulSet. So the sync did not write its
list, and the weekly review did not read it.

- The kvrocks affinity now has the West rule and a `core-services` list. A `node-consumer` line
  names `apps/v1 StatefulSet ihv-cenic/cvat-kvrocks`. `make cluster-nodes-sync` filled the 11
  hosts and added `cvat-kvrocks` to the review Role. A second sync wrote nothing, and the
  consumer index has 63 consumers.
- We did not run `helm upgrade`. It would also roll the CVAT server and ClickHouse to their
  pending `service-01` lists, which wait for our choice in `TODO.md`.
- At 23:02:59 a JSON patch with a resource-version test and an affinity test set the live
  StatefulSet affinity to the rendered value. A server dry run passed first. `cvat-kvrocks-0`
  was ready at 23:03:50 on `k8s-chase-ci-01.calit2.optiputer.net`. Its claim
  `cvat-kvrocks-data-cvat-kvrocks-0` keeps UID `dd368c29-b8cc-49c2-ae88-dddb911a4535`, 20 GiB.
  kvrocks answered `PONG`, the CVAT API answered 200, and no CVAT backend Pod logged a cache
  error. [Patch](kvrocks/patch.json) [Checks](kvrocks/verify.txt)
- `kubectl diff` of `k8s/monitoring/cluster-node-review.yaml` showed only the Role line, and we
  applied it. The review account can read the StatefulSet. [Diff](kvrocks/review-diff.txt)

Checks: the registry check, the resource ratio check, and 249 tests of `tests/k8s/nodes` and
the CVAT tests passed. [Receipts](receipts/)

## Archive retry

One time-out or reset failed four `ihv-failed-job-archive` runs on December 21. The upload code
retries a reset or a TLS EOF, but not a 60 s time-out. The Kubernetes reads have no retry. The
dead-man keeps 3 failed Jobs, so a Job that one run missed was gone before the next run.

`archive_jobs` now gives a Job that a transient error stopped one more attempt after the other
Jobs of its namespace. A transient error is a time-out, a connection error, a TLS EOF, or HTTP
429, 500, 502, 503, or 504 from S3 or Kubernetes. A namespace listing gets the same one more
attempt. Each retry follows a 5 s pause. No retry starts after 420 s, half of the 840 s Pod
deadline. Only the errors left after the retries fail the run.

- Red: 16 new tests failed, because the module had no retry. [Red](receipts/d-red.txt)
- Green: the 44 tests of `test_archive_failed_jobs.py` passed, and a manifest test keeps the
  retry time at or below half of the Pod deadline. [Green](receipts/d-green.txt)
- `ruff format`, `ruff check`, and `make mypy` passed. The tests of
  `tests/k8s/failure_logging`, `tests/k8s/images`, and `tests/k8s/monitoring` passed 988.
  [Wider](receipts/d-wider.txt)
- Only the archive CronJob runs this module, so the focused tests cover its reach.
- Review: the standards review found one blocker. The new manifest test read the manifest
  without `manifest_resource`, and we fixed it. We also fixed the docstring order of the
  attempts, added ids and a case for a listing that fails twice, and renamed `_transient` to
  `_is_transient`. The intent review found no blocker. Its question about the error types is
  closed: `KubernetesServiceAccountClient` wraps only HTTP errors, and Python 3.14 makes
  `socket.timeout` a `TimeoutError`. After the fixes, 47 tests passed.
  [Green](receipts/d-green-review.txt)
