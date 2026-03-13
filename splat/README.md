# Gaussian Splatting on NRP/Nautilus Kubernetes (COLMAP → 3DGS)

This repo is a framework for running a reproducible, per-scene pipeline on the NRP/Nautilus
Kubernetes cluster:

- mirror a local folder to ceph s3 storage - mostly comprised of image and video data collected
  from various sources (mavic m3m and hero mini drones, insta360 camera) - organized by
  block/date/source
  - allow for manual processing of new/existing data
- process new sets with COLMAP (SfM) to produce cameras/poses + (optional) undistorted images
  for 3d gaussian splatting
  - Stage inputs from Ceph S3 to node's ephemeral storage for max performance
  - configure colmap parameters via config file
  - tune config/resources for best performance on cluster
  - Convert outputs to your Gaussian Splatting trainer’s expected format if necessary
  - transfer to ceph storage
- Train 3D Gaussian Splatting on GPUs
  - use node's ephemeral storage for max performance
  - Upload artifacts (checkpoints / point clouds / renders) back to Ceph S3
- allow for manual processing of new/existing data - ability to rerun stages as needed -
  ability to combine multiple sources for a single reconstruction (e.g., mini + m3m + 360)

The design is optimized for Nautilus norms:

- Use Kubernetes **Jobs** for real work (avoid long-running ad-hoc pods).
- Avoid “sleep infinity” patterns in Jobs.
- Separate CPU-heavy COLMAP from GPU-heavy training so you don’t hold GPUs unnecessarily.
- Keep intermediate outputs on a PVC for resumability and debugging.

## Goals

- Fast turnaround vs. local runs by using cluster CPU/GPU resources
- Reproducible runs (same containers + configs)
- Wire in config files for custom runs/tuning without rebuilding images
- Resumable workflow with clear artifacts per scene
- No proprietary tooling: only free/open-source software
- Efficient, well-documented codebase for easy maintenance and extension

## Architecture

Per scene, we run two Jobs:

### Job A: `colmap-sfm` (CPU/RAM, optional GPU)

- Copy images from Ceph S3 to node ephemeral storage (fastest I/O)
- Extracts frames from videos if enabled (requires `EXTRACT_VIDEO_FRAMES=1`)
- Runs COLMAP feature extraction / matching / mapping
- Uploads COLMAP artifacts + logs back to Ceph S3 in a `colmap/` subdirectory next to the
  images

**GPU acceleration:** The COLMAP runner image uses a CUDA-enabled prebuilt COLMAP image
(`colmap/colmap:20231022.10`) for GPU-accelerated feature extraction and matching.

- Set `COLMAP_GPU_COUNT=<number>` in config file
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
  - Image: `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/colmap-runner:20260119-212300`
- COLMAP job template now mounts the `colmap-config-threads` ConfigMap by default and sets
  `COLMAP_CONFIG_PATH=/work/config/colmap.yaml` for preset overrides.
- Splat trainer rebuilt with export upload step enabled:
  - Image: `gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv-splat/splat-trainer:20260119-212300`
  - Prior run `20260119-000001` required a one-off export sync; new runs should upload
    `exports/splat.ply` automatically under `S3_PREFIX_OUT/exports/`.

Recommended monitoring (avoid local polling loops):

```bash
./splat/scripts/check_job.sh <job-name> <namespace>
```

H4 convenience scene config (no secrets):
[splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml)

Tip: avoid local polling loops. For a quick, on-demand healthcheck of a build/job:

```bash
./splat/scripts/check_job.sh <job-name> <namespace>
```

---

## Repository layout (splat/)

```text
splat/
├── CHANGELOG.md
├── README.md
├── TODO.md
├── configs/
│   ├── colmap.yaml            # COLMAP presets (sequential vs unordered)
│   ├── scene.yaml             # Generic defaults (do not edit per-scene)
│   ├── storage.yaml           # Storage defaults
│   └── scenes/                # Per-scene YAML configs (copy example-scene.yaml)
├── _wip/
│   ├── argo/                   # Future Argo workflows (not part of main stack)
│   └── helm/                   # Future Helm chart(s) (not part of main stack)
├── data/
│   └── BLOCKS/                # Example block data
├── images/
│   ├── colmap-runner/          # Dockerfile + scripts for COLMAP stage
│   └── splat-trainer/          # Dockerfile + scripts for training stage
├── k8s/
│   ├── rbac/gitlab-rolebinding.yaml
│   ├── configs/pvc.yaml
│   ├── jobs/
│   │   ├── colmap-sfm.job.yaml
│   │   └── train-3dgs.job.yaml
│   ├── pods/                   # Debug/utility pods
│   ├── rbac/
│   └── secrets/                # Secret templates
├── s3-mount/
│   ├── bucket/                 # Placeholders for mount paths
│   ├── export/
│   └── import/
└── scripts/
  ├── blocks_prefixes.py
  ├── build_images_in_k8s.sh
  ├── build_push.sh
  ├── check_job.sh
  └── ...
```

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
  ([splat/k8s/jobs/debug/debug-pvc.pod.yaml](splat/k8s/jobs/debug/debug-pvc.pod.yaml)) and
  inspect what’s consuming space.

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

