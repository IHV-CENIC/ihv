# Splat CHANGELOG

## 2026-01-22

- Add COLMAP runner log markers for image/config/version plus optional COLMAP image
  verification in `verify_run.sh`, and document CUDA/unordered verification steps.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Docs: [splat/README.md](splat/README.md)

## 2026-01-19

- Rebuild the COLMAP runner image with EGL/GL dependencies and headless OpenGL envs to fix GPU
  feature extraction failures (`context_.create()`).
  - Image: `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-134614`
  - Dockerfile: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
- Wire the COLMAP preset override via ConfigMap into the COLMAP Job template so runs no longer
  need manual patching; set `COLMAP_CONFIG_PATH` and mount `colmap-config-threads`.
  - Job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Docs: [splat/README.md](splat/README.md)
- Refresh docs/TODOs for current run state and remove the obsolete one-off export job manifest.
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)
  - Removed: `splat/k8s/jobs/export-splat-h4-2026-01-07-20260117-075013.job.yaml`

## 2026-01-15

- Update example scene manifests and env snippets to favor unordered + exhaustive matching for
  best reconstruction quality on unordered photo sets.
  - Examples:
    [splat/configs/scenes/example-scene.yaml](splat/configs/scenes/example-scene.yaml),
    [splat/configs/scenes/example-scene-multisource.yaml](splat/configs/scenes/example-scene-multisource.yaml)
  - Docs: [splat/README.md](splat/README.md)

- Add explicit COLMAP GPU detection log marker and optional verification checks for matching
  mode/GPU logs in `verify_run.sh`.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Docs: [splat/README.md](splat/README.md)

## 2026-01-13

- Enable GPU SIFT extraction/matching by default in COLMAP presets for fastest runs on GPU
  nodes, while auto-disabling if the pod has no NVIDIA device.
  - Presets: [splat/configs/colmap.yaml](splat/configs/colmap.yaml)
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)

- Repair `write_versions_json` in the COLMAP runner (embedded Python block was corrupted) and
  restore `aws_retry` + use it for S3 sync operations; add function-level doc comments across
  the main splat helper scripts.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scripts: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh),
    [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)

- Add function-level doc comments to the trainer entrypoint and harden retry/checkpoint sleep
  behavior to avoid long sleeps while preserving periodic upload semantics.
  - Trainer runner:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Add docstrings to CLI entrypoints and helpers across repo-root and splat Python scripts.
  - Repo scripts: [scripts/](scripts/)
  - Splat scripts: [splat/scripts/](splat/scripts/)

- Add header comments to splat Kubernetes/Helm manifests so their purpose and placeholders are
  clear at a glance.
  - Manifests: [splat/k8s/](splat/k8s/), [splat/helm/splat-argo/](splat/helm/splat-argo/)

- Enable Nerfstudio artifact exports by default so Gaussian splat `.ply` files are produced.
  - Exports toggle: `EXPORT_ARTIFACTS=1` (disable with `EXPORT_ARTIFACTS=0`)
  - Exports location: `/work/out/exports/` (uploaded to
    `s3://$S3_BUCKET/$S3_PREFIX_OUT/exports/`)

- Add a macOS-friendly `rclone mount` helper to mount import/export prefixes locally.
  - Script:
    [splat/scripts/storage/mount_s3_import_export_rclone.sh](splat/scripts/storage/mount_s3_import_export_rclone.sh)
  - Unmount:
    [splat/scripts/storage/unmount_rclone_local.sh](splat/scripts/storage/unmount_rclone_local.sh)

- Add a bucket-root `rclone mount` helper for traversing all S3 prefixes locally.
  - Script:
    [splat/scripts/storage/mount_s3_bucket_root_rclone.sh](splat/scripts/storage/mount_s3_bucket_root_rclone.sh)

- Confirm trainer patch build compiles `gsplat` CUDA extension in a CPU-only Kaniko build
  environment (using `TORCH_CUDA_ARCH_LIST=8.6+PTX` for RTX A4000 / sm_86), and verifies `_C`
  loads with `CameraModelType` present.
  - Trainer patch:
    [splat/images/splat-trainer/Dockerfile.patch](splat/images/splat-trainer/Dockerfile.patch)

- Standardize the Kaniko build-context tarball layout to include the `splat/` prefix so
  `--context=dir:///workspace/splat` resolves `images/...` paths correctly.
  - Build context upload:
    [splat/k8s/jobs/upload-buildctx.job.yaml](splat/k8s/jobs/upload-buildctx.job.yaml)

