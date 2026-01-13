#!/usr/bin/env bash
set -euo pipefail

# Submits COLMAP job then trainer job and waits for each.
# Requires env vars from `splat/scripts/scene_env.sh`.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "Missing required env var: ${name}" >&2
    exit 2
  fi
}

require K8S_NAMESPACE
require PVC_NAME
require SCENE_ID
require RUN_ID
require S3_BUCKET
require S3_PREFIX_OUT
require S3_SECRET_NAME

# escape_sed_repl escapes a string for safe insertion into a sed replacement.
# This prevents `sed` from treating user-provided args as metacharacters.
# Args:
#   $1: raw string
escape_sed_repl() {
  # Escape replacement strings for sed when using a '|' delimiter.
  # Escapes: backslash, ampersand, delimiter.
  local s="$1"
  s="${s//\\/\\\\}"
  s="${s//&/\\&}"
  s="${s//|/\\|}"
  printf '%s' "$s"
}

# K8s resource names must be lowercase RFC1123. Keep SCENE_ID as-is for S3 paths,
# but use a sanitized form for Job names.
SCENE_ID_K8S="$(printf '%s' "$SCENE_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-' | sed -e 's/^-\+//' -e 's/-\+$//')"
if [[ -z "$SCENE_ID_K8S" ]]; then
  echo "SCENE_ID becomes empty after sanitization; set SCENE_ID to something like 'h4'" >&2
  exit 2
fi

# Control which stages to run.
# - RUN_COLMAP=1 RUN_TRAIN=1 (default): full pipeline
# - RUN_COLMAP=1 RUN_TRAIN=0: run only COLMAP
# - RUN_COLMAP=0 RUN_TRAIN=1: run only TRAIN (expects COLMAP outputs already on the PVC)
RUN_COLMAP="${RUN_COLMAP:-1}"
RUN_TRAIN="${RUN_TRAIN:-1}"

# If you want to render manifests but not apply anything to the cluster, set:
#   RENDER_ONLY=1
# This is useful for quickly verifying templating (e.g., GPU requests, node selectors)
# without creating Jobs.
RENDER_ONLY="${RENDER_ONLY:-0}"

# If you want to submit Jobs but not block (e.g. to tail logs yourself), set:
#   WAIT_FOR_JOBS=0
WAIT_FOR_JOBS="${WAIT_FOR_JOBS:-1}"

if [[ "$RUN_COLMAP" == "1" ]]; then
  require COLMAP_IMAGE
  # Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
  if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
    echo "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)" >&2
    exit 2
  fi
  require COLMAP_PRESET
fi

if [[ "$RUN_TRAIN" == "1" ]]; then
  require TRAIN_IMAGE
fi

image_pull_secrets_block=""
if [[ -n "${IMAGE_PULL_SECRET_NAME:-}" ]]; then
  image_pull_secrets_block=$'      imagePullSecrets:\n        - name: '"${IMAGE_PULL_SECRET_NAME}"$'\n'
fi

namespace="$K8S_NAMESPACE"

# If you want to keep uploads out of the GPU pod (e.g., to free the node sooner), set:
#   SUBMIT_UPLOAD_JOB=1
# This will default the training job to UPLOAD_S3=0 and then run a separate upload Job.
SUBMIT_UPLOAD_JOB="${SUBMIT_UPLOAD_JOB:-0}"

if [[ -z "${TRAIN_UPLOAD_S3:-}" ]]; then
  if [[ "$SUBMIT_UPLOAD_JOB" == "1" ]]; then
    TRAIN_UPLOAD_S3="0"
  else
    TRAIN_UPLOAD_S3="1"
  fi
fi

export TRAIN_UPLOAD_S3

# Build GPU resource block for COLMAP if requested.
#
# Note: this affects *scheduling* only (injects an `nvidia.com/gpu` request/limit into the
# rendered Job YAML). Whether COLMAP actually uses the GPU is controlled separately by the
# preset flags in `splat/configs/colmap.yaml`.
COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-1}"
colmap_gpu_resources=""
if [[ "${COLMAP_GPU_COUNT}" -gt 0 ]]; then
  colmap_gpu_resources="nvidia.com/gpu: \"${COLMAP_GPU_COUNT}\""
fi

# Build node affinity blocks if requested
colmap_node_affinity=""
if [[ -n "${COLMAP_NODE_SELECTOR:-}" ]]; then
  # Simple nodeSelector (for exact matches)
  colmap_node_affinity="      nodeSelector:
        ${COLMAP_NODE_SELECTOR}
"
fi

train_node_affinity=""
if [[ -n "${TRAIN_NODE_SELECTOR:-}" ]]; then
  train_node_affinity="      nodeSelector:
        ${TRAIN_NODE_SELECTOR}
"
fi

