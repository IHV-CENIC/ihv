#!/usr/bin/env bash
set -euo pipefail

# Submits a "scene runner" job that orchestrates COLMAP -> TRAIN inside the cluster.
# This keeps your local machine free: once the Job is created, you can disconnect.
#
# Requires env vars from splat/scripts/scene_env.sh (same as submit_scene.sh).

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
require COLMAP_IMAGE
require TRAIN_IMAGE
require SCENE_ID
require RUN_ID
require S3_BUCKET
# Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
  echo "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)" >&2
  exit 2
fi
require S3_PREFIX_OUT
require S3_SECRET_NAME
require COLMAP_PRESET

TRAIN_GPU_COUNT="${TRAIN_GPU_COUNT:-1}"

# `COLMAP_GPU_COUNT` controls scheduling only (adds an `nvidia.com/gpu` request/limit to the
# COLMAP Job). The COLMAP preset controls whether COLMAP uses GPU SIFT extraction/matching.
# Set to 0 to force CPU-only COLMAP.
COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-1}"
IMAGE_PULL_SECRET_NAME="${IMAGE_PULL_SECRET_NAME:-}"
SUBMIT_UPLOAD_JOB="${SUBMIT_UPLOAD_JOB:-0}"
KUBECTL_IMAGE="${KUBECTL_IMAGE:-bitnami/kubectl:latest}"

# K8s resource names must be lowercase RFC1123. Keep SCENE_ID/RUN_ID as-is for S3 paths,
# but use sanitized forms for Job names.
SCENE_ID_K8S="$(printf '%s' "$SCENE_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-' | sed -e 's/^[-]\+//' -e 's/[-]\+$//')"
RUN_ID_K8S="$(printf '%s' "$RUN_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-' | sed -e 's/^[-]\+//' -e 's/[-]\+$//')"

# Build GPU resource block for COLMAP if requested.
# Injected into templates via the `__COLMAP_GPU_RESOURCES__` placeholder.
colmap_gpu_resources=""
if [[ "${COLMAP_GPU_COUNT}" -gt 0 ]]; then
  colmap_gpu_resources="nvidia.com/gpu: \"${COLMAP_GPU_COUNT}\""
fi

# Build node affinity blocks if requested
colmap_node_affinity=""
if [[ -n "${COLMAP_NODE_SELECTOR:-}" ]]; then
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
  COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
  COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
  TRAIN_NODE_AFFINITY="$train_node_affinity" \
  perl -0777 -pe 's/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m' "$src" | \
  sed \
    -e "s|__K8S_NAMESPACE__|${K8S_NAMESPACE}|g" \
    -e "s|__PVC_NAME__|${PVC_NAME}|g" \
    -e "s|__KUBECTL_IMAGE__|${KUBECTL_IMAGE}|g" \
    -e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g" \
    -e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
    -e "s|__SCENE_ID__|${SCENE_ID}|g" \
    -e "s|__SCENE_ID_K8S__|${SCENE_ID_K8S}|g" \
    -e "s|__RUN_ID__|${RUN_ID}|g" \
    -e "s|__RUN_ID_K8S__|${RUN_ID_K8S}|g" \
    -e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
    -e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN:-}|g" \
    -e "s|__S3_PREFIX_IN_SOURCES__|${S3_PREFIX_IN_SOURCES:-}|g" \
    -e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g" \
    -e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
    -e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g" \
    -e "s|__COLMAP_MATCHING__|${COLMAP_MATCHING:-}|g" \
    -e "s|__SKIP_SFM_IF_PRESENT__|${SKIP_SFM_IF_PRESENT:-0}|g" \
    -e "s|__FORCE_SFM__|${FORCE_SFM:-0}|g" \
    -e "s|__COLMAP_S3_CHECKPOINT_AFTER_PHASES__|${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}|g" \
    -e "s|__COLMAP_S3_CHECKPOINT_EVERY_SECONDS__|${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
    -e "s|__COLMAP_DOWNSCALE_MAX_DIM__|${COLMAP_DOWNSCALE_MAX_DIM:-}|g" \
    -e "s|__COLMAP_DOWNSCALE_KEEP_ORIGINALS__|${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}|g" \
    -e "s|__COLMAP_DOWNSCALE_JPEG_QUALITY__|${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}|g" \
    -e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT}|g" \
    -e "s|__IMAGE_PULL_SECRET_NAME__|${IMAGE_PULL_SECRET_NAME}|g" \
    -e "s|__SUBMIT_UPLOAD_JOB__|${SUBMIT_UPLOAD_JOB}|g" \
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

render "${root}/k8s/rbac/scene-runner.rbac.yaml" > "${tmpdir}/rbac.yaml"
render "${root}/k8s/jobs/scene-runner.job.yaml" > "${tmpdir}/runner.yaml"

kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/rbac.yaml"
kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/runner.yaml"

echo "Submitted scene runner job (server-side)." >&2
echo "Track it with:" >&2
echo "  kubectl -n ${K8S_NAMESPACE} get job scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}" >&2
echo "  kubectl -n ${K8S_NAMESPACE} logs -l job-name=scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} --all-containers --tail=200" >&2
echo "  ./splat/scripts/check_job.sh scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} ${K8S_NAMESPACE}" >&2
