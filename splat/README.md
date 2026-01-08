README.md

# Gaussian Splatting on NRP/Nautilus Kubernetes (COLMAP → 3DGS)

This repo is a framework for running a reproducible, per-scene pipeline on the NRP/Nautilus Kubernetes cluster:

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

### Job B: `train-3dgs` (GPU)

- Reads COLMAP results from `/work/colmap/...`
- Converts to trainer format (if needed)
- Trains gaussians
- Writes outputs to `/work/out/...`
- Uploads to Ceph S3

Why two Jobs?

- Better GPU utilization (GPU only used for training)
- Easier retries and debugging (rerun a single stage)
- Clear resource sizing for each stage

---

## Repository layout (suggested)

.
├── images/
│ ├── colmap-runner/ # Dockerfile + scripts for COLMAP stage
│ └── splat-trainer/ # Dockerfile + scripts for training stage
├── k8s/
│ ├── pvc.yaml
│ ├── secrets/
│ │ ├── s3-credentials-secret.yaml (template)
│ │ └── image-pull-secret.yaml (optional)
│ ├── jobs/
│ │ ├── colmap-sfm.job.yaml
│ │ ├── train-3dgs.job.yaml
│ │ └── upload.job.yaml (optional if you prefer separate upload step)
│ └── kustomization.yaml # optional
├── scripts/
│ ├── submit_scene.sh # submits jobs in order and waits
│ ├── wait_job.sh
│ ├── s3_sync_down.sh
│ ├── s3_sync_up.sh
│ └── scene_env.sh # scene-specific env vars
└── configs/
├── colmap.yaml # COLMAP params presets (sequential vs unordered)
└── train.yaml # trainer params presets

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
- A container registry you can push to (NRP GitLab registry is common, but any accessible registry works)

---

## Cluster policy notes (read before running)

- Prefer **Jobs** for real compute. Standalone pods are typically treated as interactive/debug and may be cleaned up.
- Do not use “manual mode” Jobs like `sleep infinity`; jobs should run meaningful commands and exit.

(These policies can change; rely on the current Nautilus docs for the authoritative wording.)

---

## Storage plan

### Option A (recommended): Workspace PVC + Ceph S3 for durable I/O

- PVC holds: COLMAP database, sparse model, undistorted images, trainer cache, outputs
- Ceph S3 holds: input images and final artifacts per scene

PVC access mode choice:

- If jobs run sequentially (Job A then Job B), `ReadWriteOnce` block storage is usually enough.
- If you want to mount the same volume from multiple pods at once, use a `ReadWriteMany` filesystem PVC (CephFS).

### Suggested per-scene directory structure on the PVC

/work
/input/images
/colmap
database.db
/sparse
/dense (optional)
/undistorted (optional)
/train
/data (converted format)
/runs/<run_id>
/out
/checkpoints
/gaussians
/renders
/logs

---

## Install / Setup (scaffold)

### 1) Create PVC

Edit `k8s/pvc.yaml` for size and storageClass, then:

```bash
kubectl apply -f k8s/pvc.yaml

2) Create S3 credentials secret

Template file: k8s/secrets/s3-credentials-secret.yaml (fill in values or create via CLI)

Example via CLI:

kubectl create secret generic s3-credentials \
  --from-literal=AWS_ACCESS_KEY_ID='...' \
  --from-literal=AWS_SECRET_ACCESS_KEY='...'

If you need to set a Ceph S3 endpoint, you can pass it as an env var (example):

kubectl patch secret s3-credentials -p='{"stringData":{"S3_ENDPOINT_URL":"http://<in-cluster-ceph-s3-endpoint>"}}'

3) (Optional) Registry image pull secret

Only needed if your container images are in a private registry:

kubectl create secret docker-registry regcred \
  --docker-server=<registry> \
  --docker-username=<user> \
  --docker-password=<token> \
  --docker-email=<email>

4) Build and push images

Build:

docker build -t <registry>/<namespace>/colmap-runner:latest images/colmap-runner
docker build -t <registry>/<namespace>/splat-trainer:latest images/splat-trainer

Push:

docker push <registry>/<namespace>/colmap-runner:latest
docker push <registry>/<namespace>/splat-trainer:latest


⸻

Configure a scene (scaffold)

We assume each scene is stored in Ceph S3 as:
 • s3://<bucket>/scenes/<scene_id>/images/  (inputs)
 • s3://<bucket>/scenes/<scene_id>/artifacts/ (outputs)

Set scene-specific values in one place (recommended):
 • scripts/scene_env.sh exports:
 • SCENE_ID
 • S3_BUCKET
 • S3_PREFIX_IN
 • S3_PREFIX_OUT
 • RUN_ID
 • any COLMAP/training presets you want

⸻

Run the pipeline (recommended: sequential Jobs)

1) Submit COLMAP Job

kubectl apply -f k8s/jobs/colmap-sfm.job.yaml
./scripts/wait_job.sh colmap-sfm-${SCENE_ID}

2) Submit Training Job (GPU)

kubectl apply -f k8s/jobs/train-3dgs.job.yaml
./scripts/wait_job.sh train-3dgs-${SCENE_ID}

3) Upload artifacts (if not done inside the training job)

kubectl apply -f k8s/jobs/upload.job.yaml
./scripts/wait_job.sh upload-${SCENE_ID}


⸻

Resource sizing (starting point)

COLMAP Job (CPU/RAM heavy):
 • CPU: 16–64 cores
 • RAM: 64–256 GiB

Training Job (GPU heavy):
 • GPU: 1
 • CPU: 8–16 cores
 • RAM: 32–64 GiB

Tune based on:
 • image count / resolution
 • matching strategy (sequential vs exhaustive)
 • trainer memory footprint

⸻

Performance tuning checklist

COLMAP
 • Use sequential matching for video-like frames
 • Consider downscaling for SfM (keep originals if trainer benefits)
 • Keep database + images on PVC (avoid streaming directly from object storage)
 • Prefer fast local scratch when available (node-local ephemeral + PVC for persist)

Training
 • Ensure data is local on the PVC before training begins
 • Enable mixed precision if supported by your trainer
 • Save checkpoints periodically (so failed jobs don’t waste all time)

⸻

Debugging / operations

Get logs:

kubectl logs job/colmap-sfm-${SCENE_ID} -c colmap
kubectl logs job/train-3dgs-${SCENE_ID} -c trainer

Inspect outputs by launching a short-lived debug job that mounts the PVC (avoid long-running sleep loops).

Common failure points:
 • insufficient RAM during COLMAP mapping
 • slow I/O from object storage (ensure you stage to PVC first)
 • wrong GPU resource request or no GPU nodes available
 • path mismatches between conversion output and trainer input

⸻

Security notes
 • Keep S3 keys in Kubernetes Secrets; never bake into images.
 • Prefer least-privilege bucket access if possible (separate read-only for inputs vs write for outputs).

⸻

License

This repo’s glue code should be permissively licensed (MIT/Apache-2.0 recommended).
COLMAP and your chosen 3DGS implementation have their own licenses; ensure compatibility.

---

A few Nautilus policy items that directly influenced the framework (Jobs vs pods, interactive time limits, and avoiding sleep infinity) are documented in Nautilus user docs.  ￼ Ceph S3 access/credentials are described in the Ceph S3 docs.  ￼ GPU job behavior and GPU-type selection are covered in the GPU Pods docs.  ￼
```
