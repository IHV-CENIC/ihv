# Gaussian Splatting on NRP/Nautilus Kubernetes (COLMAP → 3DGS)

This repo is a framework for running a reproducible, per-scene pipeline on the NRP/Nautilus
Kubernetes cluster:

1. Stage inputs (images) from Ceph S3 to a workspace volume (PVC)
2. Run COLMAP (SfM) to produce cameras/poses + (optional) undistorted images
3. Convert outputs to your Gaussian Splatting trainer’s expected format
4. Train 3D Gaussian Splatting on GPUs
5. Upload artifacts (checkpoints / point clouds / renders) back to Ceph S3

The design is optimized for Nautilus norms:

- Use Kubernetes **Jobs** for real work (avoid long-running ad-hoc pods).
- Avoid “sleep infinity” patterns in Jobs.
- Separate CPU-heavy COLMAP from GPU-heavy training so you don’t hold GPUs unnecessarily.
- Keep intermediate outputs on a PVC for resumability and debugging.

## Goals

- Fast turnaround vs. local runs by using cluster CPU/GPU resources
- Reproducible runs (same containers + configs)
- Resumable workflow with clear artifacts per scene
- No proprietary tooling: only free/open-source software

## Architecture

Per scene, we run two Jobs sharing a workspace PVC:

### Job A: `colmap-sfm` (CPU/RAM, optional GPU)

- Downloads images from Ceph S3 → `/work/input/images`
- Extracts frames from videos if enabled (requires `EXTRACT_VIDEO_FRAMES=1`)
- Runs COLMAP feature extraction / matching / mapping
- Writes outputs to `/work/colmap/...` and copies them to a sibling `colmap/` directory next to
  the processed images (default: `/work/input/colmap`)
- Uploads COLMAP artifacts + logs back to Ceph S3 under `S3_PREFIX_OUT` (can be disabled with
  `UPLOAD_S3=0`)

**GPU acceleration:** The COLMAP runner image now uses a CUDA-enabled prebuilt COLMAP image
(`colmap/colmap:20231022.10`) for GPU-accelerated feature extraction and matching. To enable:

- Set `COLMAP_GPU_COUNT=1` in your scene environment
- Ensure your COLMAP preset has GPU enabled (this repo defaults `sift_use_gpu`/ `match_use_gpu`
  to `true` in [splat/configs/colmap.yaml](splat/configs/colmap.yaml))

Note: The COLMAP runner still requires a GPU-capable node and the GPU-enabled settings in the
COLMAP preset; the base image already includes CUDA-enabled COLMAP.

### Job B: `train-3dgs` (GPU)

- Reads COLMAP results from the sibling `colmap/` directory next to the images (default:
  `/work/input/colmap`, fallback: `/work/colmap`)
- Converts to trainer format (if needed)
- Trains gaussians (default implementation uses Nerfstudio `splatfacto`)
- Writes outputs to `/work/out/...`
- Uploads to Ceph S3

## Status (2026-01-19)

- COLMAP runner rebuilt with EGL/GL dependencies and headless OpenGL envs to avoid
  `context_.create()` failures during GPU feature extraction.
  - Image: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260119-212300`
- COLMAP job template now mounts the `colmap-config-threads` ConfigMap by default and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` for preset overrides.
- Splat trainer rebuilt with export upload step enabled:
  - Image: `gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260119-212300`
  - Prior run `20260119-000001` required a one-off export sync; new runs should upload
    `exports/splat.ply` automatically under `S3_PREFIX_OUT/exports/`.

Recommended monitoring (avoid local polling loops):

```bash
./splat/scripts/check_job.sh <job-name> <namespace>
```

H4 convenience env file (no secrets):
[splat/scenes/h4-20260107.env.sh](splat/scenes/h4-20260107.env.sh)

Tip: avoid local polling loops. For a quick, on-demand healthcheck of a build/job:

```bash
./splat/scripts/check_job.sh <job-name> <namespace>
```

---

## Repository layout (suggested)

. ├── images/ │ ├── colmap-runner/ # Dockerfile + scripts for COLMAP stage │ └──
splat-trainer/ # Dockerfile + scripts for training stage ├── k8s/ │ ├── pvc.yaml │ ├── secrets/
│ │ ├── s3-credentials-secret.yaml (template) │ │ └── image-pull-secret.yaml (optional) │ ├──
jobs/ │ │ ├── colmap-sfm.job.yaml │ │ ├── train-3dgs.job.yaml │ │ └── upload.job.yaml (optional
if you prefer separate upload step) │ │ └── scene-runner.job.yaml (server-side: orchestrates
colmap → train) │ ├── rbac/ │ │ └── scene-runner.rbac.yaml │ └── kustomization.yaml # optional
├── scripts/ │ ├── submit_scene.sh # submits jobs in order and waits │ ├──
submit_scene_server.sh # submits a runner Job (no local waiting) │ ├── wait_job.sh │ ├──
s3_sync_down.sh │ ├── s3_sync_up.sh │ └── scene_env.sh # scene-specific env vars └── configs/
├── colmap.yaml # COLMAP params presets (sequential vs unordered) └── train.yaml # trainer
params presets

---

## Prerequisites

### Local tools

- `kubectl`
- A container build/push workflow (Docker or Podman; optionally build in CI)
- One of:
  - `awscli` (works with Ceph S3 endpoints), or
  - `rclone` (S3 backend)

### Nautilus access

