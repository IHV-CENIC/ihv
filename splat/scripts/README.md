# splat/scripts

These helpers are the operator-facing wrapper layer around the Kubernetes job templates in
`splat/k8s/jobs/`. The checked-in defaults and comments match the latest successful P-block
COLMAP run (`20260318-ptest5`) and its trainer follow-up fixes.

## Scene submission

- `submit_scene.sh`: configure and dispatch local or delegated scene submission. It prefers
  checked-in scene YAML values over stale exported shell defaults unless we set
  `SCENE_CONFIG_OVERRIDE=0` explicitly
- `submit_scene_rendering.sh`: own common and mode-specific manifest placeholder rendering
- `submit_scene_build_context.sh`: validate and submit the optional build-context upload Job
- `submit_scene_local_execution.sh`: own render-only and direct local stage-Job execution
- `submit_scene_server_execution.sh`: own delegated scene-runner preflight, apply, and tracking

## GPU preflight

- `scene_gpu_preflight_manifest.sh`: render node selectors, failed-node affinity, and the
  validated GPU-preflight Job manifest
- `scene_gpu_preflight_execution.sh`: apply, diagnose, poll, and retry GPU-preflight Jobs while
  avoiding a failed worker on the next attempt

## Run verification and cleanup

- `verify_run.sh`: configure selected run checks and summarize their aggregate result using the
  shared bounded job names from the current submit flow
- `verify_run_stages.sh`: own runner, COLMAP, training, and upload status/marker policy. It
  evaluates the markers of each stage from one immutable log snapshot
- `verify_run_kubernetes.sh`: own read-only Job existence, combined status, and bounded log
  queries for run verification
- `cleanup_scene.sh`: delete the current bounded COLMAP, train, upload, and scene-runner jobs
  for a scene/run

## Shared Job helpers

- `../../k8s/jobs/check_job.sh`: shared Job inspection helper with useful pod/log output for
  splat flows. Failed waits and failed inspections now also upload triage bundles under
  `s3://ihv-cenic/_logs/job/...`
- `../../k8s/jobs/wait_job.sh`: shared blocking wait helper reused by the submit/build scripts.
  Failed waits now persist the same S3-backed job triage bundles for later debugging

## Image push recovery

- `../../k8s/images/push_image_from_pod.sh`: shared relay helper for a stalled push step. It
  recovers a finished `/workspace/image.tar` from a source pod into a dedicated in-cluster
  skopeo push job. It waits through `../../k8s/jobs/wait_job.sh` with the existing four-hour
  bound. It retries failed push jobs with bounded backoff, so a transient registry disconnect
  can recover without a rebuild

## Imagery and Nerfstudio

- `upload_local_images.sh`: stage local input imagery to the configured S3 prefix
- `submit_nerfstudio_job.sh`: submit the standalone S3-staged Nerfstudio Job. The Job copies
  its runner and the command/output owners from the pinned operations image
- `run_nerfstudio_standalone.sh`: run standalone image/video preprocessing and training with
  the command/output owners that the operations image ships beside it
- `submit_nerfstudio_viewer_job.sh`: submit a standalone viewer Job that stages a saved
  Nerfstudio run tree from S3 and starts `ns-viewer` against the staged config
- `expose_nerfstudio_viewer.sh`: expose a running viewer Job through a local port-forward and a
  new ClusterIP Service. The viewer has no application authentication, so no ingress publishes
  it

## Python CLI owners

- `cli_utils.py`: shared parser-to-handler dispatch for the local Python package commands
- `extract_video_frames.py`: own complete local extraction with private selection, probe
  parsing, ffmpeg commands, progress, and shared CLI dispatch
- `submit_scene_config.py`: bind checked-in scene parsing and `submit_scene.sh` execution to
  the shared Python CLI owner. Run
  `python3 -m splat.scripts.submit_scene_config <scene-config.yaml>` from the repo root

## Configuration loaders

- `load_yaml_env.sh`: import one YAML mapping into the current shell environment
- `scene_env.sh`: source scene defaults from `configs/scene.yaml` or `SCENE_CONFIG_PATH`
- `storage_env.sh`: source storage defaults from `configs/storage.yaml`, and load Ceph S3
  credentials from Kubernetes only when the caller opts in
