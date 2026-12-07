#!/usr/bin/env bash
# Copy the tracked Dockerfile and build files of one notebook image into its build ConfigMap.
# The build Job of the image copies that ConfigMap into its Kaniko context.
# Usage: notebooks/scripts/sync_image_build_context.sh <yolo|sam3|nerfstudio>
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
NOTEBOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
profile="${1:-}"

context_files=()
case "${profile}" in
  yolo)
    context_files=(
      "${NOTEBOOKS_DIR}/workflows/ultralytics_yolov8_quickstart_workflow.ipynb"
      "${NOTEBOOKS_DIR}/workflows/yolo_training_inference_workflow.ipynb"
      "${NOTEBOOKS_DIR}/workflows/yolov8_custom_object_detection_workflow.ipynb"
      "${NOTEBOOKS_DIR}/workflows/yolo26_vineyard_semantic_workflow.ipynb"
      "${NOTEBOOKS_DIR}/generators/vineyard_semantic_dataset.py"
    )
    ;;
  sam3 | nerfstudio) ;;
  *)
    echo "usage: sync_image_build_context.sh <yolo|sam3|nerfstudio>" >&2
    exit 2
    ;;
esac

# Each source is KEY=PATH. The Dockerfile key lets the Job copy the whole context at once.
sources=("Dockerfile=${NOTEBOOKS_DIR}/images/Dockerfile.${profile}-jupyterhub")
for path in ${context_files[@]+"${context_files[@]}"}; do
  sources+=("$(basename "${path}")=${path}")
done
configmap_args=()
for source in "${sources[@]}"; do
  if [[ ! -f "${source#*=}" ]]; then
    echo "missing tracked build file: ${source#*=}" >&2
    exit 1
  fi
  configmap_args+=("--from-file=${source}")
done

kubectl -n "${NAMESPACE}" create configmap "${profile}-jupyterhub-build-context" \
  "${configmap_args[@]}" \
  --dry-run=client \
  -o yaml | kubectl -n "${NAMESPACE}" apply -f -
