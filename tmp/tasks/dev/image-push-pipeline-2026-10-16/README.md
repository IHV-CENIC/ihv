# Review image push pipeline

## Status

The implementation passes focused checks. GitLab accepts the pipeline syntax without warnings.
Project runner 2458 is installed, healthy, and enabled in `ihv-cenic`. Both service accounts
pass all 26 direct API permission checks. Controlled publication, artifact retrieval, and
cross-push reuse pass. The default-branch publication, reuse, cancellation, and timeout checks
also pass. See the [completion record](../image-push-pipeline-finish-2026-10-16/README.md).

## Scope and design

The pipeline publishes 26 images through the existing native Kubernetes builders. The
default-branch push rule excludes tag, merge-request, and schedule pipelines. One resource
group serializes builds across images and pushes. Publication produces review artifacts. It
does not update application workloads.

The planner hashes the actual context, builder recipe, native template, image defaults, and
supported overrides. Its context hash retains paths, file bytes, modes, and link targets. It
excludes archive ordering and timestamps. Existing authenticated content tags reuse their
registry digest. Only an authenticated manifest 404 permits a new build. Auth, transport,
build, and readback failures fail the job. The receipt stays pending until publication or reuse
has a registry digest.

The builder interface stays small: export a context or run the existing publication path. The
frontend and CVAT builders gain the same context-export option as the runtime, MCP, and Dagster
builders. Context policy remains local to each builder. Deleting the planner would spread
catalog, hashing, registry reuse, and receipt logic into CI jobs.

The catalog excludes I360, Splat, other notebook profiles, and the CVAT semantic frontend.
These paths need external inputs or separate context contracts. The input hash does not promise
reproducibility against mutable upstream package indexes or base tags. Review the resulting
immutable registry digest before a separate deployment.

## Baseline and preservation

`baseline/` retains the initial HEAD, status, index diff, worktree diff, and owned file
snapshots. The initial staged Map rollout records remain outside this task. The initial
unstaged TODO changes also remain outside its completion claim. The user authorizes runner
installation with "let's review and deploy" after the namespace trust model is explained.
Installation creates only the reviewed runner resources. All 76 existing application workloads
retain their UIDs and specs. The old `gitlab` service account remains absent.

## Validation

- GitLab project 6066 reports the default branch as `main` and the standard CI configuration
  path.
- The complete runner inventory reports 161 available runners, including 27 online runners. The
  initial first-page check showed only stale runners. It did not cover the full inventory. See
  [the complete readback](evidence/runners.json).
- The project CI variable list is empty.
- The project CI lint endpoint accepts the proposed YAML with no errors or warnings. See
  [the result](evidence/gitlab-lint.json).
- All 26 canonical contexts export without cluster operations.
- The 19 planner and runner-policy tests pass with warnings treated as errors. Standard-library
  trace coverage records 96.53 percent line coverage. See [the result](evidence/coverage.json).
- Python lint, type checks, shell checks, and changed-prose checks pass.
- The pinned CI image passes a native toolchain Job with Python 3.14.5 and every required
  command. See [the logs](evidence/toolchain.log) and
  [Job identity](evidence/toolchain-result.json).
- Native Operations publication succeeds through the new content tag. The unchanged-input
  control reuses the same digest without a new build. See
  [publication](evidence/native-operations.json),
  [reuse](evidence/native-operations-reuse.json), and
  [the completed Job](evidence/native-operations-job.json).
- The earlier complete `make all` gate passes with the native PostgreSQL 18 test path. Main
  Python tests report 5,378 passes and eight skips in 625.50 seconds. The isolated Dagster
  group reports 148 passes in 11.62 seconds. All nine JavaScript tests and the three shell
  checks pass. Format, lint, type, prose, frontend typecheck, and frontend build stages pass.
  The eight skipped tests are outside this slice's completion claim. The final full gate also
  passes after the decoder and runner polling changes. It reports 5,387 main test passes, eight
  skips, and 148 Dagster test passes. See the [final log](evidence/make-all-final.log.gz).
- Standards and Intent reviews have no remaining current-slice blockers. The architecture,
  stale runner-status wording, and namespace trust-boundary findings are resolved. Installation
  is complete. The later completion record closes live pipeline qualification.
- The aggregate formatter reflows one existing Dragino OTA record without changing its facts.
- The first native smoke attempt rejects the unsupported upload mode `job` before creating a
  build. The successful smoke uses the AWS CLI upload path. CI now selects that supported
  `local` mode directly.
