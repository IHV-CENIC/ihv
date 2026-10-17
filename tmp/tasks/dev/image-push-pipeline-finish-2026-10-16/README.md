# Finish the review image pipeline

## Status

The pipeline is active on protected `main`. Default-branch publication and unchanged-image
reuse pass on runner 2458. Cancellation and timeout cleanup also pass. No application image is
deployed. The 26-image matrix passes GitLab simulation. Operations is the live end-to-end
qualification image.

Activation commit `b325031b7ed4737510fdad1b853e36600bc0a91e` starts from remote
`44e35d269269620b202ac816680ddc862db3cccb`. Unrelated local commits and alert-review edits
remain outside the published slice. The local baseline is
`8bc35fae536977f8ed519e2335511998211f46db`.

## Build lifecycle

`dev/image_build_lifecycle.py` owns CI build identity, overlap checks, and reconciliation. The
planner records the native Job name before submission. All five builder entrypoints accept that
explicit name through the shared helper. Their ordinary names remain the default.

The CI cleanup step captures recent native logs before setting an unfinished build's deadline
to one second. It checks the Job UID before the patch. It then requires a terminal Job and no
active owned Pods. The Job and receipt remain available. A failed query or unsettled build does
not count as success. The next publication refuses to start while an earlier build from this
project remains unfinished. Image reuse requires no new build.

The CI script timeout leaves time for cleanup and artifacts. A hard runner failure can prevent
cleanup. The next publication's inventory check still blocks an overlapping native build. The
original native Job must be reconciled before retrying publication.

The optional `REVIEW_IMAGE_FILTER` selects one catalog image for a controlled push. Without
that filter, the pipeline retains all 26 image jobs. Registry content tags still decide which
images need a build. Push options keep qualification settings local to each push.

## Default-branch acceptance

| Check                       | Result                                                                      |
| --------------------------- | --------------------------------------------------------------------------- |
| First protected `main` push | Pipeline 89459 succeeds and publishes Operations.                           |
| Separate unchanged push     | Pipeline 89460 succeeds and reuses the same input hash and digest.          |
| Native publication Job      | UID `78714ef5-950a-4f10-a25a-5e4bee3e358c`, Complete, no active owned Pods. |
| Reuse Job                   | No native build Job exists for CI job 186976.                               |
| Full catalog                | GitLab simulates all 26 jobs without errors or warnings.                    |

The [publication and reuse proof](evidence/publication-reuse-acceptance.json) records the
immutable image. The
[publication pipeline](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/pipelines/89459) and
[reuse pipeline](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/pipelines/89460) retain their
receipts and traces. The successful Jobs have receipt artifacts. They do not produce the
interruption-only native log artifact.

Only the qualification branch contains the slow-build fixture. The activation check proves that
the Operations Dockerfile on `main` matches the initial remote branch byte for byte. No
application controller or claim is changed for these checks.

## Evidence

The [GitLab preflight](evidence/preflight-gitlab.json) records the protected branch and runner.
The [native inventory](evidence/native-builds-before.json) has no unfinished builds. The
[application baseline](evidence/apps-before.json) contains 236 controller and claim identities
with specification hashes. The initial inventory read timed out. Its complete retry succeeded
and read 720 Jobs. The timeout cause remains unproved.

The initial focused suite passes 69 tests. After the additional lifecycle cases, the
lifecycle/helper suite passes 35 tests. Direct type checks pass for both Python owners. The
[CI syntax check](evidence/gitlab-lint.json) has no errors or warnings. The aggregate gate
passes with the documented native PostgreSQL runtime: 5,415 main tests pass, eight skip, and
all 148 Dagster tests pass. See the [final log](evidence/aggregate-final.log) and
[validation record](evidence/validation-final.json). Unit line tracing covers 139 of 145
executable lifecycle lines (95.86%). This is not branch coverage. Live CI separately exercises
transport and cleanup polling. See the [line report](evidence/lifecycle-line-coverage.json).