- A Nautilus namespace and kubeconfig context
- Ceph S3 credentials (access key / secret key)
- A Ceph S3 bucket name you own (get/create via the Nautilus portal: <https://nrp.ai/s3token/>)
- A container registry you can push to (NRP GitLab registry is common, but any accessible
  registry works)

---

## Cluster policy notes (read before running)

- Prefer **Jobs** for real compute. Standalone pods are typically treated as interactive/debug
  and may be cleaned up.
- Do not use “manual mode” Jobs like `sleep infinity`; jobs should run meaningful commands and
  exit.

(These policies can change; rely on the current Nautilus docs for the authoritative wording.)

---

## Storage plan

### Option A (recommended): Workspace PVC + Ceph S3 for durable I/O

- PVC holds: COLMAP database, sparse model, undistorted images, trainer cache, outputs
- Ceph S3 holds: input images and final artifacts per scene

PVC access mode choice:

- For concurrent mounts (e.g., debugging pod + running jobs, or other helpers), you need
  `ReadWriteMany` (RWX) from a filesystem storage class (typically CephFS on Nautilus).
- `ReadWriteOnce` (RWO) can work if you guarantee only one pod mounts the PVC at a time.

### Volume expansion / cleanup

- Expansion: if your StorageClass supports it, you can increase PVC size by editing
  `spec.resources.requests.storage` and re-applying the manifest.
- Cleanup: runs can accumulate large intermediate data (`/work/input/images`,
  `/work/input/colmap`, `/work/colmap`, `/work/out`). Prefer uploading results to S3, then
  delete or re-create the per-scene PVC to reclaim space.
- Debugging: you can mount the PVC using the debug pod
  ([splat/k8s/pods/debug-pvc.pod.yaml](splat/k8s/pods/debug-pvc.pod.yaml)) and inspect what’s
  consuming space.

### Recommended PVC sizes per scene

Storage requirements vary significantly based on scene characteristics. Here are sizing
guidelines:

**Small scene (< 100 images):**

- Input images: ~1-2 GB
- COLMAP database + sparse model: ~500 MB
- Training outputs + checkpoints: ~2-5 GB
- **Recommended PVC size: 20-50 GB**

**Medium scene (100-500 images):**

- Input images: ~5-15 GB
- COLMAP database + sparse model: ~2-5 GB
- Training outputs + checkpoints: ~5-20 GB
- **Recommended PVC size: 50-100 GB**

**Large scene (500-2000 images):**

- Input images: ~20-100 GB
- COLMAP database + sparse model: ~10-30 GB
- Training outputs + checkpoints: ~20-50 GB
- **Recommended PVC size: 100-200 GB**

**Very large scene (2000+ images or multi-source combined):**

- Input images: ~100-500+ GB
- COLMAP database + sparse model: ~30-100+ GB
- Training outputs + checkpoints: ~50-200+ GB
- **Recommended PVC size: 200-500+ GB**

**Factors affecting storage:**

- Image resolution (higher resolution = more storage)
- COLMAP matching mode (exhaustive creates larger databases than sequential)
- Training iterations (more iterations = larger checkpoint history)
- Export artifacts (point clouds, videos add significant storage)
- Multi-source scenes combine storage from all sources

**Storage optimization tips:**

- Use sequential COLMAP matching for video-like sequences (smaller database)
- Disable checkpoint saving for short training runs (`SAVE_CHECKPOINT_INTERVAL=0`)
- Disable artifact exports if not needed (`EXPORT_ARTIFACTS=0`)
- Upload outputs to S3 and clean `/work/input/` between runs
- Consider separate PVCs per scene for large projects

### Suggested per-scene directory structure on the PVC

/work /input/images /colmap database.db /sparse /dense (optional) /undistorted (optional)
/train /data (converted format) /runs/<run_id> /out /checkpoints /gaussians /renders /logs

---

## Install / Setup (scaffold)

All commands below assume you are running from the repo root.

### 1) Create PVC

Edit `splat/k8s/pvc.yaml` for size and `storageClassName`, then:

Default in this repo: `storageClassName: rook-cephfs-pacific` (CephFS RWX; west-coast).

```bash
kubectl -n <namespace> apply -f splat/k8s/pvc.yaml
```

### 2) Create S3 credentials secret

Template file: splat/k8s/secrets/s3-credentials-secret.yaml.example (copy locally or create via
CLI)

Example via CLI:

```bash
kubectl -n <namespace> create secret generic s3-credentials \
  --from-literal=AWS_ACCESS_KEY_ID='...' \
  --from-literal=AWS_SECRET_ACCESS_KEY='...'
```

If you need to set a Ceph S3 endpoint for in-cluster Jobs (recommended), patch it into the
Secret:

```bash
# In-cluster (west/default): http://rook-ceph-rgw-nautiluss3.rook
# From laptop: https://s3-west.nrp-nautilus.io
kubectl -n <namespace> patch secret s3-credentials \
  -p='{"stringData":{"S3_ENDPOINT_URL":"http://rook-ceph-rgw-nautiluss3.rook"}}'
```

Create a bucket (if you don’t already have one):

- Recommended: use the Nautilus portal: <https://nrp.ai/s3token/>
- Or create it in-cluster using your existing `s3-credentials` Secret:

```bash
export K8S_NAMESPACE=<namespace>
export S3_BUCKET=<your-bucket-name>

./splat/scripts/create_s3_bucket.sh
```

### 3) Create COLMAP preset ConfigMap

The COLMAP job template expects a ConfigMap named `colmap-config-threads` with `colmap.yaml`.
Create/update it whenever you adjust presets:

```bash
kubectl -n <namespace> create configmap colmap-config-threads \
  --from-file=colmap.yaml=splat/configs/colmap.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
```

### 4) (Optional) Registry image pull secret

Only needed if your container images are in a private registry:

Template file: `splat/k8s/secrets/image-pull-secret.yaml.example` (recommended: generate via
CLI and keep the real file untracked)

```bash
kubectl -n <namespace> create secret docker-registry regcred \
  --docker-server=<registry> \
  --docker-username=<user> \
  --docker-password=<token> \
  --docker-email=<email>
```

### 5) Build and push images

If you want the build to run fully in the background (submit and disconnect), set
`WAIT_FOR_COMPLETION=0`.

Recommended: build in Kubernetes (no local Docker builds)

This is the recommended flow on Nautilus/NRP if you don’t want to build locally.

1. Create a registry credential secret in your namespace (needed to push)

```bash
kubectl -n <namespace> create secret docker-registry regcred \
  --docker-server=<registry> \
  --docker-username=<user> \
  --docker-password=<token> \
  --docker-email=<email>
```

If you already have a `kubernetes.io/dockerconfigjson` secret (e.g. `gitlab-registry`), you can
use that as `REGISTRY_SECRET_NAME` instead.

Note for NRP GitLab registry: the registry path is tied to a GitLab project. If the project
doesn’t exist yet (e.g. pushing to `gitlab-registry.nrp-nautilus.io/<user>/ihv-splat/...`), the
push can fail with `UNAUTHORIZED`. Create the project in GitLab first. If you build in-cluster,
set `GIT_CLONE_URL` to a GitLab repo you can access with a PAT secret (username/token keys) so
Kaniko can clone the build context.

1. Submit in-cluster builds (Kaniko)

```bash
export K8S_NAMESPACE=<namespace>
export REGISTRY_REPO=<registry>/<path>     # e.g. ghcr.io/<user> or registry.example.com/myteam
export REGISTRY_SECRET_NAME=regcred

# Optional: if the Git repo is private, create a secret with `username` + `token`
# and set `GIT_CLONE_SECRET_NAME`.
# export GIT_CLONE_SECRET_NAME=github-token
# If you're using the NRP GitLab registry, point GIT_CLONE_URL at a GitLab repo and set
# GIT_CLONE_SECRET_NAME to a GitLab PAT secret (username/token keys).
# export GIT_CLONE_URL=https://gitlab.nrp-nautilus.io/<user>/<repo>.git

# Optional: pin Nerfstudio commit/tag for the trainer image
# export NERFSTUDIO_GIT_REF=<commit-or-tag>

./splat/scripts/build_images_in_k8s.sh
```

The script prints `export COLMAP_IMAGE=...` and `export TRAIN_IMAGE=...` you can paste into
your scene env.

---

Alternative: build locally (only if you explicitly want local builds)

Build:

```bash
docker build -t <registry>/<namespace>/colmap-runner:latest images/colmap-runner
docker build -t <registry>/<namespace>/splat-trainer:latest images/splat-trainer
```

Notes:

- The trainer image installs Nerfstudio from GitHub; pin it via build args:
  - Default is pinned in the Dockerfile: `50e0e3c70c775e89333256213363badbf074f29d`
  - Override via `--build-arg NERFSTUDIO_GIT_REF=<commit-or-tag>`
  - `--build-arg TORCH_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu121`
- Or use the helper script [splat/scripts/build_push.sh](splat/scripts/build_push.sh):
  - Forwards `NERFSTUDIO_GIT_REF` and `TORCH_CUDA_INDEX_URL` env vars as build args.
  - If `TAG` is not set, it auto-tags images as `ns-<nerfstudio_ref_short>` for traceability.

Push:

```bash
docker push <registry>/<namespace>/colmap-runner:latest
docker push <registry>/<namespace>/splat-trainer:latest
```

---

Override COLMAP preset config without rebuilding the image

If you want to tune `splat/configs/colmap.yaml` (e.g., thread counts) without rebuilding
`colmap-runner`, you can mount it via a ConfigMap and set `COLMAP_CONFIG_PATH`. The
`colmap-sfm` job template now expects this configmap by default.

```bash
kubectl -n <namespace> create configmap colmap-config-threads \
  --from-file=colmap.yaml=splat/configs/colmap.yaml
```

Then add to the COLMAP Job:

```yaml
env:
  - name: COLMAP_CONFIG_PATH
    value: /work/config/colmap.yaml
volumeMounts:
  - name: colmap-config
    mountPath: /work/config
    readOnly: true
volumes:
  - name: colmap-config
    configMap:
      name: colmap-config-threads
      items:
        - key: colmap.yaml
          path: colmap.yaml
```

---

Configure a scene (scaffold)

We assume each scene is stored in Ceph S3. The system supports two modes:

**Single-source mode:** All images from one capture method/location

- s3://{bucket}/BLOCKS/{block}/{date}/{source}/images/ (inputs)
- s3://{bucket}/BLOCKS/{block}/{date}/{source}/splat/{run_id}/ (outputs)
- Example: `s3://bucket/BLOCKS/H4/2026-1-7/mini/images/`

**Multi-source mode:** Combine images from multiple capture methods (mini, m3m, 360)

- Sources: multiple S3 prefixes combined into one COLMAP reconstruction
- Example sources:
  - `BLOCKS/H4/2026-1-7/mini/images/`
  - `BLOCKS/H4/2026-1-7/m3m/images/`
  - `BLOCKS/H4/2026-1-7/360/images/`
- Combined output: `s3://bucket/BLOCKS/H4/2026-1-7/combined/splat/{run_id}/`

Set scene-specific values in one place (recommended):

**Option 1: Environment file** (scripts/scene_env.sh or a custom scene file)

Single-source example:

```bash
export SCENE_ID="H4-2026-01-07-mini"
export S3_BUCKET="ihv-splat-ordingj-xxxx"
export S3_PREFIX_IN="BLOCKS/H4/2026-1-7/mini/images/"
export S3_PREFIX_OUT="BLOCKS/H4/2026-1-7/mini/splat/${RUN_ID}/"
# Leave S3_PREFIX_IN_SOURCES empty for single-source mode
export S3_PREFIX_IN_SOURCES=""

# COLMAP tuning preset (see splat/configs/colmap.yaml)
export COLMAP_PRESET="unordered"

# Optional: override matching strategy independent of preset
# Allowed: sequential | exhaustive (empty = use preset default)
export COLMAP_MATCHING="exhaustive"
# Tip: for unordered photo sets, prefer the unordered preset + exhaustive matching for best results.

# Optional: downscale images before SfM to reduce RAM/CPU
# Note: the trainer will use the downscaled images on the PVC.
export COLMAP_DOWNSCALE_MAX_DIM=""            # e.g. 1600 (empty/0 = disabled)
export COLMAP_DOWNSCALE_KEEP_ORIGINALS="0"    # 1 keeps /work/input/images_original
export COLMAP_DOWNSCALE_JPEG_QUALITY="2"      # ffmpeg qscale (lower=better)

# Optional: safe retries for COLMAP stage
export SKIP_SFM_IF_PRESENT="0"                # 1 skips if /work/colmap outputs exist
export FORCE_SFM="0"                          # 1 clears /work/colmap and reruns (copy refreshes)

# Optional: checkpoint partial outputs to S3 (for preemptible pods / long runs)
export COLMAP_S3_CHECKPOINT_AFTER_PHASES="0"  # 1 uploads after each COLMAP phase
export COLMAP_S3_CHECKPOINT_EVERY_SECONDS="0" # >0 uploads periodically

# Optional: periodically sync training outputs/logs to S3 during training
export TRAIN_S3_CHECKPOINT_EVERY_SECONDS="0"  # >0 uploads periodically
```

Multi-source example:

```bash
export SCENE_ID="H4-2026-01-07-combined"
export S3_BUCKET="ihv-splat-ordingj-xxxx"
# Set S3_PREFIX_IN_SOURCES to comma-separated list
export S3_PREFIX_IN_SOURCES="BLOCKS/H4/2026-1-7/mini/images/,BLOCKS/H4/2026-1-7/m3m/images/,BLOCKS/H4/2026-1-7/360/images/"
export S3_PREFIX_IN=""  # Empty signals multi-source mode
export S3_PREFIX_OUT="BLOCKS/H4/2026-1-7/combined/splat/${RUN_ID}/"

export COLMAP_PRESET="unordered"
export COLMAP_MATCHING="exhaustive"

export COLMAP_DOWNSCALE_MAX_DIM=""
export COLMAP_DOWNSCALE_KEEP_ORIGINALS="0"
export COLMAP_DOWNSCALE_JPEG_QUALITY="2"

export SKIP_SFM_IF_PRESENT="0"
export FORCE_SFM="0"

export COLMAP_S3_CHECKPOINT_AFTER_PHASES="0"
export COLMAP_S3_CHECKPOINT_EVERY_SECONDS="0"

export TRAIN_S3_CHECKPOINT_EVERY_SECONDS="0"
```

**Option 2: Scene manifest file** (recommended for reproducibility)

- Legacy single-source example:
  [splat/scenes/example-scene.json](splat/scenes/example-scene.json)
- Multi-source example:
  [splat/scenes/example-scene-multisource.json](splat/scenes/example-scene-multisource.json)
- Submit from manifest:

```bash
python3 splat/scripts/submit_scene_manifest.py splat/scenes/example-scene.json
```

The manifest supports the same matching override as the env-based flow:

- `colmap.preset`: selects the tuning preset (SIFT params, camera model, etc)
- `colmap.matching`: optional override (`sequential` | `exhaustive` | empty)
- `colmap.downscale_max_dim`: optional max dimension (0 = disabled)
- `colmap.downscale_keep_originals`: 0/1 (keep `/work/input/images_original`)
- `colmap.downscale_jpeg_quality`: ffmpeg qscale for JPEG outputs
- `colmap.skip_sfm_if_present`: 0/1 (skip COLMAP if outputs exist on PVC)
- `colmap.force_sfm`: 0/1 (clear `/work/colmap` and rerun; copy refreshes)
- `colmap.s3_checkpoint_after_phases`: 0/1 (upload after each phase)
- `colmap.s3_checkpoint_every_seconds`: integer seconds (0 = disabled)
- `train.s3_checkpoint_every_seconds`: integer seconds (0 = disabled)

### Option 3: Convenience scene env files

- Single-source H4 example: [splat/scenes/h4-20260107.env.sh](splat/scenes/h4-20260107.env.sh)
- Multi-source H4 example:
  [splat/scenes/h4-20260107-multisource.env.sh](splat/scenes/h4-20260107-multisource.env.sh)

Usage:

```bash
# Single source (mini only)
export SOURCE_NAME=mini
source ./scenes/h4-20260107-multisource.env.sh

# Multi-source (combine all)
unset SOURCE_NAME
source ./scenes/h4-20260107-multisource.env.sh
```

---

Run the pipeline

The manifests under `k8s/jobs/` are templates (they contain `__TOKENS__`). Use the submit
script, which renders the templates and submits the Jobs in order.

Option A: submit + wait locally (good for interactive debugging)

```bash
# From the splat/ directory
source ./scripts/scene_env.sh

./scripts/submit_scene.sh
```

Option B: submit server-side runner Job (recommended if you want to disconnect)

```bash
source ./scripts/scene_env.sh

# Optional: run uploads as a separate CPU Job after training
# export SUBMIT_UPLOAD_JOB=1

./scripts/submit_scene_server.sh
```

---

## Run via Argo Workflows (if installed)

This requires Argo Workflows CRDs in your cluster. Quick check:

```bash
kubectl get crd workflows.argoproj.io
```

This uses the same two containers and the same PVC/S3 approach, but runs as a DAG.

1. Set GPU concurrency (semaphore)

```bash
kubectl apply -f splat/k8s/argo/gpu-semaphore.configmap.yaml
```

1. Submit the workflow

The workflow manifest is
[splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml). Submit
it with parameters:

```bash
argo submit -n <namespace> -f splat/k8s/argo/colmap-train.workflow.yaml \
  -p pvcName=<pvc-name> \
  -p colmapImage=<registry>/<namespace>/colmap-runner:latest \
  -p trainImage=<registry>/<namespace>/splat-trainer:latest \
  -p s3SecretName=s3-credentials \
  -p s3Bucket=<bucket> \
  -p s3PrefixIn=<prefix-to-images> \
  -p s3PrefixOut=<prefix-to-artifacts> \
  -p s3EndpointUrl=http://rook-ceph-rgw-nautiluss3.rook \
  -p colmapPreset=sequential \
  -p colmapMatching=sequential \
  -p colmapDownscaleMaxDim=1600 \
  -p colmapDownscaleKeepOriginals=0 \
  -p colmapDownscaleJpegQuality=2 \
  -p skipSfmIfPresent=1 \
  -p forceSfm=0 \
  -p trainGpuCount=1 \
  -p sceneId=<scene-id> \
  -p runId=<run-id>
```

This workflow uploads per-step logs as Argo artifacts to S3 under:

- `s3://<bucket>/<s3PrefixOut>/argo/<workflow-name>/colmap/logs.tgz`
- `s3://<bucket>/<s3PrefixOut>/argo/<workflow-name>/train/logs.tgz`

Kustomize option (per-scene overlays):

- Base: [splat/k8s/kustomization.yaml](splat/k8s/kustomization.yaml)
- Example overlay: [splat/k8s/overlays/example-scene](splat/k8s/overlays/example-scene)

Apply the example (edit values first):

```bash
kubectl apply -k splat/k8s/overlays/example-scene
```

---

## H4 quickstart (S3-backed test dataset)

This quickstart assumes your H4 images are already in Ceph S3:

- `s3://ihv-splat-ordingj-e9076de2/BLOCKS/H4/2026-1-7/images/`

If you need to upload from your laptop anyway, see
[Uploading local images to Ceph S3](#uploading-local-images-to-ceph-s3).

### Step 1: Run COLMAP → train on Nautilus (server-side)

This uses the in-cluster endpoint stored in your `ordingj/s3-credentials` Secret:

- `S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`

```bash
cd splat

# Optional: set/override RUN_ID *before* sourcing so derived vars (like S3_PREFIX_OUT) match.
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}

# Load the H4 defaults (no secrets in this file):
source ./scenes/h4-20260107.env.sh

# If your images are in a private registry, ensure this is set to a docker-registry Secret name
# in your namespace (the H4 env file defaults to `gitlab-registry`).
# export IMAGE_PULL_SECRET_NAME=gitlab-registry

# You must set these to images you built/pushed to an accessible registry
# (or keep the defaults from the env file if they match your pushed tags).
export COLMAP_IMAGE=${COLMAP_IMAGE:?set COLMAP_IMAGE}
export TRAIN_IMAGE=${TRAIN_IMAGE:?set TRAIN_IMAGE}

# Optional: run uploads outside the GPU pod
# export SUBMIT_UPLOAD_JOB=1

./scripts/submit_scene_server.sh
```

### Step 2: Check status (one-shot, no polling)

### Working with S3 storage locally

### Mounting S3 as a local filesystem (recommended for interactive workflows)

For easier file transfer between your local machine and S3 storage, you can mount S3 as a local
directory.

**Prerequisites:**

Install a mounter:

- macOS (recommended): `rclone mount` + macFUSE
  - Install macFUSE: `brew install --cask macfuse` (reboot may be required)
  - Install rclone _official binary_ (Homebrew builds may not support `rclone mount`):
    <https://rclone.org/downloads/>
  - Optional: set `RCLONE_BIN` to your downloaded binary path (e.g. `~/bin/rclone-official`)
- Linux: `s3fs-fuse` (or `rclone`)
  - Ubuntu/Debian: `sudo apt-get install s3fs`
  - RHEL/CentOS: `sudo yum install s3fs-fuse`

**Usage:**

```bash
export S3_BUCKET=<your-bucket-name>
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
# Optional: export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# If you installed the official rclone binary somewhere non-default:
# export RCLONE_BIN=$HOME/bin/rclone-official

./splat/scripts/mount_s3_import_export_rclone.sh

# If you want to traverse the entire bucket (all prefixes), mount the bucket root instead:
# ./splat/scripts/mount_s3_bucket_root_rclone.sh

# Linux alternative (mount whole bucket with s3fs):
# ./splat/scripts/mount_s3_local.sh
```

By default, this mounts:

- Import prefix (`S3_PREFIX_IN`) at `./s3-mount/import`
- Export prefix (`S3_PREFIX_OUT`) at `./s3-mount/export`

If you mount the bucket root instead, it mounts:

- Bucket root (`s3://$S3_BUCKET/`) at `./s3-mount/bucket`

You can then browse and transfer files:

```bash
# Browse bucket contents
ls -lh s3-mount/import/
ls -lh s3-mount/export/

# Copy files to S3
cp -r my-images/ s3-mount/import/

# Copy files from S3
cp -r s3-mount/export/ ./local-output/
```

To unmount:

```bash
./splat/scripts/unmount_rclone_local.sh s3-mount/import
./splat/scripts/unmount_rclone_local.sh s3-mount/export
./splat/scripts/unmount_rclone_local.sh s3-mount/bucket
# Or manually:
#   macOS: umount ./s3-mount
#   Linux: fusermount -u ./s3-mount
```

**Custom mount point:**

```bash
export MOUNT_POINT=/mnt/my-s3-bucket
./splat/scripts/mount_s3_local.sh

# For rclone mounts, override MOUNT_ROOT/MOUNT_IMPORT/MOUNT_EXPORT instead:
#   export MOUNT_ROOT=/mnt/my-s3-bucket
#   export MOUNT_IMPORT=/mnt/my-s3-bucket/import
#   export MOUNT_EXPORT=/mnt/my-s3-bucket/export
#   ./splat/scripts/mount_s3_import_export_rclone.sh
```

**Notes:**

- The mount uses `allow_other` to permit access from all users (useful for some workflows)
- Performance may be slower than direct S3 CLI operations for large transfers
- For scripted/automated uploads, prefer the direct upload script below

### Uploading local images to Ceph S3

Use the west HTTPS endpoint for laptop uploads (per NRP docs):
<https://nrp.ai/documentation/userdocs/storage/ceph-s3/>

Note: Nautilus documents an AWS CLI multipart upload issue that can surface as
`XAmzContentSHA256Mismatch` during `UploadPart`. The helper script uses the recommended
workaround (disable multipart for typical files) so uploads are reliable.

```bash
export S3_BUCKET=<your-bucket-name>
export S3_PREFIX_IN=<prefix>/images/
export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

chmod +x ./splat/scripts/upload_local_images.sh
./splat/scripts/upload_local_images.sh <local_images_dir>
```

### Working with video inputs

The pipeline supports automatic frame extraction from video files. Videos can be:

- Uploaded to S3 (alongside or instead of images)
- Processed locally before upload

**Extracting frames locally:**

```bash
# Extract 1 frame per second from a video
./splat/scripts/extract_video_frames.py \
  --input my-video.mp4 \
  --output frames/ \
  --fps 1

# Extract every 30th frame
./splat/scripts/extract_video_frames.py \
  --input my-video.mp4 \
  --output frames/ \
  --interval 30

# Extract from multiple videos with custom quality
./splat/scripts/extract_video_frames.py \
  --input vid1.mp4 vid2.mov vid3.avi \
  --output frames/ \
  --fps 2 \
  --quality 95
```

**Automatic extraction in COLMAP job:**

1. Upload videos to S3 under a `videos/` subdirectory (e.g., `BLOCKS/H4/2026-1-7/mini/videos/`)
2. Set environment variables in your scene config:

```bash
export EXTRACT_VIDEO_FRAMES=1
export VIDEO_FPS=1  # Extract 1 frame per second
# Or use: export VIDEO_FRAME_INTERVAL=30  # Extract every 30th frame
export VIDEO_FRAME_QUALITY=95  # JPEG quality (1-100)
```

1. The COLMAP runner will automatically:
   - Detect video files in `/work/input/videos/`
   - Extract frames to `/work/input/images/`
   - Process all images (both uploaded and extracted) in COLMAP

**Supported video formats:** mp4, mov, avi, mkv (anything ffmpeg can read)

The scene runner job name is printed by `submit_scene_server.sh`. Check it like this:

```bash
./scripts/check_job.sh <runner-job-name> ${K8S_NAMESPACE}
```

If you want to check the sub-jobs directly:

```bash
./scripts/check_job.sh colmap-${SCENE_ID}-${RUN_ID} ${K8S_NAMESPACE}
./scripts/check_job.sh train-${SCENE_ID}-${RUN_ID} ${K8S_NAMESPACE}
```

Or do a single end-to-end verification (Jobs succeeded + log markers):

```bash
./scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

Optional COLMAP log checks:

```bash
export VERIFY_COLMAP_MATCHING=exhaustive
export VERIFY_COLMAP_GPU=1
export VERIFY_COLMAP_IMAGE=<colmap-runner-image-tag>
./scripts/verify_run.sh ${SCENE_ID} ${RUN_ID} ${K8S_NAMESPACE}
```

To confirm unordered + exhaustive CUDA COLMAP runs end-to-end, set:

```bash
export COLMAP_PRESET=unordered
export COLMAP_MATCHING=exhaustive
export COLMAP_GPU_COUNT=1
```

Then run the verification block above to ensure the logs show exhaustive matching, NVIDIA
device detection, and the expected COLMAP runner image tag.

---

## GPU compatibility smoke test

This verifies that your chosen trainer image can see a GPU and that PyTorch CUDA is functional
on the node.

Prereqs:

- You have pushed your trainer image to a registry accessible from Nautilus.

Run:

```bash
export K8S_NAMESPACE=<namespace>
export TRAIN_IMAGE=<registry>/<namespace>/splat-trainer:latest
export TRAIN_GPU_COUNT=1

./scripts/submit_gpu_smoke.sh
```

Then:

```bash
kubectl -n <namespace> logs -f job/gpu-smoke-<run-id>
```

If the job exits non-zero, check the logs for `torch.cuda.is_available()` and `nvidia-smi`
output.

---

## Nerfstudio (splatfacto) inputs and outputs (current default)

Inputs expected on the shared PVC:

- Images: `/work/input/images` (staged from S3 by the COLMAP job)
- COLMAP database: sibling `colmap/` next to the images (default:
  `/work/input/colmap/database.db`, fallback: `/work/colmap/database.db`)
- COLMAP sparse model root: sibling `colmap/` next to the images (default:
  `/work/input/colmap/sparse/`, fallback: `/work/colmap/sparse/`)

What the trainer job generates:

- Nerfstudio dataset: `/work/train/nerfstudio` (symlinked images + copied COLMAP model +
  generated metadata)
- Training outputs: `/work/out/nerfstudio` (keep the entire directory; it contains experiment
  outputs such as configs, checkpoints/models, exports, renders, and metrics depending on
  method/settings)
- Logs: `/work/logs/ns-process-data.log`, `/work/logs/train.log`

**Checkpoint saving:**

The trainer saves checkpoints periodically during training to prevent losing progress on
failures. Control this with environment variables:

- `SAVE_CHECKPOINT_INTERVAL`: Number of iterations between checkpoint saves (default: 5000, set
  to 0 to disable)
- `MAX_NUM_CHECKPOINTS`: Maximum number of checkpoints to keep (default: 3, older ones
  auto-deleted)

Checkpoints are saved to the Nerfstudio output directory and uploaded to S3 with the final
artifacts.

Example configuration:

```bash
export SAVE_CHECKPOINT_INTERVAL=5000  # Save every 5000 steps
export MAX_NUM_CHECKPOINTS=3          # Keep last 3 checkpoints
```

**Artifact exports:**

The trainer can automatically export additional artifacts beyond the default Nerfstudio outputs
(point clouds, Gaussian splat PLY, rendered videos). Control this with environment variables:

- `EXPORT_ARTIFACTS`: Set to `1` to enable automatic exports after training (default: 1)
- `EXPORT_POINT_CLOUD`: Export point cloud if supported by method (default: 1 when exports
  enabled)
- `EXPORT_GAUSSIAN_SPLAT`: Export Gaussian splat PLY for splatfacto (default: 1 when exports
  enabled)
- `EXPORT_VIDEO`: Export rendered video (default: 0, requires camera path configuration)

Example configuration:

```bash
export EXPORT_ARTIFACTS=1              # Enable automatic exports
export EXPORT_POINT_CLOUD=1            # Export point cloud
export EXPORT_GAUSSIAN_SPLAT=1         # Export Gaussian splat PLY
export EXPORT_VIDEO=1                  # Export rendered video
export EXPORT_VIDEO_ARGS="--camera-path-filename path/to/camera_path.json"  # Custom camera path
```

Exported artifacts are saved to `/work/out/exports/` and uploaded to S3 with other outputs.

When `UPLOAD_S3=1`, exports are uploaded under the `exports/` sub-prefix:
`s3://$S3_BUCKET/$S3_PREFIX_OUT/exports/`

For S3 uploads, the training container syncs the output directory to
`s3://$S3_BUCKET/$S3_PREFIX_OUT` when `UPLOAD_S3=1`.

Validation (2026-01-21): H4 sample exports under `s3-mount/bucket/BLOCKS/H4/2026-1-7/splat/`
include `exports/splat.ply` files with standard Nerfstudio PLY headers (`binary_little_endian`,
`end_header`). No block-specific fixes were required based on header inspection; open in your
preferred viewer (Meshlab/CloudCompare) to confirm full rendering.

If you want uploads to run as a separate CPU Job (instead of inside the GPU training pod), set
`SUBMIT_UPLOAD_JOB=1` when calling `./scripts/submit_scene.sh`. This defaults the training job
to `UPLOAD_S3=0` and runs `upload-<scene>-<run>` after training.

---

## CI (optional): build and push images on tag

This repo includes a GitHub Actions workflow that builds the two splat images when you push a
tag matching `splat-*`.

Required GitHub Actions secrets:

- `SPLAT_REGISTRY_HOST` (e.g. `ghcr.io` or `registry.example.com`)
- `SPLAT_REGISTRY_USERNAME`
- `SPLAT_REGISTRY_PASSWORD`
- `SPLAT_REGISTRY_REPO` (e.g. `registry.example.com/myteam`)

Workflow file: [.github/workflows/splat-images.yml](.github/workflows/splat-images.yml)

---

## Helm (optional): Argo WorkflowTemplate chart

If you prefer Helm for installing the Argo semaphore + a reusable `WorkflowTemplate`, see:

- Chart: [splat/helm/splat-argo](splat/helm/splat-argo)

Install (example):

```bash
helm upgrade --install splat-argo ./splat/helm/splat-argo -n <namespace>
```

Validate the chart renders cleanly (recommended if you use format-on-save):

```bash
./splat/scripts/validate_helm_splat_argo.sh
```

Then submit via Argo using the installed template:

```bash
argo submit -n <namespace> --from workflowtemplate/splat-pipeline \
  -p pvcName=<pvc-name> \
  -p colmapImage=<registry>/<namespace>/colmap-runner:latest \
  -p trainImage=<registry>/<namespace>/splat-trainer:latest \
  -p s3SecretName=s3-credentials \
  -p s3Bucket=<bucket> \
  -p s3PrefixIn=<prefix-to-images> \
  -p s3PrefixOut=<prefix-to-artifacts> \
  -p s3EndpointUrl=http://rook-ceph-rgw-nautiluss3.rook \
  -p colmapPreset=sequential \
  -p colmapMatching=sequential \
  -p colmapDownscaleMaxDim=1600 \
  -p colmapDownscaleKeepOriginals=0 \
  -p colmapDownscaleJpegQuality=2 \
  -p skipSfmIfPresent=1 \
  -p forceSfm=0 \
  -p trainGpuCount=1 \
  -p sceneId=<scene-id> \
  -p runId=<run-id>
```

---

Node affinity (optional)

You can optionally configure node affinity to schedule jobs on specific node types. This is
useful for:

- COLMAP jobs: targeting high-memory nodes or nodes with fast local storage
- Trainer jobs: targeting specific GPU types or avoiding shared GPU pools

Configure via environment variables in
[splat/scripts/scene_env.sh](splat/scripts/scene_env.sh):

```bash
# COLMAP job node selector (example: high-memory nodes)
export COLMAP_NODE_SELECTOR="node.kubernetes.io/instance-type=highmem"

# Trainer job node selector (example: specific GPU type)
export TRAIN_NODE_SELECTOR="nvidia.com/gpu.product=Tesla-V100"
```

Common node selector labels in Nautilus:

- `nvidia.com/gpu.product=<GPU-MODEL>` - GPU type (e.g., Tesla-V100, A100-SXM4-40GB)
- `node.kubernetes.io/instance-type=<TYPE>` - Instance type
- `topology.kubernetes.io/region=<REGION>` - Geographic region

Leave these empty (default) to let Kubernetes schedule pods anywhere.

**Note:** On Nautilus with CephFS storage, node locality typically doesn't improve I/O
performance since CephFS is accessible cluster-wide. Node selectors are most useful for
targeting specific hardware (GPU types, high-memory nodes).

---

Resource sizing (starting point)

COLMAP Job (CPU/RAM heavy): • CPU: 16–64 cores • RAM: 64–256 GiB

Training Job (GPU heavy): • GPU: 1 • CPU: 8–16 cores • RAM: 32–64 GiB

Tune based on: • image count / resolution • matching strategy (sequential vs exhaustive) •
trainer memory footprint

---

Performance tuning checklist

COLMAP • Use sequential matching for video-like frames • Consider downscaling for SfM
(`COLMAP_DOWNSCALE_MAX_DIM=1600`) • Keep database + images on PVC (avoid streaming directly
from object storage) • Prefer fast local scratch when available (node-local ephemeral + PVC for
persist)

Training • Ensure data is local on the PVC before training begins • Enable mixed precision if
supported by your trainer • Save checkpoints periodically (configured via
`SAVE_CHECKPOINT_INTERVAL` and `MAX_NUM_CHECKPOINTS`) • Consider disabling checkpoint saving
for very short training runs to save storage

Profiling: both containers append simple timing data to `/work/logs/timing.log` (S3 download/
upload, COLMAP phases, Nerfstudio phases).

---

Common issues

COLMAP GPU OpenGL context failure (e.g., `Check failed: context_.create()`)

- Use a COLMAP runner image that includes EGL/GL libraries and headless OpenGL envs.
- This repo's updated `colmap-runner` Dockerfile installs EGL/GL deps and sets:
  `QT_QPA_PLATFORM=offscreen` and `QT_OPENGL=egl`.
- If the cluster GPU stack still lacks headless GL support, disable GPU SIFT in the preset
  (`sift_use_gpu: false`, `match_use_gpu: false`).

COLMAP OOMKilled (feature extraction / matching / mapping)

- Try downscaling inputs for SfM: `COLMAP_DOWNSCALE_MAX_DIM=1600` (or lower).
- Prefer sequential matching when images are time-ordered (smaller DB than exhaustive).
- Increase pod memory limits (and/or lower thread counts via the COLMAP preset).

Training job stuck Pending (no GPU)

- Confirm your Job requests a GPU (`nvidia.com/gpu: 1`) and your namespace can schedule GPUs.
- If using Argo, ensure the GPU semaphore ConfigMap exists and has capacity.
- Use `TRAIN_NODE_SELECTOR` to target a specific GPU type if needed.

Bad matches / poor reconstruction

- For unordered photos, try `COLMAP_MATCHING=exhaustive`.
- For video frames, prefer sequential matching and consider reducing frame rate (fewer
  near-duplicates).
- Verify camera model and `single_camera` preset settings match your capture.

Slow S3 I/O

- Prefer the in-cluster RGW endpoint via the Secret
  (`S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`).
- Stage images to the PVC once (avoid repeatedly re-downloading on retries).
- Use checkpoint uploads sparingly on slow links (increase `*_S3_CHECKPOINT_EVERY_SECONDS`).

Transient S3 upload/download failures

- The pipeline wraps `aws s3 sync` with exponential-backoff retries.
- Tune with `AWS_RETRY_MAX_ATTEMPTS` and `AWS_RETRY_INITIAL_DELAY_SECONDS` if needed.

---

Debugging / operations

Get logs:

```bash
kubectl logs job/colmap-sfm-${SCENE_ID} -c colmap
kubectl logs job/train-3dgs-${SCENE_ID} -c train
```

Inspect outputs by launching a short-lived debug job that mounts the PVC (avoid long-running
sleep loops).

Common failure points: • insufficient RAM during COLMAP mapping • slow I/O from object storage
(ensure you stage to PVC first) • wrong GPU resource request or no GPU nodes available • path
mismatches between conversion output and trainer input

---

Security notes • Keep S3 keys in Kubernetes Secrets; never bake into images. • Prefer
least-privilege bucket access if possible (separate read-only for inputs vs write for outputs).

⸻
