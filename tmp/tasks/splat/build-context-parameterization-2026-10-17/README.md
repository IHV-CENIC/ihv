# Splat build-context parameterization

The build-context upload slice is complete. The broader Splat refactor remains open. No scene
workload or application image is deployed by this work.

The archive uploader previously deleted and waited for its configured Job name while applying a
template with a fixed Job name. The template also mounted a fixed ConfigMap. A two-tenant
regression reproduces that mismatch against an isolated copy of the original sources.

The uploader and both scene submission modes now share `splat/configs/build_context.yaml`. The
configuration selects Job and ConfigMap names, image, CPU, memory, archive paths, timeout,
local endpoint, region, and multipart sizes. CPU and memory limits continue to match requests.
The template retains its zero-retry policy.

The archive uploader also reads `splat/configs/build_context_archive.yaml`. That file retains
its historical namespace, Secret, bucket, and object-key defaults. Scene submission keeps its
existing scene and storage selections. A missing scene destination still fails before upload.

Exported environment values take precedence. `BUILD_CONTEXT_CONFIG_PATH` selects a partial
profile loaded before the checked-in defaults. The archive uploader retains `JOB_NAME` and
`CONFIGMAP_NAME` as overrides for its selected resource names. Local, Kubernetes, and automatic
upload modes retain their order and failure behavior.

The implementation reuses `load_yaml_env.sh`, `manifest_rendering.sh`, and
`kubernetes_manifest_jobs.sh`. It adds no rendering or cluster-lifecycle module. The shared
configuration keeps deployment choices out of those implementations. Its two real consumers are
the archive uploader and scene submission.

## Verification

The original-source regression fails on the fixed Job name. The changed sources pass all 30
uploader, scene, and direct-owner tests. Coverage includes two tenant profiles, legacy name
overrides, automatic fallback, wait failures, both scene modes, and missing scene storage. The
local tests also check endpoint, region, and multipart settings. Test doubles record every
Kubernetes call and require each delete, wait, and log operation to use only the selected
namespace and Job.

Two native configurations pass. Each uses a unique upload Job and ConfigMap. A separate Job
reads the uploaded S3 object and verifies its SHA-256 hash. Both upload Jobs and both readback
Jobs complete, with no active owned Pods. The default upload Job remains absent. The historical
default ConfigMap retains its UID and resource version. See the native case records in
`evidence/`.

A standalone compatibility control exposes a new required setting in the first candidate. The
corrected helper resolves its optional default from shared configuration. The disabled optional
stage needs no profile, including through the full local owner. A missing required profile
fails before submission. The compatibility failure and passing controls remain in the evidence
folder.

The restricted aggregate cannot run Nginx's OS check. An unchanged normal-access run reaches
the Python tests. That run stops intentionally when the standalone compatibility fix changes
the source. A second run stops for the review's disabled-local-stage correction. The final
normal-access aggregate passes formatting, lint, type checks, the build, 5,438 main tests, and
148 isolated Dagster tests. Eight documented main-suite skips remain. Main's image pipeline
runs separately against committed `fc1379fe`.

A read-only workload check preserves all 76 existing workload UIDs. Sixty-nine specs match the
earlier baseline exactly. Retained ReplicaSets explain the other seven differences as restart
annotations that predate this pipeline. No unexplained spec changes remain.

## Standards

The first frozen review has no Standards blockers. Rendering and Kubernetes lifecycle owners
remain separate. The final frozen review also accepts both compatibility corrections.

## Intent

The first frozen review has no Intent blockers. The broader task stays open. The final frozen
review and fresh aggregate pass. Both compatibility regressions remain covered by direct
controls.

## Remaining scope

Continue configuration ownership through context preparation, image builds, and their scene
callers. The next isolated slice corrects the ignored `KANIKO_IMAGE` override in both native
build templates. Preserve ordering, resource guards, diagnostics, cancellation, and unrelated
resources throughout that work.
