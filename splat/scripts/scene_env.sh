#!/usr/bin/env bash
set -euo pipefail

# Source this file before calling `submit_scene.sh`.
# Keep values scene-specific. Avoid committing secrets.

# Optional: load site-local defaults (untracked). See `scripts/site_env.sh.example`.
if [[ -f "$(dirname "${BASH_SOURCE[0]}")/site_env.sh" ]]; then
	# shellcheck disable=SC1091
	source "$(dirname "${BASH_SOURCE[0]}")/site_env.sh"
fi

# Kubernetes
export K8S_NAMESPACE="${K8S_NAMESPACE:-default}"
export PVC_NAME="${PVC_NAME:-splat-work}"

# Optional: image pull secret (only needed for private registries)
export IMAGE_PULL_SECRET_NAME="${IMAGE_PULL_SECRET_NAME:-}"

# Container images (set to your registry)
export COLMAP_IMAGE="${COLMAP_IMAGE:-REPLACE_ME/colmap-runner:latest}"
export TRAIN_IMAGE="${TRAIN_IMAGE:-REPLACE_ME/splat-trainer:latest}"

# Scene identifiers
export SCENE_ID="${SCENE_ID:-example-scene}"
export RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# S3 / Ceph
export S3_BUCKET="${S3_BUCKET:-REPLACE_ME_BUCKET}"

# Single-source mode: set S3_PREFIX_IN to a single S3 prefix
export S3_PREFIX_IN="${S3_PREFIX_IN:-path/to/images/}"

# Multi-source mode: set S3_PREFIX_IN_SOURCES to a comma-separated list of S3 prefixes
# Example: "BLOCKS/H4/2026-1-7/mini/images/,BLOCKS/H4/2026-1-7/m3m/images/,BLOCKS/H4/2026-1-7/360/images/"
# Leave empty for single-source mode
export S3_PREFIX_IN_SOURCES="${S3_PREFIX_IN_SOURCES:-}"

export S3_PREFIX_OUT="${S3_PREFIX_OUT:-splat-artifacts/${SCENE_ID}/${RUN_ID}/}"

# Optional: Ceph S3 endpoint URL (leave empty for AWS default)
# NOTE: For Nautilus Ceph S3, prefer setting `S3_ENDPOINT_URL` in the Kubernetes Secret
# (so in-cluster Jobs automatically use the fast internal endpoint).
# Prefer setting this in the Kubernetes Secret (s3-credentials) as S3_ENDPOINT_URL.
# In-cluster (west/default, recommended): http://rook-ceph-rgw-nautiluss3.rook
# Outside-cluster: https://s3-west.nrp-nautilus.io
export S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-}"

# Secret containing AWS creds (+ optional S3 endpoint)
export S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"

# COLMAP preset (must exist in splat/configs/colmap.yaml)
export COLMAP_PRESET="${COLMAP_PRESET:-sequential}"

# Optional: GPU count for COLMAP job (for GPU-accelerated feature extraction/matching)
# Set to 0 or leave empty for CPU-only COLMAP
# Note: GPU-accelerated COLMAP requires CUDA-enabled COLMAP build
export COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-0}"

# Video frame extraction (if EXTRACT_VIDEO_FRAMES=1)
# Videos should be placed in /work/input/videos/ or downloaded from S3_PREFIX_IN_VIDEOS
export EXTRACT_VIDEO_FRAMES="${EXTRACT_VIDEO_FRAMES:-0}"
export VIDEO_FPS="${VIDEO_FPS:-}"  # Extract at specified fps (e.g., 1, 2, 5)
export VIDEO_FRAME_INTERVAL="${VIDEO_FRAME_INTERVAL:-}"  # Or extract every Nth frame (e.g., 30)
export VIDEO_FRAME_QUALITY="${VIDEO_FRAME_QUALITY:-95}"  # JPEG quality (1-100)

# GPU count for trainer job
export TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-1}"
# Nerfstudio checkpoint saving
# Set SAVE_CHECKPOINT_INTERVAL to enable periodic checkpoint saving (in iterations)
# Example: 5000 = save every 5000 steps
# Leave empty or set to 0 to disable periodic checkpoints (only saves final model)
export SAVE_CHECKPOINT_INTERVAL="${SAVE_CHECKPOINT_INTERVAL:-5000}"

# Maximum number of checkpoints to keep (older ones are auto-deleted)
export MAX_NUM_CHECKPOINTS="${MAX_NUM_CHECKPOINTS:-3}"
# Optional: export additional artifacts beyond default Nerfstudio outputs
# Set EXPORT_ARTIFACTS=1 to enable automatic exports after training
export EXPORT_ARTIFACTS="${EXPORT_ARTIFACTS:-0}"

# Control which artifacts to export (only if EXPORT_ARTIFACTS=1)
export EXPORT_POINT_CLOUD="${EXPORT_POINT_CLOUD:-1}"           # Export point cloud (if supported)
export EXPORT_GAUSSIAN_SPLAT="${EXPORT_GAUSSIAN_SPLAT:-1}"     # Export Gaussian splat PLY (splatfacto)
export EXPORT_VIDEO="${EXPORT_VIDEO:-0}"                       # Export rendered video (requires camera path)

# Optional: custom args for exports
export EXPORT_POINT_CLOUD_ARGS="${EXPORT_POINT_CLOUD_ARGS:-}"
export EXPORT_GAUSSIAN_SPLAT_ARGS="${EXPORT_GAUSSIAN_SPLAT_ARGS:-}"
export EXPORT_VIDEO_ARGS="${EXPORT_VIDEO_ARGS:---camera-path-filename camera_path.json}"

# Optional: Node affinity for COLMAP job (e.g., prefer high-memory nodes)
# Leave empty to disable node affinity
# Example: export COLMAP_NODE_SELECTOR="node.kubernetes.io/instance-type=highmem"
export COLMAP_NODE_SELECTOR="${COLMAP_NODE_SELECTOR:-}"

# Optional: Node affinity for trainer job (e.g., specific GPU types)
# Leave empty to disable node affinity
# Example: export TRAIN_NODE_SELECTOR="nvidia.com/gpu.product=Tesla-V100"
export TRAIN_NODE_SELECTOR="${TRAIN_NODE_SELECTOR:-}"
