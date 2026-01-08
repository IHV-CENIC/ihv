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

# Container images (set to your registry)
export COLMAP_IMAGE="${COLMAP_IMAGE:-REPLACE_ME/colmap-runner:latest}"
export TRAIN_IMAGE="${TRAIN_IMAGE:-REPLACE_ME/splat-trainer:latest}"

# Scene identifiers
export SCENE_ID="${SCENE_ID:-example-scene}"
export RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# S3 / Ceph
export S3_BUCKET="${S3_BUCKET:-REPLACE_ME_BUCKET}"
export S3_PREFIX_IN="${S3_PREFIX_IN:-path/to/images/}"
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

# GPU count for trainer job
export TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-1}"
