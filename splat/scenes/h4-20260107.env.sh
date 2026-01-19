#!/usr/bin/env bash
set -euo pipefail

# H4 (2026-01-07) scene defaults.
# No secrets here; assumes your namespace already has `s3-credentials` and your RWX PVC exists.

# Kubernetes
export K8S_NAMESPACE="${K8S_NAMESPACE:-ordingj}"
export PVC_NAME="${PVC_NAME:-splat-work}"

# If your images are in a private registry, set this to a docker-registry Secret name
# in your namespace (e.g. `gitlab-registry`).
export IMAGE_PULL_SECRET_NAME="${IMAGE_PULL_SECRET_NAME:-gitlab-registry}"

# Container images
# Trainer image is confirmed pushed; COLMAP image should be built with the matching tag.
export COLMAP_IMAGE="${COLMAP_IMAGE:-gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260109-120455}"
export TRAIN_IMAGE="${TRAIN_IMAGE:-gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260113-0000-gsplat9}"

# Scene identifiers
export SCENE_ID="${SCENE_ID:-H4-2026-01-07}"
export RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# Ceph S3
export S3_BUCKET="${S3_BUCKET:-ihv-splat-ordingj-e9076de2}"
export S3_PREFIX_IN="${S3_PREFIX_IN:-BLOCKS/H4/2026-1-7/images/}"
export S3_PREFIX_OUT="${S3_PREFIX_OUT:-BLOCKS/H4/2026-1-7/splat/${RUN_ID}/}"
export S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"

# COLMAP preset (must exist in splat/configs/colmap.yaml)
export COLMAP_PRESET="${COLMAP_PRESET:-sequential}"

# GPU count for COLMAP (enables GPU-accelerated feature extraction/matching)
export COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-1}"

# GPU count for trainer
export TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-1}"

# Ensure PLY export is enabled for splatfacto runs
export EXPORT_ARTIFACTS="${EXPORT_ARTIFACTS:-1}"
export EXPORT_GAUSSIAN_SPLAT="${EXPORT_GAUSSIAN_SPLAT:-1}"