- `scene_identity.sh`: config loading, bounded K8s naming, and required-environment validation

## Cluster runtime owners

- `kubectl_runtime.sh`: kubectl installation, namespace discovery, and projected in-cluster
  kubeconfig bootstrap
- `kubernetes_secret_sync.sh`: cross-namespace Secret validation and metadata-safe
  synchronization
- `incluster_storage_job.sh`: required storage settings, S3 Secret preparation, and stable
  run-ID allocation

## Manifest and RBAC owners

- `nerfstudio_submit_permissions.sh`: read-only Nerfstudio submit and cross-namespace Secret
  RBAC validation
- `manifest_rendering.sh`: side-effect-free placeholder and Kaniko Job template rendering
- `kubernetes_manifest_jobs.sh`: staged/rendered apply, ConfigMap, delete, and Job-wait
  lifecycle. Rendered paths consume `manifest_rendering.sh` directly in their entrypoint

## S3 build-context helpers

- `prepare_colmap_buildctx.sh`: stage a complete minimal COLMAP runner build context under
  `tmp/`. The context includes the shared runtime, the direct input, reconstruction, and output
  owners, and the frame extractor with its Python dependencies. The script then archives it
  under the top-level `splat/` path that S3 build-context mode requires
- `stage_colmap_context.sh`: own source staging for both local archives and native COLMAP
  builds. Require an empty destination and preserve unrelated staging files
- `upload_buildctx_from_archive.sh`: upload a caller-supplied tarball with the checked-in
  `k8s/jobs/upload-buildctx.job.yaml` flow. Set `ARCHIVE_PATH` to that tarball. After a
  successful upload Job, the script removes its temporary default ConfigMap. Custom names and
  failed uploads retain their ConfigMaps

Archive uploads and scene submission share defaults from `../configs/build_context.yaml`. Set
`BUILD_CONTEXT_CONFIG_PATH` to a partial YAML profile with an `env` mapping. Exported values
take precedence over that profile and the checked-in defaults. The archive uploader also reads
`../configs/build_context_archive.yaml` for its historical namespace and S3 defaults. Scene
submission keeps its existing scene and storage selection. A missing scene destination still
fails before upload.

| Settings                                                                                | Effect                                                          |
| --------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `BUILD_CONTEXT_JOB_NAME`, `BUILD_CONTEXT_CONFIGMAP_NAME`                                | Select the upload Job and archive ConfigMap.                    |
| `BUILD_CONTEXT_UPLOAD_IMAGE`, `BUILD_CONTEXT_UPLOAD_CPU`, `BUILD_CONTEXT_UPLOAD_MEMORY` | Select the upload image and equal resource requests and limits. |
| `BUILD_CONTEXT_ARCHIVE_KEY`, `BUILD_CONTEXT_MOUNT_PATH`                                 | Select the mounted archive name and directory.                  |
| `BUILD_CONTEXT_UPLOAD_TIMEOUT`                                                          | Set the archive uploader's Kubernetes wait deadline.            |
| `LOCAL_S3_ENDPOINT_URL`, `AWS_DEFAULT_REGION`                                           | Set local AWS endpoint fallback and region.                     |
| `BUILD_CONTEXT_MULTIPART_THRESHOLD`, `BUILD_CONTEXT_MULTIPART_CHUNKSIZE`                | Set local AWS multipart sizes.                                  |

The archive uploader adds a unique suffix to the shared defaults `upload-buildctx` and
`buildctx-latest` for each Kubernetes upload. Each archive ConfigMap is immutable. The uploader
creates both resources and retains them after success or failure. It never replaces an existing
resource. Concurrent callers must select distinct S3 object keys if their archives differ.

Custom `BUILD_CONTEXT_JOB_NAME` and `BUILD_CONTEXT_CONFIGMAP_NAME` values select exact names.
The archive uploader also retains `JOB_NAME` and `CONFIGMAP_NAME` as exact resource-name
overrides. An existing custom name causes an error. Scene submission uses the shared
`BUILD_CONTEXT_*` names in both local and server modes and keeps its existing lifecycle.