- Document current operational status and known registry-push stall behavior for the new
  trainer tag.
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)

## 2026-01-12

- Add an in-cluster S3 build-context upload Job (with required CPU/memory requests/limits for
  admission policies) to unblock Kaniko patch builds when local S3 uploads are painful.
  - Job: [splat/k8s/jobs/upload-buildctx.job.yaml](splat/k8s/jobs/upload-buildctx.job.yaml)

- Harden gsplat CUDA enablement for splatfacto by installing CUDA build tooling in the trainer
  patch image and forcing a source rebuild of `gsplat` during image build.
  - Trainer patch:
    [splat/images/splat-trainer/Dockerfile.patch](splat/images/splat-trainer/Dockerfile.patch)

- Preserve CUDA tool/library discovery in the training Job template (PATH/CUDA_HOME/
  LD_LIBRARY_PATH) so runtime pods can find `nvcc`/CUDA libs even when the Job overrides PATH.
  - Job template: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

## 2026-01-11

- Add `verify_run.sh` helper to verify an end-to-end scene run by checking Job success and
  expected log markers.
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Documentation: [splat/README.md](splat/README.md)

- Fix Nerfstudio checkpoint flag compatibility so training doesn't fail on versions that use
  `--steps-per-save` instead of `--logging.steps-per-save`.
  - Trainer: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Allow passing `NS_PROCESS_ARGS` and `NS_TRAIN_ARGS` through the training Job for
  quick/controlled runs (useful for e2e smoke verification).
  - Job template: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Submit script: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
  - Env: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)

## 2026-01-10

- COLMAP matching override: add optional `COLMAP_MATCHING` / `colmap.matching` to switch
  between sequential and exhaustive matching without changing the tuning preset.
  - COLMAP runner: accept `COLMAP_MATCHING` override:
- Fix `build_images_in_k8s.sh` templating on macOS when injecting multi-line build-arg blocks.
- Set `PATH`/`VIRTUAL_ENV` in the trainer K8s job so Nerfstudio CLIs resolve reliably.
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Manifest submission: `colmap.matching` → `COLMAP_MATCHING`:
    [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py)
  - Job templates + submit scripts: plumb `COLMAP_MATCHING` into jobs/workflows:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml)
  - Documentation: update usage examples: [splat/README.md](splat/README.md)

- SfM image downscaling: add optional image downscale step to reduce COLMAP CPU/RAM for large
  scenes.
  - COLMAP runner: add `COLMAP_DOWNSCALE_MAX_DIM` (and related controls):
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scene config: expose env vars + manifest fields:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py)
  - Orchestration: plumb vars through Jobs + Argo + Helm template:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/helm/splat-argo](splat/helm/splat-argo)

- SfM skip-if-present: add safe retry behavior to skip COLMAP when outputs already exist on the
  PVC, with a `FORCE_SFM=1` override to clear and rerun.
  - COLMAP runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scene config + orchestration: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)

- Basic timing/profiling: record phase durations for S3 download/upload, COLMAP stages, and
  Nerfstudio dataset/train stages in `/work/logs/timing.log`.
  - COLMAP runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Trainer: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Checkpointing strategy: add optional S3 checkpoint uploads for preemption/retry safety.
  - COLMAP: per-phase and/or periodic checkpoints:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Training: periodic sync of outputs/logs during training:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Scene config + orchestration: plumb checkpoint knobs through env/manifest/jobs/Argo/Helm:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/helm/splat-argo](splat/helm/splat-argo)

- Upload retry strategy: add exponential-backoff retries for S3 sync operations to reduce
  flakiness from transient network/S3 errors.
  - COLMAP runner: wrap S3 download/upload with retries:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Trainer: wrap S3 uploads with retries:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Optional standalone upload Job: retry S3 sync commands:
    [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)

- Documentation: make Install/Setup commands repo-root copy/pastable and add a "Common issues"
  troubleshooting section.
  - README: [splat/README.md](splat/README.md)

- Argo artifact tracking: upload per-step `/work/logs` as Argo artifacts to S3 for easier
  debugging via the Argo UI and via direct S3 download.
  - Argo workflow + example overlay:
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/k8s/overlays/example-scene/colmap-train.workflow.yaml](splat/k8s/overlays/example-scene/colmap-train.workflow.yaml)
  - Helm WorkflowTemplate defaults + template: [splat/helm/splat-argo](splat/helm/splat-argo)

- Helm chart validation: add a helper script to catch broken Helm delimiters and confirm
  `helm template` renders successfully.
  - Script:
    [splat/scripts/validate_helm_splat_argo.sh](splat/scripts/validate_helm_splat_argo.sh)
  - Chart: [splat/helm/splat-argo](splat/helm/splat-argo)

