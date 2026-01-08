# TODO — Gaussian Splatting on Nautilus (COLMAP → 3DGS)

## 0) Repo bootstrap

- [ ] Initialize repo structure (images/, k8s/, scripts/, configs/)
- [ ] Add .gitignore (large artifacts, checkpoints, local kubeconfig)
- [ ] Choose license for glue code (MIT or Apache-2.0)
- [ ] Add CONTRIBUTING.md (optional)

## 1) Pick and pin the 3D Gaussian Splatting implementation

- [ ] Select OSS 3DGS repo to use (document commit hash)
- [ ] Confirm CUDA/PyTorch compatibility on Nautilus GPU nodes
- [ ] Identify required input format (COLMAP cameras/images layout, transforms.json, etc.)
- [ ] Identify outputs to preserve (point cloud/gaussians, ckpts, renders, metrics)

## 2) Container images

### 2.1 COLMAP runner image

- [ ] Write `images/colmap-runner/Dockerfile`
  - [ ] Install COLMAP (package or build from source)
  - [ ] Include required libs (e.g., CUDA only if you truly need GPU COLMAP)
  - [ ] Add minimal utilities (bash, python, awscli/rclone)
- [ ] Add `images/colmap-runner/run_colmap.sh`
  - [ ] Download images from S3 → /work/input/images
  - [ ] Run feature extraction
  - [ ] Run matching (configurable strategy)
  - [ ] Run mapper
  - [ ] Optional: undistort/dense steps
  - [ ] Emit clear logs and exit non-zero on failure
- [ ] Add `configs/colmap.yaml` presets
  - [ ] sequential preset
  - [ ] unordered preset
  - [ ] “fast debug” preset (few images)

### 2.2 Trainer image

- [ ] Write `images/splat-trainer/Dockerfile`
  - [ ] Install PyTorch CUDA build
  - [ ] Install 3DGS repo at pinned commit
  - [ ] Add awscli/rclone for upload step (if done in-container)
- [ ] Add `images/splat-trainer/run_train.sh`
  - [ ] Validate expected COLMAP outputs exist
  - [ ] Convert COLMAP → trainer input format
  - [ ] Run training with config
  - [ ] Save checkpoints periodically
  - [ ] Export final artifacts to /work/out
  - [ ] Upload to S3 (optional)

### 2.3 Build/push plumbing

- [ ] Create `scripts/build_push.sh`
- [ ] (Optional) Add CI pipeline to build and push images on tag

## 3) Kubernetes manifests

### 3.1 Storage

- [ ] Create `k8s/pvc.yaml`
  - [ ] Decide RWO (block) vs RWX (cephfs) based on workflow needs
  - [ ] Document recommended sizes per scene
- [ ] Add notes on volume expansion / cleanup

### 3.2 Secrets

- [ ] Create `k8s/secrets/s3-credentials-secret.yaml` template
- [ ] Document how to create secrets via kubectl
- [ ] (Optional) Create registry imagePullSecret template

### 3.3 Jobs

- [ ] Create `k8s/jobs/colmap-sfm.job.yaml`
  - [ ] Mount PVC at /work
  - [ ] Inject S3 credentials secret
  - [ ] Use a meaningful command (no sleep)
  - [ ] Set requests/limits (CPU/RAM)
  - [ ] Add node affinity if beneficial (region/locality)
- [ ] Create `k8s/jobs/train-3dgs.job.yaml`
  - [ ] Mount PVC at /work
  - [ ] Inject S3 credentials secret
  - [ ] Request GPU resource
  - [ ] Set requests/limits (CPU/RAM/GPU)
  - [ ] Add tolerations/affinity only if required
- [ ] (Optional) Create `k8s/jobs/upload.job.yaml`
  - [ ] Upload /work/out → S3

### 3.4 Kustomize/Helm (optional)

- [ ] Add `k8s/kustomization.yaml` for per-scene overlays
- [ ] Or package as a Helm chart

## 4) Submission / orchestration scripts (simple “DAG”)

- [ ] `scripts/scene_env.sh` (scene id, bucket, prefixes, run id)
- [ ] `scripts/submit_scene.sh`
  - [ ] Apply PVC (if per-scene)
  - [ ] Submit COLMAP job
  - [ ] Wait for completion
  - [ ] Submit training job
  - [ ] Wait for completion
  - [ ] Submit upload job (if separate)
- [ ] `scripts/wait_job.sh` robust waiting + useful error output
- [ ] `scripts/cleanup_scene.sh` optional teardown of per-scene jobs/PVC

## 5) Configuration + reproducibility

- [ ] Define a single “scene manifest” format (YAML/JSON)
  - [ ] input location (bucket/prefix)
  - [ ] matching preset
  - [ ] trainer preset + overrides
  - [ ] output prefix
- [ ] Record software versions in artifacts
  - [ ] container image digests
  - [ ] git commits
  - [ ] key params

## 6) Performance work

- [ ] Add sequential vs exhaustive matching switch
- [ ] Add image downscale option for SfM
- [ ] Add optional “skip SfM if outputs already exist” logic
- [ ] Profile I/O:
  - [ ] time S3 download/upload
  - [ ] time COLMAP phases
  - [ ] time training phases
- [ ] Tune default requests/limits based on typical scene sizes

## 7) Reliability & ops

- [ ] Add checkpointing strategy:
  - [ ] COLMAP partial outputs
  - [ ] training periodic checkpoints
- [ ] Add retry strategy:
  - [ ] safe retries for upload/transient failures
  - [ ] avoid rerunning COLMAP if not needed
- [ ] Add log collection structure under /work/logs
- [ ] Add “debug job” manifest that mounts PVC for inspection

## 8) Documentation

- [ ] Fill in README install/use sections with exact commands
- [ ] Add “common issues” section (OOM, no GPU, bad matches, slow S3)
- [ ] Add example scene manifest and example run

## 9) (Optional) Workflow engine

- [ ] Evaluate whether Argo Workflows is available/allowed in your namespace
- [ ] If yes:
  - [ ] Implement an Argo workflow DAG for the two stages
  - [ ] Add artifact tracking and step-level retries

```

```