## Image build helpers

Image build helpers live under `splat/images/`, not here:

- `../images/build_images_in_k8s.sh`: canonical in-cluster Kaniko build flow. It defaults to
  the repo-clone build context when clone auth is configured. It switches to S3 tarballs when
  clone auth is unavailable or when we set `BUILD_CONTEXT_SOURCE=s3`. It builds the trainer
  base image first, then the thin trainer image. Set `IMAGE_TAR_PVC_NAME=<pvc>` when we need
  the generated `/workspace/image.tar` staged on a PVC instead of the pod-local `emptyDir`

- `../images/splat_image_build_context.sh`: Git/S3 source selection plus SSH/HTTPS
  authentication block ownership

- `../images/splat_image_build_manifest.sh`: Kaniko workspace, image-tar storage, and template
  environment rendering

## Configs

`images/build_images_in_k8s.sh` accepts `SPLAT_IMAGE_BUILD_CONFIG_PATH` as a partial YAML
profile. Exported environment values take precedence, then the profile, then
`configs/image_build.yaml`. A profile can supply the required namespace and registry repo.
Without a profile, missing required values retain the existing errors. The profile can select
`KANIKO_IMAGE`, `K8S_AWS_CLI_IMAGE`, and `K8S_BUILD_TOOLS_IMAGE`. The canonical runtime-image
owner supplies their defaults. Git/S3 context selection and stage order stay the same. Use
quoted `"true"` or `"false"` for `KUBECTL_VALIDATE` in YAML profiles. Other toggles use `0` or
`1`.

The AWS CLI default stays `public.ecr.aws/aws-cli/aws-cli:2.36.25`. The build-tools default
stays `alpine:3.24`. Fetch stages use `sh`, `mkdir`, and `aws`. Other helper stages use `sh`,
`tar`, `cp`, `mkdir`, `dirname`, `ln`, `find`, and `sort`. Image overrides must retain those
commands. The image pipeline includes consumed helper-image overrides in its input tag.

The profile also selects image names under `REGISTRY_REPO`: `COLMAP_IMAGE_NAME`,
`TRAIN_BASE_IMAGE_NAME`, and `TRAIN_IMAGE_NAME`. Set `COLMAP_JOB_PREFIX`,
`TRAIN_BASE_JOB_PREFIX`, and `TRAIN_JOB_PREFIX` to scope the three Job names. Each prefix keeps
the existing run ID and name normalization. The final trainer build uses the selected base
image. The checked-in defaults retain the existing image and Job names. Enabled stages must
have distinct Job names after normalization. A collision stops before submission. Disabled
stages do not participate in that check.

Build resources use `IMAGE_BUILD_RESOURCE_<ROLE>_CPU` and `IMAGE_BUILD_RESOURCE_<ROLE>_MEMORY`.
Set them in the same profile or export them directly. Each quantity applies to both requests
and limits. The shared [resource defaults](../../k8s/images/k8s_image_build_resources.sh)
retain these values:

| Role                | CPU    | Memory  |
| ------------------- | ------ | ------- |
| `FETCH_CONTEXT`     | `200m` | `2Gi`   |
| `EXTRACT_CONTEXT`   | `200m` | `4Gi`   |
| `GIT_CLONE`         | `200m` | `4Gi`   |
| `STAGE_CONTEXT`     | `200m` | `4Gi`   |
| `PREPARE_IMAGE_TAR` | `100m` | `128Mi` |
| `COLMAP_KANIKO`     | `2`    | `4Gi`   |
| `TRAIN_KANIKO`      | `4`    | `48Gi`  |
| `PUBLISH`           | `2`    | `4Gi`   |

A partial tenant profile can select larger trainer memory:

```yaml
env:
  IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY: 56Gi
```

The renderer loads these defaults for each resource template. Profile values are available
before that load. Defaults stay local to the render. The image pipeline includes the shared
resource file and consumed exported overrides in its input tag.

- `configs/scene.yaml`: scene/run defaults, loaded by `scene_env.sh` for the `submit_scene*.sh`
  flow