- The existing Kubernetes upload fallback ignores its configured Job and ConfigMap names. Its
  repair affects archive and scene submission callers. At the user's direction, the maintenance
  TODO now requires a full Splat parameterization refactor with reusable configuration and
  current codebase conventions. The review-image pipeline does not call that fallback.
- Review identifies the missing architecture record. `ARCHITECTURE.md` now records the pipeline
  module and ownership. The original five maintained files have separate roles: CI
  configuration, planner, tests, architecture, and the task record. The runner adds values,
  RBAC, registration settings, and its operating guide.
- Official chart 0.90.2 passes checksum verification, local rendering, and Helm lint. The
  official Runner 19.1.2 image is pinned by its live manifest digest.
- Server dry-run accepts the runner Deployment, ConfigMap, service accounts, and Roles.
  RoleBinding dry-run fails because its referenced Role is not installed. Changing only that
  reference to an existing tenant Role passes server dry-run. See
  [the isolated control](evidence/runner-binding-dryrun.json).
- The default branch is already protected. The runner registration request is paused,
  project-locked, tagged, and limited to protected refs.

## Final acceptance

Protected default-branch publication and unchanged-image reuse pass. Cancellation and timeout
checks leave their original native Jobs terminal, with no active owned Pods. The completion
record retains the final review, repository gate, receipts, and application preservation
checks.

## Agent option

The user asks whether a GitLab Agent can replace the stored kubeconfig. Live metadata reports
GitLab 19.1.8 with KAS disabled and no agent-server URLs. The project agent list is empty.
Namespace installation permissions pass for service accounts, Roles, RoleBindings, Deployments,
and Secrets. The server-side KAS prerequisite remains outside tenant control. See
[the capability readback](evidence/agent-capability.json).

A tenant-owned runner is the recommended shared-project path. The pipeline now selects that
project runner and uses its mounted service-account credentials. The
[runner configuration](../../../../k8s/ci/README.md) uses two namespace identities and no
stored kubeconfig variable. The user authorizes installation of the runner workload and project
registration. Runner 2458 starts paused and passes the required checks before it is enabled.

Intent review identifies the effective namespace trust boundary. Creating Jobs permits Pod
templates that select other service accounts and mount namespace Secrets or PVCs. The manager
can also create Pods and manage namespace Secrets. The operating guide now requires trusted
protected-branch maintainers. This configuration does not provide strong isolation within
`ihv-cenic`. Installation approval must cover that trust model as well as the new workload and
registration. The user's approval covers that disclosed trust model.

## Runner deployment

The official chart 0.90.2 is deployed as Helm release `ihv-image-runner`. Runner 2458 reports
version 19.1.2 and accepts only protected, tagged jobs in project 6066. Its manager uses
`ihv-image-runner`. CI job Pods use `ihv-image-builder`. The authentication token goes directly
to the namespace Secret and stays out of repository files and task evidence.

All 26 direct API permission checks pass. The checks cover required build access and denied
application writes, volume deletion, and cluster access. They do not claim effective isolation
within the namespace. See
[the permission results](evidence/runner-serviceaccount-permissions.json) and
[the live workload proof](evidence/runner-live-proof.json).

The controlled push uses the protected `ci/runner-qualification-20261016` branch. Its first
commit contains four owned files. The decoder repair adds one owned file. Remote `main`, local
HEAD, and the local index remain unchanged.

Pipeline 89431 passes on runner 2458. It tests one Operations publication, content-tag reuse,
and artifact retrieval. Pipeline 89433 passes after a separate unchanged-input push on Helm
revision 3. See [the branch receipt](evidence/runner-smoke-start.json),
[the first artifacts](evidence/runner-smoke-first-artifacts.json), and
[the pipeline results](evidence/runner-smoke-pipelines.json).

The first manager logs identify a long-polling warning. Two polling workers support two request
slots. The runner limit stays at one active CI job. Helm revision 3 applies these settings
after the active build completes. Live configuration and logs confirm that both polling
warnings clear. Both review axes accept the final adjustment.

The first CI test passes the mounted identity and Job-creation permission checks. It then fails
before native Job creation because BusyBox rejects the uploader's base64 decode flags. The
portable `base64 -d` flag fixes the direct owner. The integration test reproduces the failure
before the repair and passes both host and BusyBox variants after it. Pipeline 89431 tests the
repaired uploader successfully. The broader Splat parameterization refactor remains a separate
TODO.

## Sources

The GitLab [workflow rules](https://docs.gitlab.com/ci/yaml/workflow/),
[resource groups](https://docs.gitlab.com/ci/resource_groups/), and
[Kubernetes executor](https://docs.gitlab.com/runner/executors/kubernetes/) describe the CI
controls used here. The live project lint endpoint checks this instance's syntax support.
