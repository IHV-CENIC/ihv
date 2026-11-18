#!/usr/bin/env bash
# Synchronize the tracked YOLO notebooks and semantic-contract helper into the image-build ConfigMap.
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
CONFIGMAP_NAME="yolo-profile-notebooks"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

notebooks=(
  "${SCRIPT_DIR}/../workflows/ultralytics_yolov8_quickstart_workflow.ipynb"
  "${SCRIPT_DIR}/../workflows/yolo_training_inference_workflow.ipynb"
  "${SCRIPT_DIR}/../workflows/yolov8_custom_object_detection_workflow.ipynb"
  "${SCRIPT_DIR}/../workflows/yolo26_vineyard_semantic_workflow.ipynb"
  "${SCRIPT_DIR}/../generators/vineyard_semantic_dataset.py"
)

configmap_args=()
for notebook_path in "${notebooks[@]}"; do
  if [[ ! -f "${notebook_path}" ]]; then
    echo "missing tracked notebook: ${notebook_path}" >&2
    exit 1
  fi
  configmap_args+=("--from-file=$(basename "${notebook_path}")=${notebook_path}")
done

kubectl -n "${NAMESPACE}" create configmap "${CONFIGMAP_NAME}" \
  "${configmap_args[@]}" \
  --dry-run=client \
  -o yaml | kubectl -n "${NAMESPACE}" apply -f -
