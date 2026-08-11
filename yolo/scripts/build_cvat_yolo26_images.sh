#!/usr/bin/env bash
set -euo pipefail

# Purpose: Stage shared and service-specific sources, then build and publish the YOLO26 detector
#          and CVAT gateway images in-cluster.
# Usage: yolo/scripts/build_cvat_yolo26_images.sh
# Environment: NAMESPACE selects the Kubernetes namespace (default: ihv-cenic).
# Output: Replaces the source ConfigMap and waits for the image-build Job to complete.
# Exit: Stops on missing source files, failed kubectl operations, or a failed image build.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
CONFIGMAP_NAME="cvat-yolo26-shim-source"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

sources=(
  "Dockerfile.cvat-yolo26-shim=${YOLO_DIR}/k8s/Dockerfile.cvat-yolo26-shim"
  "Dockerfile.cvat-serverless-gateway=${YOLO_DIR}/k8s/Dockerfile.cvat-serverless-gateway"
  "cvat_shim_support.py=${YOLO_DIR}/cvat_shim_support.py"
  # Direct model images compose the shared contracts, route registrars, and HTTP factory.
  "cvat_shim_contracts.py=${YOLO_DIR}/cvat_shim_contracts.py"
  "cvat_shim_routes.py=${YOLO_DIR}/cvat_shim_routes.py"
  "cvat_shim_http.py=${YOLO_DIR}/cvat_shim_http.py"
  "yolo26_init.py=${YOLO_DIR}/yolo26_shim/__init__.py"
  "yolo26_app.py=${YOLO_DIR}/yolo26_shim/app.py"
  "yolo26_backends.py=${YOLO_DIR}/yolo26_shim/backends.py"
  "yolo26_cvat.py=${YOLO_DIR}/yolo26_shim/cvat.py"
  # Provenance generation and runtime activation share this checkpoint digest owner.
  "yolo26_model_artifacts.py=${YOLO_DIR}/yolo26_shim/model_artifacts.py"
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
