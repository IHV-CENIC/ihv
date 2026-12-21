#!/usr/bin/env bash
# Purpose: Scale one reviewed YOLO26 CVAT detector and prove the gateway discovers it.
# Usage: ./vision/cvat/scripts/activate_cvat_yolo26_model.sh {semantic|instance}
# Environment: NAMESPACE selects the namespace, and SMOKE_POD names the discovery Pod.
# Side effects: Scales the selected shim Deployment to one replica, then runs a short-lived
#   discovery Pod that the exit trap always deletes.
# Exit: 2 for a missing or unknown role.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../../.." && pwd)"
# shellcheck source=../../../k8s/images/k8s_runtime_images.sh
source "${repo_root}/k8s/images/k8s_runtime_images.sh"

NAMESPACE="${NAMESPACE:-ihv-cenic}"
ROLE="${1:-}"
SMOKE_POD="${SMOKE_POD:-cvat-yolo26-discovery-$(date +%s)}"

case "${ROLE}" in
  semantic)
    DEPLOYMENT="cvat-yolo26-sem-shim"
    FUNCTION="pth-ultralytics-yolo26m-sem-vineyard-v2-trial"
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