- `configs/storage.yaml`: storage defaults, loaded by `storage_env.sh` and
  `upload_local_images.sh`
- `configs/scenes/example-scene.yaml`: per-scene template, copy and modify it for new scenes

## Scene resource settings

Scene profiles also select CPU and memory for COLMAP, training, and the server runner.
[Scene resource defaults](../configs/scene_resources.yaml) load after the selected scene file.
`SCENE_CONFIG_OVERRIDE` retains its existing precedence rule for profile and exported values.
Partial scenes keep their existing path and image fallbacks.

| Request setting         | Limit setting         | Default request | Default limit |
| ----------------------- | --------------------- | --------------- | ------------- |
| `COLMAP_CPU_REQUEST`    | `COLMAP_CPU_LIMIT`    | `8`             | `9.6`         |
| `COLMAP_MEMORY_REQUEST` | `COLMAP_MEMORY_LIMIT` | `32Gi`          | `39320Mi`     |
| `TRAIN_CPU_REQUEST`     | `TRAIN_CPU_LIMIT`     | `8`             | `9.6`         |
| `TRAIN_MEMORY_REQUEST`  | `TRAIN_MEMORY_LIMIT`  | `48Gi`          | `58982Mi`     |

`SCENE_RUNNER_CPU` and `SCENE_RUNNER_MEMORY` apply to both requests and limits. Their defaults
stay `500m` and `512Mi`. The server runner passes child CPU and memory values through its
environment. Both submission modes retain their existing GPU resource behavior.

`LOCAL_COLMAP_EPHEMERAL_STORAGE` and `LOCAL_TRAIN_EPHEMERAL_STORAGE` select equal
scratch-storage requests and limits in the local templates. Both defaults stay `200Gi`. These
settings apply only to local submission. Server child Jobs retain their existing absence of
scratch-storage requests.

The separately staged artifact-upload Job uses `ARTIFACT_UPLOAD_CPU_REQUEST` and
`ARTIFACT_UPLOAD_CPU_LIMIT`, with defaults `1` and `1.2`. `ARTIFACT_UPLOAD_MEMORY` selects both
memory quantities and defaults to `1229Mi`. Scene profiles and exports use the same precedence
as the other scene resources. Local submission still stages this Job without applying it. The
server runner keeps its existing upload behavior.

## Namespace and Secret behavior

- `K8S_NAMESPACE` defaults to `ihv-cenic` in scene/storage configs.

- `SECRET_SOURCE_NAMESPACE` defaults to our active kubectl namespace. It falls back to the
  in-cluster service-account namespace when the helper runs inside a pod with no existing
  kubeconfig.

- Submit and storage scripts sync required Secrets from `SECRET_SOURCE_NAMESPACE` into
  `K8S_NAMESPACE` when the two differ. Those Secrets are `s3-credentials` and the optional
  image pull secret. The same scripts automatically bootstrap a kubeconfig from the pod service
  account when kubectl runs in-cluster. The live notebook image can lack `kubectl`. The shared
  shell helpers then download a local copy into `${XDG_CACHE_HOME:-$HOME/.cache}/ihv/bin`
  before they issue cluster commands.

## Manual job templates

- `k8s/jobs/export-splat.job.yaml`: export the Gaussian splat and upload exports to S3
- `k8s/jobs/push-image-from-pod.job.yaml`: relay an existing `/workspace/image.tar` from a
  source pod into a separate in-cluster skopeo push job, paired with
  `k8s/rbac/push-image-from-pod.rbac.yaml`
- `k8s/jobs/upload-buildctx.job.yaml`: upload the build context tarball to S3 for the S3
  in-cluster build mode. Use it when repo-clone auth is unavailable or when we select
  `BUILD_CONTEXT_SOURCE=s3`

## GPU smoke tests

- `test/submit_gpu_smoke.sh`: submit a simple GPU smoke-test Job with the trainer image. Use it
  as a quick preflight for registry access and basic CUDA/PyTorch availability
- `test/test_colmap_gpu.sh`: check whether COLMAP can detect and use GPU acceleration. Run it
  inside the COLMAP container image when a pod landed on a GPU node but feature extraction
  still appears CPU-bound
