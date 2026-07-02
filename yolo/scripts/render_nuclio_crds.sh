#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
CHART_VERSION="${CHART_VERSION:-2.69.0}"
CHART_REF="${CHART_REF:-oci://registry-1.docker.io/cvat/cvat}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
CHART_WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ihv-cvat-chart.XXXXXX")"

cleanup() {
  rm -rf "${CHART_WORKDIR}"
}
trap cleanup EXIT

helm pull "${CHART_REF}" \
  --version "${CHART_VERSION}" \
  --untar \
  --untardir "${CHART_WORKDIR}" >/dev/null

helm template cvat "${CHART_WORKDIR}/cvat" \
  --namespace "${NAMESPACE}" \
  -f "${YOLO_DIR}/k8s/cvat-values.yaml" \
  -f "${YOLO_DIR}/k8s/cvat-nuclio-values.yaml" \
  --set nuclio.crd.create=true \
  --show-only charts/nuclio/templates/crd/api-gateway.yaml \
  --show-only charts/nuclio/templates/crd/function-event.yaml \
  --show-only charts/nuclio/templates/crd/function.yaml \
  --show-only charts/nuclio/templates/crd/project.yaml