# render expands placeholders in a YAML template and writes the result to stdout.
# Args:
#   $1: template file path
render() {
  local src="$1"
  # Replace placeholders. Use perl for the multi-line imagePullSecrets block because
  # BSD/macOS sed can't safely handle embedded newlines in the replacement string.
  IMAGE_PULL_SECRETS_BLOCK="$image_pull_secrets_block" \
  COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
  COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
  TRAIN_NODE_AFFINITY="$train_node_affinity" \
  perl -0777 -pe 's/^[ \t]*# __IMAGE_PULL_SECRETS_BLOCK__\n/$ENV{IMAGE_PULL_SECRETS_BLOCK}/m; s/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m' "$src" | \
    sed \
      -e "s|__PVC_NAME__|${PVC_NAME}|g" \
      -e "s|__SCENE_ID__|${SCENE_ID_K8S}|g" \
      -e "s|__RUN_ID__|${RUN_ID}|g" \
      -e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
      -e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN:-}|g" \
      -e "s|__S3_PREFIX_IN_SOURCES__|${S3_PREFIX_IN_SOURCES:-}|g" \
      -e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g" \
      -e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
      -e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g" \
      -e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
      -e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g" \
      -e "s|__COLMAP_MATCHING__|${COLMAP_MATCHING:-}|g" \
      -e "s|__SKIP_SFM_IF_PRESENT__|${SKIP_SFM_IF_PRESENT:-0}|g" \
      -e "s|__FORCE_SFM__|${FORCE_SFM:-0}|g" \
      -e "s|__COLMAP_S3_CHECKPOINT_AFTER_PHASES__|${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}|g" \
      -e "s|__COLMAP_S3_CHECKPOINT_EVERY_SECONDS__|${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
      -e "s|__COLMAP_DOWNSCALE_MAX_DIM__|${COLMAP_DOWNSCALE_MAX_DIM:-}|g" \
      -e "s|__COLMAP_DOWNSCALE_KEEP_ORIGINALS__|${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}|g" \
      -e "s|__COLMAP_DOWNSCALE_JPEG_QUALITY__|${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}|g" \
      -e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT:-1}|g" \
      -e "s|__TRAIN_UPLOAD_S3__|${TRAIN_UPLOAD_S3}|g" \
      -e "s|__NS_PROCESS_ARGS__|$(escape_sed_repl "${NS_PROCESS_ARGS:-}")|g" \
      -e "s|__NS_TRAIN_ARGS__|$(escape_sed_repl "${NS_TRAIN_ARGS:-}")|g" \
      -e "s|__EXTRACT_VIDEO_FRAMES__|${EXTRACT_VIDEO_FRAMES:-0}|g" \
      -e "s|__VIDEO_FPS__|${VIDEO_FPS:-}|g" \
      -e "s|__VIDEO_FRAME_INTERVAL__|${VIDEO_FRAME_INTERVAL:-}|g" \
      -e "s|__VIDEO_FRAME_QUALITY__|${VIDEO_FRAME_QUALITY:-95}|g" \
      -e "s|__SAVE_CHECKPOINT_INTERVAL__|${SAVE_CHECKPOINT_INTERVAL:-5000}|g" \
      -e "s|__MAX_NUM_CHECKPOINTS__|${MAX_NUM_CHECKPOINTS:-3}|g" \
      -e "s|__TRAIN_S3_CHECKPOINT_EVERY_SECONDS__|${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
      -e "s|__EXPORT_ARTIFACTS__|${EXPORT_ARTIFACTS:-1}|g" \
      -e "s|__EXPORT_POINT_CLOUD__|${EXPORT_POINT_CLOUD:-1}|g" \
      -e "s|__EXPORT_GAUSSIAN_SPLAT__|${EXPORT_GAUSSIAN_SPLAT:-1}|g" \
      -e "s|__EXPORT_VIDEO__|${EXPORT_VIDEO:-0}|g"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

# PVC
render "${root}/k8s/pvc.yaml" > "${tmpdir}/pvc.yaml"

# Jobs
render "${root}/k8s/jobs/colmap-sfm.job.yaml" > "${tmpdir}/colmap-sfm.job.yaml"
render "${root}/k8s/jobs/train-3dgs.job.yaml" > "${tmpdir}/train-3dgs.job.yaml"
render "${root}/k8s/jobs/upload.job.yaml" > "${tmpdir}/upload.job.yaml"

if [[ "$RENDER_ONLY" == "1" ]]; then
  echo "Rendered manifests in: ${tmpdir}" >&2
  # Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
  cat "${tmpdir}/colmap-sfm.job.yaml"
  exit 0
fi

kubectl -n "$namespace" apply -f "${tmpdir}/pvc.yaml"

colmap_job="colmap-sfm-${SCENE_ID_K8S}-${RUN_ID}"
train_job="train-3dgs-${SCENE_ID_K8S}-${RUN_ID}"
upload_job="upload-${SCENE_ID_K8S}-${RUN_ID}"

echo "Jobs: colmap=${colmap_job} train=${train_job} upload=${upload_job} (WAIT_FOR_JOBS=${WAIT_FOR_JOBS})" >&2

if [[ "$RUN_COLMAP" == "1" ]]; then
  kubectl -n "$namespace" apply -f "${tmpdir}/colmap-sfm.job.yaml"
  if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
    "${here}/wait_job.sh" "$colmap_job" "$namespace"
  fi
fi

if [[ "$RUN_TRAIN" == "1" ]]; then
  kubectl -n "$namespace" apply -f "${tmpdir}/train-3dgs.job.yaml"
  if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
    "${here}/wait_job.sh" "$train_job" "$namespace"
  fi

  if [[ "$SUBMIT_UPLOAD_JOB" == "1" ]]; then
    kubectl -n "$namespace" apply -f "${tmpdir}/upload.job.yaml"
    if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
      "${here}/wait_job.sh" "$upload_job" "$namespace"
    fi
  fi
fi

echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2

