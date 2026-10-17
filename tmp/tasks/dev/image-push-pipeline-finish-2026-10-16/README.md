# Finish the review image pipeline

## Status

The runner is online. Default-branch activation and live interruption checks remain in progress.
Remote `main` starts at `44e35d269269620b202ac816680ddc862db3cccb`.
The local baseline is `8bc35fae536977f8ed519e2335511998211f46db`.
The alert-review edits remain outside this slice.

## Build lifecycle

`dev/image_build_lifecycle.py` owns CI build identity, overlap checks, and reconciliation.
The planner records the native Job name before submission. All five builder entrypoints accept
that explicit name through the shared helper. Their ordinary names remain the default.

The CI cleanup step captures recent native logs before setting an unfinished build's deadline
to one second. It checks the Job UID before the patch. It then requires a terminal Job and no
active owned Pods. The Job and receipt remain available. A failed query or unsettled build does
not count as success. The next publication refuses to start while an earlier build from this
project remains unfinished. Image reuse requires no new build.

The CI script timeout leaves time for cleanup and artifacts. A hard runner failure can prevent
cleanup. The next publication's inventory check still blocks an overlapping native build.
The original native Job must be reconciled before retrying publication.

The optional `REVIEW_IMAGE_FILTER` selects one catalog image for a controlled push. Without
that filter, the pipeline retains all 26 image jobs. Registry content tags still decide which
images need a build. Push options keep qualification settings local to each push.

## Acceptance

1. Review the frozen source change and pass repository checks.
2. Cancel a real native build through the protected qualification branch.
3. Reach the CI script deadline with a real native build still active.
4. Verify the original Job UID, terminal state, retained receipt, and lack of active Pods.
5. Activate the reviewed files on `main`, then prove publication and reuse on separate pushes.

Only the qualification branch contains a deliberate slow-build fixture. The fixture must not
reach `main`. Application controller and claim identities are captured before the checks.
The activation commit must exclude unrelated local commits and alert-review edits.

## Evidence

The [GitLab preflight](evidence/preflight-gitlab.json) records the protected branch and runner.
The [native inventory](evidence/native-builds-before.json) has no unfinished builds.
The [application baseline](evidence/apps-before.json) contains 236 controller and claim
identities with specification hashes. The initial inventory read timed out. Its complete retry
succeeded and read 720 Jobs. The timeout cause remains unproved.

The initial focused suite passes 69 tests. After the additional lifecycle cases, the
lifecycle/helper suite passes 34 tests. Direct type checks pass for both Python owners.
The [CI syntax check](evidence/gitlab-lint.json) has no errors or warnings.
The aggregate gate is running with the documented native PostgreSQL test runtime.

## Sources

GitLab documents [cleanup on cancellation](https://docs.gitlab.com/ci/yaml/script/),
[script and cleanup timeouts](https://docs.gitlab.com/ci/runners/configure_runners/),
[matrix variables in rules](https://docs.gitlab.com/ci/jobs/job_rules/), and
[push options](https://docs.gitlab.com/topics/git/commit/).
These controls do not terminate an independent Kubernetes Job by themselves.
