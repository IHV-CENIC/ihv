#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
HOST="${HOST:-cvat-ihv-cenic.nrp-nautilus.io}"
SMOKE_POD="${SMOKE_POD:-cvat-http-smoke-$(date +%s)}"

cleanup() {
  kubectl -n "${NAMESPACE}" delete pod "${SMOKE_POD}" --ignore-not-found --wait=false >/dev/null 2>&1 || true
}
trap cleanup EXIT

kubectl -n "${NAMESPACE}" get pods,pvc,ingress -l app.kubernetes.io/instance=cvat
kubectl -n "${NAMESPACE}" get ingress cvat

kubectl -n "${NAMESPACE}" run "${SMOKE_POD}" \
  --restart=Never \
  --image=curlimages/curl:8.10.1 \
  --command -- curl -fsS "http://cvat-backend-service:8080/api/server/about"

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
