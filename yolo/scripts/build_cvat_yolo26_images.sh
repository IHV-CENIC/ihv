#!/usr/bin/env bash
# Build and publish the direct YOLO26 detector and CVAT gateway images in-cluster.
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
CONFIGMAP_NAME="cvat-yolo26-shim-source"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

sources=(
  "Dockerfile.cvat-yolo26-shim=${YOLO_DIR}/k8s/Dockerfile.cvat-yolo26-shim"
  "Dockerfile.cvat-serverless-gateway=${YOLO_DIR}/k8s/Dockerfile.cvat-serverless-gateway"
  "yolo26_init.py=${YOLO_DIR}/yolo26_shim/__init__.py"
  "yolo26_app.py=${YOLO_DIR}/yolo26_shim/app.py"
  "yolo26_backends.py=${YOLO_DIR}/yolo26_shim/backends.py"
  "yolo26_cvat.py=${YOLO_DIR}/yolo26_shim/cvat.py"
  "yolo26_requirements.txt=${YOLO_DIR}/yolo26_shim/requirements.txt"
  "gateway_init.py=${YOLO_DIR}/serverless_gateway/__init__.py"
  "gateway_app.py=${YOLO_DIR}/serverless_gateway/app.py"
  "gateway_registry.py=${YOLO_DIR}/serverless_gateway/registry.py"
  "gateway_requirements.txt=${YOLO_DIR}/serverless_gateway/requirements.txt"
)

configmap_args=()
for source in "${sources[@]}"; do
  name="${source%%=*}"
  path="${source#*=}"
  if [[ ! -f "${path}" ]]; then
    echo "missing build source: ${path}" >&2
    exit 1
  fi
  configmap_args+=("--from-file=${name}=${path}")
done

kubectl -n "${NAMESPACE}" create configmap "${CONFIGMAP_NAME}" \
  "${configmap_args[@]}" --dry-run=client -o yaml | kubectl -n "${NAMESPACE}" apply -f -
kubectl -n "${NAMESPACE}" delete job build-cvat-yolo26-images --ignore-not-found
kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/build-cvat-yolo26-images.job.yaml"
kubectl -n "${NAMESPACE}" wait job/build-cvat-yolo26-images --for=condition=complete --timeout=45m