- Resource defaults: allow COLMAP/training pods to burst above the conservative request by
  raising default CPU/memory limits (keeping requests unchanged).
  - Job templates: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene runner: align generated Jobs with templates:
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)

- Node affinity support: add optional node selectors for COLMAP and trainer jobs to target
  specific node types.
  - Job manifests: add `__NODE_AFFINITY_BLOCK__` and `__TRAIN_NODE_AFFINITY_BLOCK__`
    placeholders: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Environment variables: `COLMAP_NODE_SELECTOR`, `TRAIN_NODE_SELECTOR`:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Scene scripts: build and inject node affinity blocks:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added "Node affinity (optional)" section with examples:
    [splat/README.md](splat/README.md)

- Storage sizing documentation: added detailed PVC size recommendations for different scene
  types.
  - Documentation: added "Recommended PVC sizes per scene" section with sizing guidelines and
    optimization tips: [splat/README.md](splat/README.md)

- Trainer artifact exports: add automatic export of additional artifacts (point clouds,
  Gaussian splat PLY, rendered videos) after training.
  - Trainer script: add export logic with `EXPORT_ARTIFACTS`, `EXPORT_POINT_CLOUD`,
    `EXPORT_GAUSSIAN_SPLAT`, `EXPORT_VIDEO` controls:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: export configuration options:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add export environment variables to training job:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support export parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added artifact export configuration section:
    [splat/README.md](splat/README.md)

- Trainer checkpoint saving: add periodic checkpoint saving during training to prevent losing
  progress on failures.
  - Trainer script: add checkpoint configuration with `SAVE_CHECKPOINT_INTERVAL` and
    `MAX_NUM_CHECKPOINTS`:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: `SAVE_CHECKPOINT_INTERVAL` (default: 5000 iterations),
    `MAX_NUM_CHECKPOINTS` (default: 3):
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add checkpoint environment variables to training job:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support checkpoint parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added checkpoint configuration section to Nerfstudio inputs/outputs:
    [splat/README.md](splat/README.md)