The first completed aggregate run fails the generated failure-logging asset comparison after
4,344 passes and eight skips. The decoder source had changed, but its checked-in ConfigMap copy
was stale. The existing generator repairs only that copy. It runs without `--apply`. All seven
packaging and credential tests then pass. The unchanged aggregate command then passes with the
synchronized artifact. See the [failure](evidence/aggregate-packaging-failure.log),
[generation record](evidence/configmap-generation.log), and
[focused result](evidence/configmap-focused.log). Both review axes accept the final
[frozen patch](evidence/review-v5.patch). Its [review record](evidence/review-v5.json) lists no
current blockers.

## Interruption qualification

The live interruption checks pass. Pipeline 89455 cancels CI job 186968. Its native Job retains
UID `6f77b7bc-9adb-41a4-b966-d779b76d4a48` and reaches `Failed=True` with `DeadlineExceeded`.
Pipeline 89456 reaches the one-minute script deadline in CI job 186970. Its native Job retains
UID `8848e256-a5d7-4130-9591-c7f332e9d3e4` and reaches the same terminal condition. Both
receipts remain `pending`, record no active owned Pods, and retain their native Job identity.
Neither interruption claims publication. Cancellation reached a Pending native Pod. These
checks prove active Job cleanup. They do not establish interruption of a running build
container.

Cancellation exposed a BusyBox decoder failure in the shared failure-log credential owner. The
portable `base64 -d` flag repairs that owner. Its boundary regression fails before the fix and
passes all five cases afterward. The timeout run then confirms failure-log persistence to S3.
The broader Splat parameterization task remains separate.

A broader focused run also hits the existing Job-watcher timeout in the `observer-killed` case:
one failure and ten passes. The exact unchanged case later passes alone. This does not prove
repair. Keep the existing watcher investigation and its three-second deadline. See the retained
failure and control logs.

See the [receipts](evidence/artifacts-current.json),
[cancellation trace](evidence/cancel_sha-job.log), and
[timeout trace](evidence/timeout_sha-job.log). The
[decoder regression](evidence/failure-decoder-red.log) fails before the repair. Its
[control](evidence/failure-decoder-green.log) passes afterward. The
[watcher failure](evidence/waiter-observer-timeout.log) and
[unchanged control](evidence/waiter-observer-control.log) remain separate.

## Credential bootstrap

The first lifecycle qualification failed before native Job creation. A bounded in-cluster
comparison reproduced the cause. The ordinary kubectl command succeeded. Adding its request
timeout selected localhost and failed. The same timed command succeeded after the existing
credential initializer ran. Both CI shells now call that initializer. No RBAC change was
needed.

See the [in-cluster comparison](evidence/incluster-bootstrap-proof.log). Failed pipeline 89454
created no native build. Its trace and pending receipt remain in the evidence folder.

## Application preservation

The preservation comparison covers 236 controllers and claims in both tenant namespaces. All
specification hashes and PVC identities match. Six ThingsBoard TimescaleDB StatefulSets have
new UIDs with identical specifications. Their creation times are near 07:17 UTC. The three
active database Pods predate those controllers, remain Ready, and retain earlier container
start times. No Pod restart accompanied this observation. The repository already documents this
operator recreation pattern. This check does not establish the cause of the current recreation.

This pipeline work made no application controller or PVC write. It submitted only the recorded
CI/native and diagnostic Jobs plus one credential-helper ConfigMap. The failure history stays
available. See the application comparison and database Pod evidence.

See the [comparison](evidence/apps-comparison.json) and
[database Pod identities](evidence/database-pod-preservation.json).

## Sources

GitLab documents [cleanup on cancellation](https://docs.gitlab.com/ci/yaml/script/),
[script and cleanup timeouts](https://docs.gitlab.com/ci/runners/configure_runners/),
[matrix variables in rules](https://docs.gitlab.com/ci/jobs/job_rules/), and
[push options](https://docs.gitlab.com/topics/git/commit/). These controls do not terminate an
independent Kubernetes Job by themselves.
