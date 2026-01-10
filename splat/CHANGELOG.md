# Splat CHANGELOG

## 2026-01-10

- Node affinity support: add optional node selectors for COLMAP and trainer jobs to target specific node types.
  - Job manifests: add `__NODE_AFFINITY_BLOCK__` and `__TRAIN_NODE_AFFINITY_BLOCK__` placeholders: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml), [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Environment variables: `COLMAP_NODE_SELECTOR`, `TRAIN_NODE_SELECTOR`: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Scene scripts: build and inject node affinity blocks: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added "Node affinity (optional)" section with examples: [splat/README.md](splat/README.md)

- Storage sizing documentation: added detailed PVC size recommendations for different scene types.
  - Documentation: added "Recommended PVC sizes per scene" section with sizing guidelines and optimization tips: [splat/README.md](splat/README.md)

- Trainer artifact exports: add automatic export of additional artifacts (point clouds, Gaussian splat PLY, rendered videos) after training.
  - Trainer script: add export logic with `EXPORT_ARTIFACTS`, `EXPORT_POINT_CLOUD`, `EXPORT_GAUSSIAN_SPLAT`, `EXPORT_VIDEO` controls: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: export configuration options: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add export environment variables to training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support export parameters: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added artifact export configuration section: [splat/README.md](splat/README.md)

- Trainer checkpoint saving: add periodic checkpoint saving during training to prevent losing progress on failures.
  - Trainer script: add checkpoint configuration with `SAVE_CHECKPOINT_INTERVAL` and `MAX_NUM_CHECKPOINTS`: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: `SAVE_CHECKPOINT_INTERVAL` (default: 5000 iterations), `MAX_NUM_CHECKPOINTS` (default: 3): [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add checkpoint environment variables to training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support checkpoint parameters: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added checkpoint configuration section to Nerfstudio inputs/outputs: [splat/README.md](splat/README.md)

- COLMAP GPU support: add CUDA libraries to COLMAP runner for GPU-accelerated feature extraction and matching.
  - Dockerfile: add CUDA 11.8 runtime and libraries: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - GPU detection script: [splat/scripts/test_colmap_gpu.sh](splat/scripts/test_colmap_gpu.sh)
  - Job manifests: add optional GPU resource requests for COLMAP: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Environment variable: `COLMAP_GPU_COUNT` to enable GPU for COLMAP (default: 0 for CPU-only)
  - Scene scripts: support `COLMAP_GPU_COUNT` parameter: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh), [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: updated Job A description with GPU acceleration notes: [splat/README.md](splat/README.md)

## 2026-01-09

- Video input support: add automatic frame extraction from video files for COLMAP reconstruction.
  - Frame extraction script: [splat/scripts/extract_video_frames.py](splat/scripts/extract_video_frames.py)
  - COLMAP runner: integrate video frame extraction with ffmpeg: [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Dockerfile: add ffmpeg for video processing: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - Environment variables: `EXTRACT_VIDEO_FRAMES`, `VIDEO_FPS`, `VIDEO_FRAME_INTERVAL`, `VIDEO_FRAME_QUALITY`
  - Job manifests: add video extraction environment variables: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support video extraction parameters: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh), [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: added "Working with video inputs" section: [splat/README.md](splat/README.md)

- Multi-source data support: add ability to process single sources or combine multiple sources (mini, m3m, 360) from the same block/date.
  - COLMAP runner: support `S3_PREFIX_IN_SOURCES` (comma-separated list) for multi-source downloads: [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Job manifests: add `S3_PREFIX_IN_SOURCES` environment variable: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support both single-source and multi-source modes: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh), [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Example configurations: [splat/scenes/example-scene-multisource.json](splat/scenes/example-scene-multisource.json), [splat/scenes/h4-20260107-multisource.env.sh](splat/scenes/h4-20260107-multisource.env.sh)
  - Documentation: expanded "Configure a scene" section with single-source and multi-source examples: [splat/README.md](splat/README.md)

- S3 local mounting: add scripts for mounting Ceph S3 buckets as local directories using s3fs-fuse for easier file transfer.
  - Mount script: [splat/scripts/mount_s3_local.sh](splat/scripts/mount_s3_local.sh)
  - Unmount script: [splat/scripts/unmount_s3_local.sh](splat/scripts/unmount_s3_local.sh)
  - Documentation: expanded "Working with S3 storage locally" section in [splat/README.md](splat/README.md)

- Background/server-side orchestration: add a runner Job + RBAC so the pipeline can run fully on-cluster without local `kubectl wait` loops.
  - RBAC: [splat/k8s/rbac/scene-runner.rbac.yaml](splat/k8s/rbac/scene-runner.rbac.yaml)
  - Runner Job: [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)
  - Submit script (no local waiting): [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)

- Scene runner fixes:
  - Make the runner kubectl image configurable (default `bitnami/kubectl:latest`) to avoid broken pinning: [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml), [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Default H4 runs to use `IMAGE_PULL_SECRET_NAME=gitlab-registry` so private registry images can be pulled: [splat/scenes/h4-20260107.env.sh](splat/scenes/h4-20260107.env.sh)

- In-cluster image build improvements:
  - Support “submit and disconnect” builds: `WAIT_FOR_COMPLETION=0` in [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Make trainer build more resilient to apt flakiness (timeouts/retries): [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile)
  - Add S3 build-context tarball option for Kaniko to avoid in-cluster git clone/auth issues: `S3_CONTEXT_BUCKET` + `S3_CONTEXT_KEY` in [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Increase trainer Kaniko build memory (8Gi → 16Gi) after an OOMKilled build attempt: [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Add Kaniko push retries (`--push-retry=10`) to reduce transient registry push failures (e.g. `RESUMABLE_BLOB_UPLOAD_INVALID`): [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml), [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Switch trainer build/push to “Kaniko tarball + skopeo push” to avoid Kaniko push stalls; add push debug output, disable HTTP/2, and cap job runtime: [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Switch colmap build/push to the same “Kaniko tarball + skopeo push” flow for consistency and reliability: [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Add a one-shot job status checker to avoid local polling loops: [splat/scripts/check_job.sh](splat/scripts/check_job.sh)
  - Print `check_job.sh` output to stdout (keep errors on stderr) and use conventional exit codes.

- Documentation:
  - Add a dedicated "Uploading local images to Ceph S3" section and link to it from the H4 quickstart: [splat/README.md](splat/README.md)

- Resource/policy hardening:
  - Increase COLMAP job memory to reduce OOMKills: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Align CPU/memory requests==limits for policy compatibility: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

## 2026-01-08

- COLMAP runner image and entrypoint: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile), [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer image and entrypoint (Nerfstudio default): [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile), [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- COLMAP job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
- Training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

- PVC: [splat/k8s/pvc.yaml](splat/k8s/pvc.yaml)

- Upload job template: [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)
- Submission switch: `SUBMIT_UPLOAD_JOB=1` in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)

- Environment setup: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
- Submit pipeline: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
- Wait helper: [splat/scripts/wait_job.sh](splat/scripts/wait_job.sh)
- Cleanup helper: [splat/scripts/cleanup_scene.sh](splat/scripts/cleanup_scene.sh)

- Example manifest: [splat/scenes/example-scene.json](splat/scenes/example-scene.json)
- Submit helper: [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py)

- Workflow: [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml)
- GPU semaphore ConfigMap: [splat/k8s/argo/gpu-semaphore.configmap.yaml](splat/k8s/argo/gpu-semaphore.configmap.yaml)
- Helm chart (optional): [splat/helm/splat-argo](splat/helm/splat-argo)

- Kustomize base + example overlay: [splat/k8s/kustomization.yaml](splat/k8s/kustomization.yaml), [splat/k8s/overlays/example-scene](splat/k8s/overlays/example-scene)

- Job + helper: [splat/k8s/jobs/gpu-smoke.job.yaml](splat/k8s/jobs/gpu-smoke.job.yaml), [splat/scripts/submit_gpu_smoke.sh](splat/scripts/submit_gpu_smoke.sh)

- COLMAP versions: [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer versions: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Add an in-cluster helper to create/validate the Ceph S3 bucket using the existing Kubernetes Secret credentials.
  - Job template: [splat/k8s/jobs/s3-mkbucket.job.yaml](splat/k8s/jobs/s3-mkbucket.job.yaml)
  - Script: [splat/scripts/create_s3_bucket.sh](splat/scripts/create_s3_bucket.sh)