### Namespace and secret split (important)

- Runtime namespace for this repo is `ihv-cenic` by default (`K8S_NAMESPACE`).
- Shared, non-sensitive objects (PVCs, ConfigMaps, Jobs, Deployments) should live in
  `ihv-cenic`.
- Keep private credentials (for example `s3-credentials`, `gitlab-registry`, Git clone PAT
  secrets) in your own namespace.
- Scripts that submit jobs now resolve `SECRET_SOURCE_NAMESPACE` from your active kubectl
  namespace by default, then sync required secrets into `K8S_NAMESPACE` at submit time.
- Override source namespace explicitly if needed:

```bash
export SECRET_SOURCE_NAMESPACE=<your-namespace>
```

NRP references:

- Namespace basics and Kubernetes workflow:
  <https://nrp.ai/documentation/userdocs/tutorial/basic2/>
- NRP user documentation index: <https://nrp.ai/documentation/userdocs/>

### 1) Create PVC

Edit `splat/configs/pvc.yaml` for size and `storageClassName`, then:

Default in this repo: `storageClassName: rook-cephfs-pacific` (CephFS RWX; west-coast).

```bash
kubectl -n <namespace> apply -f splat/configs/pvc.yaml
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

If you keep private credentials in your personal namespace, set:

```bash
export SECRET_SOURCE_NAMESPACE=<your-namespace>
```

before running `submit_scene.sh` or storage scripts so they can sync the secret into
`K8S_NAMESPACE`.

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

./splat/scripts/storage/create_s3_bucket.sh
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
export S3_BUCKET="ihv-cenic-s3"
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
export S3_BUCKET="ihv-cenic-s3"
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

**Option 2: Scene config file (YAML)** (recommended)

Copy and modify the example scene config:

- Single-source template:
  [splat/configs/scenes/example-scene.yaml](splat/configs/scenes/example-scene.yaml)
- Multi-source template:
  [splat/configs/scenes/example-scene-multisource.yaml](splat/configs/scenes/example-scene-multisource.yaml)

New scenes **should be copied/modified based on** `example-scene.yaml`.

```bash
# Copy the template and edit values
cp splat/configs/scenes/example-scene.yaml splat/configs/scenes/my-scene.yaml

# Point the loader at your scene config
export SCENE_CONFIG_PATH=./configs/scenes/my-scene.yaml
source ./scripts/scene_env.sh

# Submit locally (or use submit_scene_server.sh)
./scripts/submit_scene.sh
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
export SCENE_CONFIG_PATH=./configs/scenes/my-scene.yaml
source ./scripts/scene_env.sh

./scripts/submit_scene_server.sh
```

---

## Argo/Helm (future work)

Argo workflows and Helm assets were moved to splat/\_wip to keep the main stack focused. Treat
them as future work and keep the current pipeline centered on Kubernetes Jobs.

---

## Kustomize (optional)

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

- `s3://ihv-cenic-s3/BLOCKS/H4/2026-1-7/images/`

