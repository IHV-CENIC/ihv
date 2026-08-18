#!/usr/bin/env bash
# Scale one reviewed YOLO26 CVAT detector and prove gateway discovery.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../.." && pwd)"
# shellcheck source=../../scripts/k8s_runtime_images.sh
source "${repo_root}/scripts/k8s_runtime_images.sh"

NAMESPACE="${NAMESPACE:-ihv-cenic}"
ROLE="${1:-}"
SMOKE_POD="${SMOKE_POD:-cvat-yolo26-discovery-$(date +%s)}"

case "${ROLE}" in
  semantic)
    DEPLOYMENT="cvat-yolo26-sem-shim"
    FUNCTION="pth-ultralytics-yolo26m-sem-vineyard-review"
    ;;
  instance)
    DEPLOYMENT="cvat-yolo26-seg-shim"
    FUNCTION="pth-ultralytics-yolo26m-seg-vineyard"
    ;;
  *)
    echo "usage: $0 {semantic|instance}" >&2
    exit 2
    ;;
esac

cleanup() {
  kubectl -n "${NAMESPACE}" delete pod "${SMOKE_POD}" --ignore-not-found --wait=false >/dev/null
}
trap cleanup EXIT

kubectl -n "${NAMESPACE}" scale deployment/"${DEPLOYMENT}" --replicas=1
kubectl -n "${NAMESPACE}" rollout status deployment/"${DEPLOYMENT}" --timeout=15m
kubectl -n "${NAMESPACE}" run "${SMOKE_POD}" --restart=Never \
  --image="${K8S_CURL_IMAGE}" --command -- sh -ceu \
  "curl -fsS http://cvat-serverless-gateway:8070/api/functions | grep -Fq '${FUNCTION}'"
kubectl -n "${NAMESPACE}" wait pod/"${SMOKE_POD}" \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=2m
echo "CVAT gateway discovered ${FUNCTION}"
