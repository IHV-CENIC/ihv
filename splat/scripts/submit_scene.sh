#!/usr/bin/env bash
set -euo pipefail

# Submits COLMAP job then trainer job and waits for each.
# Requires env vars from `splat/scripts/scene_env.sh`.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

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
require S3_PREFIX_IN
require S3_PREFIX_OUT
require S3_SECRET_NAME
require COLMAP_PRESET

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

render() {
  local src="$1"
  # Replace __TOKEN__ placeholders.
  sed \
    -e "s|__PVC_NAME__|${PVC_NAME}|g" \
    -e "s|__SCENE_ID__|${SCENE_ID}|g" \
    -e "s|__RUN_ID__|${RUN_ID}|g" \
    -e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
    -e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN}|g" \
    -e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g" \
    -e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
    -e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g" \
    -e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
    -e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g" \
    -e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT:-1}|g" \
    -e "s|__TRAIN_UPLOAD_S3__|${TRAIN_UPLOAD_S3}|g" \
    "$src"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

# PVC
render "${root}/k8s/pvc.yaml" > "${tmpdir}/pvc.yaml"

# Jobs
render "${root}/k8s/jobs/colmap-sfm.job.yaml" > "${tmpdir}/colmap-sfm.job.yaml"
render "${root}/k8s/jobs/train-3dgs.job.yaml" > "${tmpdir}/train-3dgs.job.yaml"
render "${root}/k8s/jobs/upload.job.yaml" > "${tmpdir}/upload.job.yaml"

kubectl -n "$namespace" apply -f "${tmpdir}/pvc.yaml"

colmap_job="colmap-sfm-${SCENE_ID}-${RUN_ID}"
train_job="train-3dgs-${SCENE_ID}-${RUN_ID}"
upload_job="upload-${SCENE_ID}-${RUN_ID}"

kubectl -n "$namespace" apply -f "${tmpdir}/colmap-sfm.job.yaml"
"${here}/wait_job.sh" "$colmap_job" "$namespace"

kubectl -n "$namespace" apply -f "${tmpdir}/train-3dgs.job.yaml"
"${here}/wait_job.sh" "$train_job" "$namespace"

if [[ "$SUBMIT_UPLOAD_JOB" == "1" ]]; then
  kubectl -n "$namespace" apply -f "${tmpdir}/upload.job.yaml"
  "${here}/wait_job.sh" "$upload_job" "$namespace"
fi

echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2

