#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
RELEASE="${RELEASE:-cvat-nuclio}"
CHART_VERSION="${CHART_VERSION:-0.22.6}"
CHART_REF="${CHART_REF:-nuclio/nuclio}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

kubectl get namespace "${NAMESPACE}" >/dev/null
kubectl -n "${NAMESPACE}" get secret gitlab-registry-push >/dev/null
kubectl -n "${NAMESPACE}" get serviceaccount "${RELEASE}" >/dev/null 2>&1 ||
  kubectl -n "${NAMESPACE}" create serviceaccount "${RELEASE}"
kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/nuclio-namespace-rbac.yaml"
if kubectl get crd nucliofunctions.nuclio.io >/dev/null 2>&1; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/nuclio-crd-rbac.yaml"
else
  echo "Nuclio CRDs are not installed; dashboard will run but function APIs will not work yet"
fi

if ! helm repo list | awk '{print $1}' | grep -qx nuclio; then
  helm repo add nuclio https://nuclio.github.io/nuclio/charts >/dev/null
fi

helm repo update nuclio >/dev/null

helm upgrade --install "${RELEASE}" "${CHART_REF}" \
  --version "${CHART_VERSION}" \
  --namespace "${NAMESPACE}" \
  -f "${YOLO_DIR}/k8s/nuclio-namespace-values.yaml" \
  --set-string "controller.namespace=${NAMESPACE}"

kubectl -n "${NAMESPACE}" get serviceaccount "${RELEASE}" >/dev/null 2>&1 ||
  kubectl -n "${NAMESPACE}" create serviceaccount "${RELEASE}"
kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/nuclio-namespace-rbac.yaml"
if kubectl get crd nucliofunctions.nuclio.io >/dev/null 2>&1; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/nuclio-crd-rbac.yaml"
else
  echo "Nuclio CRDs are not installed; dashboard will run but function APIs will not work yet"
fi
kubectl -n "${NAMESPACE}" rollout restart "deployment/${RELEASE}-controller"
kubectl -n "${NAMESPACE}" rollout restart "deployment/${RELEASE}-dashboard"

kubectl -n "${NAMESPACE}" rollout status "deployment/${RELEASE}-controller" --timeout=5m
kubectl -n "${NAMESPACE}" rollout status "deployment/${RELEASE}-dashboard" --timeout=5m

echo "Nuclio dashboard service: ${RELEASE}-dashboard.${NAMESPACE}.svc.cluster.local:8070"
