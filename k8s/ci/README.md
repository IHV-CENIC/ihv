# Project runner

This configuration defines one project-owned runner in `ihv-cenic`. It runs the check jobs of
each push to `main` and the image publish jobs. It uses the official GitLab Runner chart 0.94.4
and a pinned Runner 19.5.4 image. The chart archive hash is recorded in the
[upgrade evidence](../../tmp/tasks/dev/runner-upgrade-1202-Vw2kNp8r/README.md). The instance
runs GitLab 19.5.8. Its KAS service is disabled.

Runner 2458 is installed. It is assigned to project 6066, `ihv-cenic1/ihv`, and project 7179,
`ihv-cenic1/mcp`. Helm release `ihv-image-runner` owns its manager Deployment. See the
[deployment record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md#runner-deployment).

## Ownership and access

`ihv-image-runner` manages CI job Pods and their temporary Secrets. When the runner cannot
delete a finished job Pod, for example when an admission webhook times out, the Pod stays until
its deadline. So the runner retries a Kubernetes API call up to five times when the error names
`failed calling webhook` (`retry_limits`), within its 5-minute cleanup timeout.
`IHVCIRunnerPodLeftover` in `k8s/monitoring/pod-resource-alerts.yaml` warns when a finished
runner Pod is more than 30 minutes old. Save its log, then delete the Pod. `ihv-image-builder`
submits native build Jobs and reads their status and logs. The build identity reads the named
S3 and registry Secrets. Neither Role grants application Deployment, persistent volume, or
cluster-wide API operations. The publish jobs run as `ihv-image-builder`, the default account.
The `lint-build`, `test`, and `titiler-cases` jobs run first-party code from each push, so they
select `ihv-check-jobs` through `KUBERNETES_SERVICE_ACCOUNT_OVERWRITE`. No Role binds that
account, and the runner allows no other override. The runner disables namespace overrides. It
permits three pinned images: the publish image, the `ci-check` image, and the TiTiler image of
`map/k8s/titiler.yaml`. It runs up to four jobs at a time. The `review-image-builds` resource
group still runs one publish job at a time in each project. CI job Pods avoid the nodes in the
`ci-runner-jobs` profile of the [node exclusion registry](../config/README.md), which
`make cluster-nodes-sync` writes into the runner configuration.

The runner registration belongs to project 6066, `ihv-cenic1/ihv`. Its tag is
`ihv-review-images`. It accepts tagged jobs from protected refs only. The registration request
creates the runner paused and locks it to this project. The default branch must be protected
before publication can start. Protected `main` rejects force-push. Keep that restriction when
updating branch protection.

MCP was part of IHV and now has its own project. Its image CI uses this registration, so both
projects share the four job slots. The registration stays locked.

Assign the registration to another project only when the [trust boundary](#trust-boundary)
covers that project's protected-branch maintainers:

1. Confirm that the project protects its default branch.
2. Unlock the registration.
3. Assign the registration with `POST /projects/:id/runners`.
4. Lock the registration again.

The manager requests 200m CPU and 512Mi memory. A CI job requests 500m CPU and 1Gi memory for
its build container by default. The `lint-build` job asks for 2 CPU and 4Gi, and the `test` job
asks for 4 CPU and 8Gi, through the `KUBERNETES_CPU_*` and `KUBERNETES_MEMORY_*` variables. The
runner caps each request and limit at 4 CPU and 8Gi. Each helper requests 100m CPU and 256Mi
memory. Limits match requests. The native image-build Jobs retain their existing resource
settings.

## Trust boundary

Use this runner only when the protected-branch maintainers of each assigned project are trusted
to operate the `ihv-cenic` namespace. Job templates can select other service accounts in the
namespace. They can mount namespace Secrets or PVCs. The manager can also create Pods and
manage namespace Secrets.

The runner mounts a token in each job Pod. The token of `ihv-check-jobs` has no namespace Role.
The check jobs also unset `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`, so a test
cannot find the cluster API.

The two Roles separate direct API permissions. They do not isolate effective access to
publication resources. The named Secret rule restricts direct Secret reads by the build
identity. It does not restrict the Secrets that a submitted Job can mount. Stronger isolation
requires a separate build namespace or enforced admission policy. Neither is included in this
prepared configuration.

The current runner needs scoped registry-push and build-context credentials. It does not need
database administrator or application administrator credentials for image publication. Its
production namespace placement still permits indirect access through arbitrary Jobs. Do not
describe the named Secret rule as isolation from other production Secrets. Moving build
execution into a dedicated project namespace is the next isolation step. Preserve current
member command access when designing that change.

## Install

Installation creates a runner registration, namespace RBAC, and a persistent runner Deployment.
The prepared files do not install these resources automatically.

1. Confirm project ownership and default-branch protection.
2. Submit `runner-registration.json` to the instance's `POST /api/v4/user/runners` endpoint
   with an authorized project-maintainer credential.
3. Store the returned authentication token in the `ihv-image-runner-auth` Secret.
4. Apply `runner-rbac.yaml` in `ihv-cenic`.
5. Install chart 0.94.4 with the [image-backed Helm command](#image-backed-runner-startup).

The Secret must contain `runner-token` and an empty `runner-registration-token` entry. Keep the
token out of Git, CI variables, terminal output, and task evidence. Use stdin or a private
token file when creating the Secret.

```sh
kubectl --context nautilus -n ihv-cenic apply -f k8s/ci/runner-rbac.yaml
```

Verify the runner's project ID, tag, protected access, lock, and online state before enabling
it. Unpause only the new runner registration after those checks. Do not change existing shared
runners.

## Qualify and maintain

### Image-backed runner startup

The `gitlab-runner` catalog image packages the scripts from chart 0.94.4. The Helm 4
post-renderer checks the chart scripts against the image sources. It gives the new Pod two
read-only TOML mounts from the `-settings` ConfigMap. The chart checksum triggers a new Pod
when the TOML changes. The post-renderer drops the chart's ConfigMap with the scripts, so the
release holds no code in a ConfigMap.

The runner manager, the native build jobs, and the CI pods read no CephFS claim. So each
prefers West and can run in each US region: `us-west`, `us-mountain`, `us-central`, and
`us-east`. A CI pod waits up to 15 minutes for a node and its image (`poll_timeout = 900`). The
runner keeps its existing CPU architecture and node exclusions.

Use the current image pin in the command below. For a new image, set `RUNNER_IMAGE` to the
verified `immutable_image` from its GitLab CI receipt. Run the command from the repository root
with the repository Python environment.

```sh
RUNNER_IMAGE='gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-gitlab-runner@sha256:096424f9158280abd887ec03f7a30e18d9cbc498658e0e9084b1ab7e07993f20'
PATH="$PWD/.venv/bin:$PATH" HELM_PLUGINS="$PWD/k8s/ci" \
  helm upgrade --install ihv-image-runner gitlab-runner \
  --repo https://charts.gitlab.io --version 0.94.4 \
  --kube-context nautilus \
  --namespace ihv-cenic --values k8s/ci/runner-values.yaml \
  --post-renderer ihv-gitlab-runner --post-renderer-args "$RUNNER_IMAGE" \
  --dry-run=server --hide-secret
```

Review the dry-run output. Omit `--dry-run=server` and `--hide-secret` to apply the release.
Before an upgrade, pause the runner and wait for active CI and native build Jobs to stop.
Qualify the new manager and a controlled CI build before retiring the old ConfigMap. Use the
post-renderer for each install and upgrade.

### Build pipeline

The CASPAR bundle adjustment image uses the `colmap-runner-caspar` review target. Its build
uses the maintained COLMAP sources and the pinned solver image from the retained CASPAR Jobs.
Read `image-review/colmap-runner-caspar.json` from the default-branch pipeline. Check the
immutable image on a native GPU before changing a retained Job reference. The `colmap-runner`
target supplies the standard COLMAP runtime.

Qualify a controlled default-branch push before closing the pipeline task. Verify the job
service account, native Job success, registry digest, and review artifact. Repeat with
unchanged inputs and require tag reuse. Check cancellation and timeout behavior against the
original native Job before retrying it.

Each CI build records its native Job name before submission. The cleanup step captures recent
logs, checks the Job UID, and sets an unfinished build's deadline to one second. It retains the
Job and receipt. Both cleanup and admission require a terminal Job and no active owned Pods. If
cleanup cannot finish, later publication stays blocked. Registry reuse does not create a build.
See the
[completion record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md).

Pause the project runner before maintenance. Wait for its active CI job and native build Job to
stop before replacing the runner. Helm upgrades do not prove that a detached native build has
stopped. Retain original build Jobs and their evidence after an observer failure.

To remove an unused runner, first pause its registration and verify that it has no active jobs.
Remove only this Helm release and its two Roles. Remove only its two RoleBindings and two
service accounts. Remove the authentication Secret and project registration after verifying
that no runner manager uses them.

See GitLab's
[runner creation workflow](https://docs.gitlab.com/tutorials/automate_runner_creation/) and
[Kubernetes executor](https://docs.gitlab.com/runner/executors/kubernetes/).
