#!/usr/bin/env bash
set -euo pipefail

# H4 (2026-01-07) scene defaults with multi-source support.
# This example shows how to configure multiple data sources (mini, m3m, 360).
# No secrets here; assumes your namespace already has `s3-credentials` and your RWX PVC exists.

# Kubernetes
export K8S_NAMESPACE="${K8S_NAMESPACE:-ordingj}"
export PVC_NAME="${PVC_NAME:-splat-work}"

# If your images are in a private registry, set this to a docker-registry Secret name
# in your namespace (e.g. `gitlab-registry`).
export IMAGE_PULL_SECRET_NAME="${IMAGE_PULL_SECRET_NAME:-gitlab-registry}"

# Container images
export COLMAP_IMAGE="${COLMAP_IMAGE:-gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/colmap-runner:20260109-120455}"
export TRAIN_IMAGE="${TRAIN_IMAGE:-gitlab-registry.nrp-nautilus.io/ordingj/ihv-splat/splat-trainer:20260113-0000-gsplat9}"

# Scene identifiers
export SCENE_ID="${SCENE_ID:-H4-2026-01-07}"
export RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# Ceph S3
export S3_BUCKET="${S3_BUCKET:-ihv-splat-ordingj-e9076de2}"
export S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"

# Data source selection
# Set SOURCE_NAME to process a single source, or leave empty to combine all available sources.
# Valid source names: 'mini', 'm3m', '360'
export SOURCE_NAME="${SOURCE_NAME:-}"  # Empty = combine all sources

# Source-specific S3 prefixes (will be combined if SOURCE_NAME is empty)
export S3_PREFIX_IN_MINI="${S3_PREFIX_IN_MINI:-BLOCKS/H4/2026-1-7/mini/images/}"
export S3_PREFIX_IN_M3M="${S3_PREFIX_IN_M3M:-BLOCKS/H4/2026-1-7/m3m/images/}"
export S3_PREFIX_IN_360="${S3_PREFIX_IN_360:-BLOCKS/H4/2026-1-7/360/images/}"

# Computed: actual S3_PREFIX_IN based on SOURCE_NAME
if [[ -n "${SOURCE_NAME}" ]]; then
  # Single source mode
  case "${SOURCE_NAME}" in
    mini)
      export S3_PREFIX_IN="${S3_PREFIX_IN_MINI}"
      ;;
    m3m)
      export S3_PREFIX_IN="${S3_PREFIX_IN_M3M}"
      ;;
    360)
      export S3_PREFIX_IN="${S3_PREFIX_IN_360}"
      ;;
    *)
      echo "ERROR: Invalid SOURCE_NAME='${SOURCE_NAME}'. Valid values: mini, m3m, 360" >&2
      exit 1
      ;;
  esac
  # Include source in output path
  export S3_PREFIX_OUT="${S3_PREFIX_OUT:-BLOCKS/H4/2026-1-7/${SOURCE_NAME}/splat/${RUN_ID}/}"
else
  # Multi-source mode: combine all sources
  # The scripts will need to download from multiple prefixes
  export S3_PREFIX_IN_SOURCES="${S3_PREFIX_IN_MINI},${S3_PREFIX_IN_M3M},${S3_PREFIX_IN_360}"
  export S3_PREFIX_IN=""  # Signal multi-source mode
  export S3_PREFIX_OUT="${S3_PREFIX_OUT:-BLOCKS/H4/2026-1-7/combined/splat/${RUN_ID}/}"
fi

# COLMAP preset (must exist in splat/configs/colmap.yaml)
export COLMAP_PRESET="${COLMAP_PRESET:-sequential}"

# GPU count for COLMAP (enables GPU-accelerated feature extraction/matching)
export COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-1}"

# GPU count for trainer
export TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-1}"

# Ensure PLY export is enabled for splatfacto runs
export EXPORT_ARTIFACTS="${EXPORT_ARTIFACTS:-1}"
export EXPORT_GAUSSIAN_SPLAT="${EXPORT_GAUSSIAN_SPLAT:-1}"