- COLMAP GPU support: add CUDA libraries to COLMAP runner for GPU-accelerated feature
  extraction and matching.
  - Dockerfile: add CUDA 11.8 runtime and libraries:
    [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - GPU detection script: [splat/scripts/test_colmap_gpu.sh](splat/scripts/test_colmap_gpu.sh)
  - Job manifests: add optional GPU resource requests for COLMAP:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Environment variable: `COLMAP_GPU_COUNT` to enable GPU for COLMAP (default: 0 for CPU-only)
  - Scene scripts: support `COLMAP_GPU_COUNT` parameter:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: updated Job A description with GPU acceleration notes:
    [splat/README.md](splat/README.md)

## 2026-01-09

- Video input support: add automatic frame extraction from video files for COLMAP
  reconstruction.
  - Frame extraction script:

- Default COLMAP jobs to request 1 GPU (can be overridden by setting `COLMAP_GPU_COUNT=0`).
  - Scene env defaults: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
    [splat/scripts/extract_video_frames.py](splat/scripts/extract_video_frames.py)
  - COLMAP runner: integrate video frame extraction with ffmpeg:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Dockerfile: add ffmpeg for video processing:
    [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - Environment variables: `EXTRACT_VIDEO_FRAMES`, `VIDEO_FPS`, `VIDEO_FRAME_INTERVAL`,
    `VIDEO_FRAME_QUALITY`
  - Job manifests: add video extraction environment variables:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support video extraction parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: added "Working with video inputs" section:
    [splat/README.md](splat/README.md)

- Multi-source data support: add ability to process single sources or combine multiple sources
  (mini, m3m, 360) from the same block/date.
  - COLMAP runner: support `S3_PREFIX_IN_SOURCES` (comma-separated list) for multi-source
    downloads:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Job manifests: add `S3_PREFIX_IN_SOURCES` environment variable:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support both single-source and multi-source modes:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Example configurations:
    [splat/configs/scenes/example-scene-multisource.yaml](splat/configs/scenes/example-scene-multisource.yaml),
    [splat/configs/scenes/h4-20260107-multisource.yaml](splat/configs/scenes/h4-20260107-multisource.yaml)
  - Documentation: expanded "Configure a scene" section with single-source and multi-source
    examples: [splat/README.md](splat/README.md)

- S3 local mounting: add scripts for mounting Ceph S3 buckets as local directories using
  s3fs-fuse for easier file transfer.
  - Mount script:
    [splat/scripts/storage/mount_s3_local.sh](splat/scripts/storage/mount_s3_local.sh)
  - Unmount script:
    [splat/scripts/storage/unmount_s3_local.sh](splat/scripts/storage/unmount_s3_local.sh)
  - Documentation: expanded "Working with S3 storage locally" section in
    [splat/README.md](splat/README.md)

- Background/server-side orchestration: add a runner Job + RBAC so the pipeline can run fully
  on-cluster without local `kubectl wait` loops.
  - RBAC: [splat/k8s/rbac/scene-runner.rbac.yaml](splat/k8s/rbac/scene-runner.rbac.yaml)
  - Runner Job: [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)
  - Submit script (no local waiting):
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)

- Scene runner fixes:
  - Make the runner kubectl image configurable (default `bitnami/kubectl:latest`) to avoid
    broken pinning:
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Default H4 runs to use `IMAGE_PULL_SECRET_NAME=gitlab-registry` so private registry images
    can be pulled:
    [splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml)

- In-cluster image build improvements:
  - Support “submit and disconnect” builds: `WAIT_FOR_COMPLETION=0` in
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Make trainer build more resilient to apt flakiness (timeouts/retries):
    [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile)
  - Add S3 build-context tarball option for Kaniko to avoid in-cluster git clone/auth issues:
    `S3_CONTEXT_BUCKET` + `S3_CONTEXT_KEY` in
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Increase trainer Kaniko build memory (8Gi → 16Gi) after an OOMKilled build attempt:
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Add Kaniko push retries (`--push-retry=10`) to reduce transient registry push failures
    (e.g. `RESUMABLE_BLOB_UPLOAD_INVALID`):
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml),
    [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Switch trainer build/push to “Kaniko tarball + skopeo push” to avoid Kaniko push stalls;
    add push debug output, disable HTTP/2, and cap job runtime:
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Switch colmap build/push to the same “Kaniko tarball + skopeo push” flow for consistency
    and reliability:
    [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Add a one-shot job status checker to avoid local polling loops:
    [splat/scripts/check_job.sh](splat/scripts/check_job.sh)
  - Print `check_job.sh` output to stdout (keep errors on stderr) and use conventional exit
    codes.

- Documentation:
  - Add a dedicated "Uploading local images to Ceph S3" section and link to it from the H4
    quickstart: [splat/README.md](splat/README.md)

- Resource/policy hardening:
  - Increase COLMAP job memory to reduce OOMKills:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Align CPU/memory requests==limits for policy compatibility:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

## 2026-01-08

- COLMAP runner image and entrypoint:
  [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile),
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer image and entrypoint (Nerfstudio default):
  [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile),
  [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- COLMAP job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
- Training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

- PVC: [splat/configs/pvc.yaml](splat/configs/pvc.yaml)

- Upload job template: [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)
- Submission switch: `SUBMIT_UPLOAD_JOB=1` in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)

- Environment setup: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
- Submit pipeline: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
- Wait helper: [splat/scripts/wait_job.sh](splat/scripts/wait_job.sh)
- Cleanup helper: [splat/scripts/cleanup_scene.sh](splat/scripts/cleanup_scene.sh)

- Example manifest:
  [splat/configs/scenes/example-scene.yaml](splat/configs/scenes/example-scene.yaml)
- Submit helper:
  [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py)

- Workflow:
  [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml)
- GPU semaphore ConfigMap:
  [splat/k8s/argo/gpu-semaphore.configmap.yaml](splat/k8s/argo/gpu-semaphore.configmap.yaml)
- Helm chart (optional): [splat/helm/splat-argo](splat/helm/splat-argo)

- Kustomize base + example overlay:
  [splat/k8s/kustomization.yaml](splat/k8s/kustomization.yaml),
  [splat/k8s/overlays/example-scene](splat/k8s/overlays/example-scene)

- Job + helper: [splat/k8s/jobs/gpu-smoke.job.yaml](splat/k8s/jobs/gpu-smoke.job.yaml),
  [splat/scripts/submit_gpu_smoke.sh](splat/scripts/submit_gpu_smoke.sh)

- COLMAP versions:
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer versions:
  [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Add an in-cluster helper to create/validate the Ceph S3 bucket using the existing Kubernetes
  Secret credentials.
  - Job template: [splat/k8s/jobs/s3-mkbucket.job.yaml](splat/k8s/jobs/s3-mkbucket.job.yaml)
  - Script:
    [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh)
