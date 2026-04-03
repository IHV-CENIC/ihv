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

---

## Goals

- Fast turnaround vs. local runs by using cluster CPU/GPU resources
- Reproducible runs (same containers + configs)
- Resumable workflow with clear artifacts per scene
- No proprietary tooling: only free/open-source software

---

## Non-goals

- Distributed COLMAP across multiple nodes (COLMAP is not designed for multi-node scaling)
- Multi-GPU training unless your chosen 3DGS implementation truly supports it well
- Building a full data ingestion UI (this repo focuses on repeatable batch jobs)

---

## Architecture

Per scene, we run two Jobs sharing a workspace PVC:

### Job A: `colmap-sfm` (CPU/RAM)

- Downloads images from Ceph S3 → `/work/input/images`
- Runs COLMAP feature extraction / matching / mapping
- Writes outputs to `/work/colmap/...`
- Uploads COLMAP artifacts + logs back to Ceph S3 under `S3_PREFIX_OUT` (can be disabled with
  `UPLOAD_S3=0`)

### Job B: `train-3dgs` (GPU)

- Reads COLMAP results from `/work/colmap/...`
- Converts to trainer format (if needed)
- Trains gaussians (default implementation uses Nerfstudio `splatfacto`)
- Writes outputs to `/work/out/...`
- Uploads to Ceph S3

Why two Jobs?

- Better GPU utilization (GPU only used for training)
- Easier retries and debugging (rerun a single stage)
- Clear resource sizing for each stage

---

## Repository layout (suggested)