If you need to upload from your laptop anyway, see
[Uploading local images to Ceph S3](#uploading-local-images-to-ceph-s3).

### Step 1: Run COLMAP → train on Nautilus (server-side)

This uses the in-cluster endpoint stored in your `ihv-cenic/s3-credentials` Secret:

- `S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`

```bash
cd splat

# Optional: set/override RUN_ID *before* sourcing so derived vars (like S3_PREFIX_OUT) match.
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}

# Load the H4 defaults (no secrets in this file):
export SCENE_CONFIG_PATH=./configs/scenes/h4-20260107.yaml
source ./scripts/scene_env.sh

# If your images are in a private registry, ensure this is set to a docker-registry Secret name
# in your namespace (the H4 scene config defaults to `gitlab-registry`).
# export IMAGE_PULL_SECRET_NAME=gitlab-registry

# You must set these to images you built/pushed to an accessible registry
# (or keep the defaults from the scene config if they match your pushed tags).
export COLMAP_IMAGE=${COLMAP_IMAGE:?set COLMAP_IMAGE}
export TRAIN_IMAGE=${TRAIN_IMAGE:?set TRAIN_IMAGE}

./scripts/submit_scene_server.sh
```

### Step 2: Check status (one-shot, no polling)

### Manual job templates (use for ad-hoc runs)

These templates are kept for manual runs and are **not** required for the main pipeline
(COLMAP + training already handle uploads/exports in-container).

- `splat/k8s/jobs/export-splat.job.yaml`
  - Purpose: run `ns-export gaussian-splat` and upload `/work/out/exports` to S3.
  - Required placeholders: `__TRAIN_IMAGE__`, `__S3_SECRET_NAME__`, `__S3_BUCKET__`,
    `__S3_PREFIX_OUT__`, `__PVC_NAME__`, `__SCENE_ID__`, `__RUN_ID__`.
  - Optional placeholder: `__IMAGE_PULL_SECRET_NAME__` if using a private registry.

- `splat/k8s/jobs/upload-buildctx.job.yaml`
  - Purpose: upload a build context tarball to S3 for in-cluster Kaniko builds.
  - Required placeholders: `__S3_SECRET_NAME__`, `__S3_CONTEXT_BUCKET__`, `__S3_CONTEXT_KEY__`.

To run manually, copy the template, replace the placeholders with your values, and apply it
with `kubectl`. The templates are intentionally explicit so you can use them without any
submission scripts.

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

./splat/scripts/storage/mount_s3_import_export_rclone.sh

# If you want to traverse the entire bucket (all prefixes), mount the bucket root instead:
# ./splat/scripts/storage/mount_s3_bucket_root_rclone.sh

# Linux alternative (mount whole bucket with s3fs):
# ./splat/scripts/storage/mount_s3_local.sh
```

By default, this mounts:

- Import prefix (`S3_PREFIX_IN`) at `~/mnt/ihv-cenic/import`
- Export prefix (`S3_PREFIX_OUT`) at `~/mnt/ihv-cenic/export`

If you mount the bucket root instead, it mounts:

- Bucket root (`s3://$S3_BUCKET/`) at `~/mnt/ihv-cenic`
- On macOS, Finder display name defaults to the bucket name (for example, `ihv-cenic`) to avoid
  generated labels like `s3{...}...`

You can then browse and transfer files:

```bash
# Browse bucket contents
ls -lh ~/mnt/ihv-cenic/import/
ls -lh ~/mnt/ihv-cenic/export/

# Copy files to S3
cp -r my-images/ ~/mnt/ihv-cenic/import/

# Copy files from S3
cp -r ~/mnt/ihv-cenic/export/ ./local-output/
```

To unmount:

```bash
./splat/scripts/storage/unmount_rclone_local.sh ~/mnt/ihv-cenic/import
./splat/scripts/storage/unmount_rclone_local.sh ~/mnt/ihv-cenic/export
./splat/scripts/storage/unmount_rclone_local.sh ~/mnt/ihv-cenic
# Or manually:
#   macOS: umount ~/mnt/ihv-cenic
#   Linux: fusermount -u ~/mnt/ihv-cenic
```

### macOS rclone mount recovery notes

If a local `rclone mount` looks stuck on macOS, check the mountpoint before retrying. `rclone`
will refuse to mount onto a non-empty directory, and Finder commonly drops a hidden `.DS_Store`
file into `~/mnt/ihv-cenic`.

Recommended recovery sequence for the bucket-root mount:

```bash
pkill -f "rclone mount .* /Users/$USER/mnt/ihv-cenic"
pkill -f "mount_macfuse .* /Users/$USER/mnt/ihv-cenic"
umount -f /Users/$USER/mnt/ihv-cenic 2>/dev/null || true
rm -f /Users/$USER/mnt/ihv-cenic/.DS_Store

rclone mount ":s3,provider=Other,endpoint='https://s3-west.nrp-nautilus.io',anonymous=true:ihv-cenic" \
  /Users/$USER/mnt/ihv-cenic \
  --vfs-cache-mode full \
  --dir-cache-time 1m \
  --poll-interval 0 \
  --log-level INFO \
  --daemon
```

Why this works:

- `--daemon` backgrounds only after the mount is established, which is more reliable than
  `nohup ... &` for `rclone mount`.
- Removing `.DS_Store` avoids
  `Fatal error: ... is not empty, use --allow-non-empty to mount anyway`.
- Killing stale `mount_macfuse` helpers prevents half-attached macFUSE processes from blocking
  the next mount.

Quick verification:

```bash
mount | rg ihv-cenic
ls -la ~/mnt/ihv-cenic | head
ps aux | rg '[r]clone mount|mount_macfuse .*ihv-cenic'
```

**Custom mount point:**

```bash
export MOUNT_POINT=/mnt/my-s3-bucket
./splat/scripts/storage/mount_s3_local.sh

# For rclone mounts, override MOUNT_ROOT/MOUNT_IMPORT/MOUNT_EXPORT instead:
#   export MOUNT_ROOT=/mnt/my-s3-bucket
#   export MOUNT_IMPORT=/mnt/my-s3-bucket/import
#   export MOUNT_EXPORT=/mnt/my-s3-bucket/export
#   ./splat/scripts/storage/mount_s3_import_export_rclone.sh

# Optional macOS Finder display names (rclone --volname):
#   export MOUNT_VOLNAME=ihv-cenic
#   export MOUNT_IMPORT_VOLNAME=ihv-cenic-import
#   export MOUNT_EXPORT_VOLNAME=ihv-cenic-export
#   ./splat/scripts/storage/mount_s3_bucket_root_rclone.sh --volname ihv-cenic

# Optional caching controls (aggressive defaults are already enabled):
#   export RCLONE_DIR_CACHE_TIME=15m
#   export RCLONE_ATTR_TIMEOUT=1m
#   # s3fs root mode only:
#   export S3FS_OPTS='allow_other,use_path_request_style,default_acl=private,enable_noobj_cache,stat_cache_expire=900'
```

**Notes:**

- The mount uses `allow_other` to permit access from all users (useful for some workflows)
- Performance may be slower than direct S3 CLI operations for large transfers
- For scripted/automated uploads, prefer the direct upload script below

### Accessing Ceph S3 from a Jupyter notebook

Use this flow for notebook-based data exploration and media processing against `ihv-cenic`.

1. Install notebook packages:

```bash
pip install boto3 python-dotenv pandas
```

2. Create `.env.notebook`:

```bash
# create/update the env file
cat > .env.notebook <<'EOF'
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
AWS_ACCESS_KEY_ID=<your-access-key>
AWS_SECRET_ACCESS_KEY=<your-secret-key>
EOF

# restrict permissions
chmod 600 .env.notebook

# verify
ls -l .env.notebook
```

If the notebook runs inside Nautilus, set this endpoint in `.env.notebook` instead:

```env
S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook
```

3. Load `.env.notebook` and connect:

```python
import os
from pathlib import Path
import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

candidate_envs = [
    Path.cwd() / ".env.notebook",
    Path.cwd().parent / ".env.notebook",
    Path(".env.notebook"),
]
env_path = next((p for p in candidate_envs if p.exists()), None)
if env_path is None:
    raise FileNotFoundError("Could not find .env.notebook")

load_dotenv(env_path, override=True)

bucket = os.environ["S3_BUCKET"]
endpoint = os.environ["S3_ENDPOINT_URL"]

s3 = boto3.client(
    "s3",
    endpoint_url=endpoint,
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
)

try:
    s3.head_bucket(Bucket=bucket)
    print(f"Connected: bucket {bucket} is accessible")
except ClientError as e:
    raise RuntimeError(
        f"Bucket access failed for {bucket} via endpoint {endpoint}: {e}. "
        "If running locally, use https://s3-west.nrp-nautilus.io; "
        "if running in-cluster, use http://rook-ceph-rgw-nautiluss3.rook."
    )
```

4. List, search, and filter:

```python
from fnmatch import fnmatch

# Examples:
# prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/"
# prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/"
# prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-1-7/mini/"
prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/"

resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/")
folders = [p["Prefix"] for p in resp.get("CommonPrefixes", [])]
print("Top folders under prefix:")
for f in folders[:50]:
    print(" -", f)

paginator = s3.get_paginator("list_objects_v2")
all_keys = []
for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
    all_keys.extend(obj["Key"] for obj in page.get("Contents", []))

csv_keys = [k for k in all_keys if k.lower().endswith(".csv")]
json_keys = [k for k in all_keys if k.lower().endswith(".json")]
image_keys = [k for k in all_keys if fnmatch(k.lower(), "*.jpg") or fnmatch(k.lower(), "*.jpeg") or fnmatch(k.lower(), "*.png")]
video_keys = [k for k in all_keys if fnmatch(k.lower(), "*.mp4") or fnmatch(k.lower(), "*.mov") or fnmatch(k.lower(), "*.mkv")]
print(f"total={len(all_keys)} csv={len(csv_keys)} json={len(json_keys)} images={len(image_keys)} videos={len(video_keys)}")
```

5. Copy files to local storage:

```python
from pathlib import Path

local_root = Path("./tmp/s3_downloads")
local_root.mkdir(parents=True, exist_ok=True)

# Download one file by exact key
single_key = "<path/in/ihv-cenic/to/file.mp4>"
if not single_key.startswith("<"):
    single_dest = local_root / Path(single_key).name
    s3.download_file(bucket, single_key, str(single_dest))
    print("Downloaded:", single_dest)
else:
    print("Set single_key to a real key before running this cell.")

# Download all JPG files under one prefix
source_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/images/"
if "<" not in source_prefix:
    for key in all_keys:
        if key.startswith(source_prefix) and key.lower().endswith(".jpg"):
            dst = local_root / key
            dst.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(bucket, key, str(dst))
else:
    print("Set source_prefix to a real prefix before running this cell.")
```

Most media tools (`ffmpeg`, `exiftool`, OpenCV) operate on local files, not `s3://` URIs.

```bash
ffmpeg -i ./tmp/s3_downloads/file.mp4 -vf fps=0.5 ./tmp/frames/frame_%04d.jpg
exiftool -DateTimeOriginal -GPSLatitude -GPSLongitude -Model ./tmp/s3_downloads/image.jpg
```

6. Upload back to `ihv-cenic` with overwrite confirmation:

```python
# Upload one processed file (with overwrite confirmation)
processed_local = Path("./tmp/processed/video_h264.mp4")
dest_key = "IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/processed/video_h264.mp4"

if processed_local.exists() and "<" not in dest_key:
    dest_key = dest_key.lstrip("/")
    dest_prefix = dest_key.rsplit("/", 1)[0] if "/" in dest_key else ""

    exists = False
    try:
        s3.head_object(Bucket=bucket, Key=dest_key)
        exists = True
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code")
        if code not in ("404", "NoSuchKey", "NotFound"):
            raise

    if exists:
        print("WARNING: destination exists and would be overwritten.")
    confirm = input("Proceed with upload? Type yes to continue: ").strip().lower()
    if confirm == "yes":
        # Optional folder marker key for folder-style UIs
        if dest_prefix:
            marker = f"{dest_prefix.rstrip('/')}/"
            try:
                s3.head_object(Bucket=bucket, Key=marker)
            except ClientError:
                s3.put_object(Bucket=bucket, Key=marker, Body=b"")
        s3.upload_file(str(processed_local), bucket, dest_key)
        print("Uploaded:", dest_key)
else:
    print("Set dest_key and ensure processed_local exists.")
```

```python
# Upload a whole folder recursively (with overwrite confirmation)
upload_root = Path("./tmp/frames")
upload_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/frames/"

if upload_root.exists() and "<" not in upload_prefix:
    upload_prefix = upload_prefix.lstrip("/")
    planned = []
    for p in upload_root.rglob("*"):
        if p.is_file():
            rel = p.relative_to(upload_root).as_posix()
            planned.append((p, f"{upload_prefix.rstrip('/')}/{rel}"))

    existing = set()
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=f"{upload_prefix.rstrip('/')}/"):
        for obj in page.get("Contents", []):
            existing.add(obj["Key"])

    to_overwrite = [k for _, k in planned if k in existing]
    print(f"Planned uploads: {len(planned)}")
    print(f"Would overwrite: {len(to_overwrite)}")

    confirm = input("Proceed with bulk upload? Type yes to continue: ").strip().lower()
    if confirm == "yes":
        if to_overwrite:
            confirm_overwrite = input("Overwrites detected. Type overwrite to allow them: ").strip().lower()
            if confirm_overwrite != "overwrite":
                planned = [(p, k) for p, k in planned if k not in existing]
        for p, key in planned:
            s3.upload_file(str(p), bucket, key)
else:
    print("Set upload_prefix and ensure upload_root exists.")
```

Addressing the same file across tools:

- `boto3`: `Bucket="ihv-cenic"`, `Key="IHV_UPLOAD/_sorted_data/BLOCKS/<...>/file.ext"`
- s3fs: `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/<...>/file.ext`
- AWS CLI:
  `aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/<...>/file.ext .`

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

Validation (2026-01-21): H4 sample exports under `~/mnt/ihv-cenic/BLOCKS/H4/2026-1-7/splat/`
include `exports/splat.ply` files with standard Nerfstudio PLY headers (`binary_little_endian`,
`end_header`). No block-specific fixes were required based on header inspection; open in your
preferred viewer (Meshlab/CloudCompare) ere required based on header inspection; open in your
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

## Helm (future work)

Helm packaging for Argo workflows is parked under splat/\_wip. It is intentionally out of the
main stack until we revisit it.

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
