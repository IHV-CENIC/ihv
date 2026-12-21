#!/usr/bin/env bash
set -euo pipefail

# Purpose: Check the CVAT deployment and prove its HTTP surface answers from inside the cluster.
# Usage: ./vision/cvat/scripts/check_cvat.sh
# Environment: NAMESPACE and HOST select the target. SAM3_SHIM_REQUIRED=1 also waits for the
#   SAM3 shim rollout and probes it, and SAM3_SHIM_HOST with SAM3_SHIM_PORT address it.
# Side effects: Runs one short-lived smoke Pod, which the exit trap always deletes.
# Exit: 1 when the parked shim still has replicas, or when the smoke Pod fails or times out.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../../.." && pwd)"
# shellcheck source=../../../k8s/images/k8s_runtime_images.sh
source "${repo_root}/k8s/images/k8s_runtime_images.sh"

NAMESPACE="${NAMESPACE:-ihv-cenic}"
HOST="${HOST:-cvat-ihv-cenic.nrp-nautilus.io}"
SAM3_SHIM_HOST="${SAM3_SHIM_HOST:-cvat-sam3-shim}"
SAM3_SHIM_PORT="${SAM3_SHIM_PORT:-8070}"
SAM3_SHIM_REQUIRED="${SAM3_SHIM_REQUIRED:-0}"
SMOKE_POD="${SMOKE_POD:-cvat-http-smoke-$(date +%s)}"

cleanup() {
  kubectl -n "${NAMESPACE}" delete pod "${SMOKE_POD}" --ignore-not-found --wait=false >/dev/null 2>&1 || true
}
trap cleanup EXIT

kubectl -n "${NAMESPACE}" get pods,pvc,ingress -l app.kubernetes.io/instance=cvat
kubectl -n "${NAMESPACE}" get ingress cvat
if [[ "${SAM3_SHIM_REQUIRED}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-sam3-shim --timeout=10m
else
  sam3_replicas="$(
    kubectl -n "${NAMESPACE}" get deployment/cvat-sam3-shim \
      -o jsonpath='{.spec.replicas}'
  )"
  if [[ "${sam3_replicas}" != "0" ]]; then
    echo "expected parked cvat-sam3-shim to have zero replicas, got ${sam3_replicas}" >&2
    exit 1
  fi
fi

smoke_checks='curl -fsS --max-time 15 http://cvat-backend-service:8080/api/server/about >/dev/null
curl -fsS --max-time 15 http://cvat-serverless-gateway:8070/healthz >/dev/null
curl -fsS --max-time 15 http://cvat-serverless-gateway:8070/api/functions >/dev/null'
if [[ "${SAM3_SHIM_REQUIRED}" == "1" ]]; then
  smoke_checks+="
curl -fsS --max-time 15 http://${SAM3_SHIM_HOST}:${SAM3_SHIM_PORT}/healthz >/dev/null
curl -fsS --max-time 15 http://${SAM3_SHIM_HOST}:${SAM3_SHIM_PORT}/api/versions >/dev/null
curl -fsS --max-time 15 http://${SAM3_SHIM_HOST}:${SAM3_SHIM_PORT}/api/functions >/dev/null
curl -fsS --max-time 15 http://cvat-serverless-gateway:8070/api/functions | grep -Fq 'pth-facebookresearch-sam3'"
fi

kubectl -n "${NAMESPACE}" run "${SMOKE_POD}" \
  --restart=Never \
  --image="${K8S_CURL_IMAGE}" \
  --command -- sh -ceu "${smoke_checks}"

phase=""
for _ in {1..90}; do
  phase="$(
    kubectl -n "${NAMESPACE}" get pod "${SMOKE_POD}" \
      -o jsonpath='{.status.phase}' 2>/dev/null || true
  )"
  case "${phase}" in
    Succeeded)
      break
      ;;
    Failed)
      kubectl -n "${NAMESPACE}" logs "${SMOKE_POD}" || true
      kubectl -n "${NAMESPACE}" describe pod "${SMOKE_POD}" || true
      exit 1
      ;;
  esac
  sleep 1
done

if [[ "${phase}" != "Succeeded" ]]; then
  kubectl -n "${NAMESPACE}" logs "${SMOKE_POD}" || true
  kubectl -n "${NAMESPACE}" describe pod "${SMOKE_POD}" || true
  echo "Timed out waiting for ${SMOKE_POD} to complete" >&2
  exit 1
fi

kubectl -n "${NAMESPACE}" logs "${SMOKE_POD}"
curl -fsSI "https://${HOST}/api/server/about"