. ├── images/ │ ├── colmap-runner/ # Dockerfile + scripts for COLMAP stage │ └──
splat-trainer/ # Dockerfile + scripts for training stage ├── k8s/ │ ├── pvc.yaml │ ├── secrets/
│ │ ├── s3-credentials-secret.yaml (template) │ │ └── image-pull-secret.yaml (optional) │ ├──
jobs/ │ │ ├── colmap-sfm.job.yaml │ │ ├── train-3dgs.job.yaml │ │ └── upload.job.yaml (optional
if you prefer separate upload step) │ └── kustomization.yaml # optional ├── scripts/ │ ├──
submit_scene.sh # submits jobs in order and waits │ ├── wait_job.sh │ ├── s3_sync_down.sh │ ├──
s3_sync_up.sh │ └── scene_env.sh # scene-specific env vars └── configs/ ├── colmap.yaml #
COLMAP params presets (sequential vs unordered) └── train.yaml # trainer params presets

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
- A Ceph S3 bucket name you own (get/create via the Nautilus portal: https://nrp.ai/s3token/)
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
- Cleanup: runs can accumulate large intermediate data (`/work/input/images`, `/work/colmap`,
  `/work/out`). Prefer uploading results to S3, then delete or re-create the per-scene PVC to
  reclaim space.
- Debugging: you can mount the PVC using the debug pod
  ([splat/k8s/pods/debug-pvc.pod.yaml](splat/k8s/pods/debug-pvc.pod.yaml)) and inspect what’s
  consuming space.

### Suggested per-scene directory structure on the PVC

/work /input/images /colmap database.db /sparse /dense (optional) /undistorted (optional)
/train /data (converted format) /runs/<run_id> /out /checkpoints /gaussians /renders /logs

---

## Install / Setup (scaffold)

### 1) Create PVC

Edit `k8s/pvc.yaml` for size and `storageClassName`, then:

Default in this repo: `storageClassName: rook-cephfs-pacific` (CephFS RWX; west-coast).

```bash
kubectl apply -f k8s/pvc.yaml
```

### 2) Create S3 credentials secret

Template file: k8s/secrets/s3-credentials-secret.yaml.example (copy locally or create via CLI)

Example via CLI:

```bash
kubectl create secret generic s3-credentials \
  --from-literal=AWS_ACCESS_KEY_ID='...' \
  --from-literal=AWS_SECRET_ACCESS_KEY='...'
```

If you need to set a Ceph S3 endpoint, you can pass it as an env var (example):

````bash
# West pool (default) in-cluster endpoint (recommended for Jobs):
#   http://rook-ceph-rgw-nautiluss3.rook
# Outside-cluster (e.g., from your laptop):
#   https://s3-west.nrp-nautilus.io
# See: https://nrp.ai/documentation/userdocs/storage/ceph-s3/
kubectl -n <namespace> patch secret s3-credentials -p='{"stringData":{"S3_ENDPOINT_URL":"http://rook-ceph-rgw-nautiluss3.rook"}}'

Create a bucket (if you don’t already have one):

- Recommended: use the Nautilus portal: https://nrp.ai/s3token/
- Or create it in-cluster using your existing `s3-credentials` Secret:

```bash
export K8S_NAMESPACE=<namespace>
export S3_BUCKET=<your-bucket-name>

./splat/scripts/create_s3_bucket.sh
````

````

### 3) (Optional) Registry image pull secret

Only needed if your container images are in a private registry:

Template file: `k8s/secrets/image-pull-secret.yaml.example` (recommended: generate via CLI and keep the real file untracked)

```bash
kubectl create secret generic gitlab-git-ihv-cenic \
  --from-literal=username=<user> \
  --from-literal=token=<token> \
  --from-literal=.dockerconfigjson='<dockerconfigjson-json>'
````

### 4) Build and push images

Recommended: build in Kubernetes (no local Docker builds)

This is the recommended flow on Nautilus/NRP if you don’t want to build locally.

1. Create a combined GitLab auth secret in your namespace (needed to push and clone)

```bash
kubectl -n <namespace> create secret generic gitlab-git-ihv-cenic \
  --from-literal=username=<user> \
  --from-literal=token=<token> \
  --from-literal=.dockerconfigjson='<dockerconfigjson-json>'
```

If you already have a secret with `username`, `token`, and `.dockerconfigjson` data keys (for
example `gitlab-git-ihv-cenic`), you can use that as both `REGISTRY_SECRET_NAME` and
`GIT_CLONE_SECRET_NAME`.

2. Submit in-cluster builds (Kaniko)

```bash
export K8S_NAMESPACE=<namespace>
export REGISTRY_REPO=<registry>/<path>     # e.g. ghcr.io/<user> or registry.example.com/myteam
export REGISTRY_SECRET_NAME=gitlab-git-ihv-cenic

# Optional: if the Git repo is private, create a secret with `username` + `token`
# and set `GIT_CLONE_SECRET_NAME`.
# export GIT_CLONE_SECRET_NAME=gitlab-git-ihv-cenic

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

Configure a scene (scaffold)

We assume each scene is stored in Ceph S3 as:

- s3://{bucket}/scenes/{scene_id}/images/ (inputs)
- s3://{bucket}/scenes/{scene_id}/artifacts/ (outputs)

Set scene-specific values in one place (recommended): • scripts/scene_env.sh exports: •
SCENE_ID • S3_BUCKET • S3_PREFIX_IN • S3_PREFIX_OUT • RUN_ID • any COLMAP/training presets you
want

Alternative (recommended for reproducibility): a single scene manifest file.

- Example manifest: [splat/scenes/example-scene.json](splat/scenes/example-scene.json)
- Submit from manifest:

```bash
python3 splat/scripts/submit_scene_manifest.py splat/scenes/example-scene.json
```

---

Run the pipeline (recommended: submit script)

The manifests under `k8s/jobs/` are templates (they contain `__TOKENS__`). Use the submit
script, which renders the templates and submits the Jobs in order.

```bash
# From the splat/ directory
source ./scripts/scene_env.sh

# Optional: run uploads as a separate CPU Job (instead of inside the GPU pod)
# export SUBMIT_UPLOAD_JOB=1

./scripts/submit_scene.sh
```

---

## Run via Argo Workflows (available)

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
  -p colmapPreset=sequential \
  -p trainGpuCount=1 \
  -p sceneId=<scene-id> \
  -p runId=<run-id>
```

Kustomize option (per-scene overlays):

- Base: [splat/k8s/kustomization.yaml](splat/k8s/kustomization.yaml)
- Example overlay: [splat/k8s/overlays/example-scene](splat/k8s/overlays/example-scene)

Apply the example (edit values first):

```bash
kubectl apply -k splat/k8s/overlays/example-scene
```

---

## H4 quickstart (your local test dataset)

Local images (already on your machine):

- [splat/data/BLOCKS/H4/2026-1-7/images](splat/data/BLOCKS/H4/2026-1-7/images)

### Step 1: Upload H4 images to Ceph S3 (from your laptop)

Use the west HTTPS endpoint for laptop uploads (per NRP docs):
https://nrp.ai/documentation/userdocs/storage/ceph-s3/

Note: Nautilus documents an AWS CLI multipart upload issue that can surface as
`XAmzContentSHA256Mismatch` during `UploadPart`. The helper script uses the recommended
workaround (disable multipart for typical files) so uploads are reliable.

```bash
export S3_BUCKET=ihv-splat-ordingj-e9076de2
export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/images/
export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

chmod +x ./splat/scripts/upload_local_images.sh
./splat/scripts/upload_local_images.sh ./splat/data/BLOCKS/H4/2026-1-7/images
```

### Step 2: Run COLMAP → train on Nautilus

This uses the in-cluster endpoint stored in your `ordingj/s3-credentials` Secret:

- `S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook`

```bash
cd splat

export K8S_NAMESPACE=ordingj
export PVC_NAME=splat-work

export SCENE_ID=H4-2026-1-7
export RUN_ID=$(date +%Y%m%d-%H%M%S)

export S3_BUCKET=ihv-splat-ordingj-e9076de2
export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/images/
export S3_PREFIX_OUT=splat-artifacts/H4/2026-1-7/${RUN_ID}/
export S3_SECRET_NAME=s3-credentials

# You must set these to images you built/pushed to an accessible registry.
export COLMAP_IMAGE=<registry>/<path>/colmap-runner:<tag>
export TRAIN_IMAGE=<registry>/<path>/splat-trainer:<tag>
export TRAIN_GPU_COUNT=1
export COLMAP_PRESET=sequential

# Optional: run uploads outside the GPU pod
# export SUBMIT_UPLOAD_JOB=1

./scripts/submit_scene.sh
```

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
- COLMAP database: `/work/colmap/database.db`
- COLMAP sparse model root: `/work/colmap/sparse/` (we copy the first model to the Nerfstudio
  dataset)

What the trainer job generates:

- Nerfstudio dataset: `/work/train/nerfstudio` (symlinked images + copied COLMAP model +
  generated metadata)
- Training outputs: `/work/out/nerfstudio` (keep the entire directory; it contains experiment
  outputs such as configs, checkpoints/models, exports, renders, and metrics depending on
  method/settings)
- Logs: `/work/logs/ns-process-data.log`, `/work/logs/train.log`

For S3 uploads, the training container syncs the output directory to
`s3://$S3_BUCKET/$S3_PREFIX_OUT` when `UPLOAD_S3=1`.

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
  -p colmapPreset=sequential \
  -p trainGpuCount=1 \
  -p sceneId=<scene-id> \
  -p runId=<run-id>
```

---

Resource sizing (starting point)

COLMAP Job (CPU/RAM heavy): • CPU: 16–64 cores • RAM: 64–256 GiB

Training Job (GPU heavy): • GPU: 1 • CPU: 8–16 cores • RAM: 32–64 GiB

Tune based on: • image count / resolution • matching strategy (sequential vs exhaustive) •
trainer memory footprint

---

Performance tuning checklist

COLMAP • Use sequential matching for video-like frames • Consider downscaling for SfM (keep
originals if trainer benefits) • Keep database + images on PVC (avoid streaming directly from
object storage) • Prefer fast local scratch when available (node-local ephemeral + PVC for
persist)

Training • Ensure data is local on the PVC before training begins • Enable mixed precision if
supported by your trainer • Save checkpoints periodically (so failed jobs don’t waste all time)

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

License

This repo’s glue code should be permissively licensed (MIT/Apache-2.0 recommended). COLMAP and
your chosen 3DGS implementation have their own licenses; ensure compatibility.

---

A few Nautilus policy items that directly influenced the framework (Jobs vs pods, interactive
time limits, and avoiding sleep infinity) are documented in Nautilus user docs. Ceph S3
access/credentials are described in the Ceph S3 docs. GPU job behavior and GPU-type selection
are covered in the GPU Pods docs.
