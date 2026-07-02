#!/usr/bin/env bash
set -euo pipefail

# Deploy the custom CVAT/Nuclio-compatible SAM3 shim service.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

: "${NAMESPACE:=ihv-cenic}"
: "${IMAGE:?Set IMAGE to the pushed cvat-sam3-shim image.}"
: "${PATCH_CVAT:=0}"

command -v kubectl >/dev/null 2>&1 || { echo "Missing required command: kubectl" >&2; exit 2; }

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

python3 - "${YOLO_DIR}/k8s/sam3-shim.yaml" "${IMAGE}" >"${tmpdir}/sam3-shim.yaml" <<'PY'
import sys

path, image = sys.argv[1:]
text = open(path, "r", encoding="utf-8").read()
sys.stdout.write(text.replace("__IMAGE__", image))
PY

kubectl -n "${NAMESPACE}" apply -f "${tmpdir}/sam3-shim.yaml"
kubectl -n "${NAMESPACE}" rollout status deployment/cvat-sam3-shim --timeout=20m

kubectl -n "${NAMESPACE}" run sam3-shim-smoke \
  --image=curlimages/curl:8.8.0 \
  --restart=Never \
  --rm -i --quiet \
  --command -- curl -fsS "http://cvat-sam3-shim:8070/api/functions" >/dev/null

if [[ "${PATCH_CVAT}" == "1" ]]; then
  CVAT_ENABLE_SAM3_SHIM=1 "${SCRIPT_DIR}/deploy_cvat.sh"
fi

echo "SAM3 shim is deployed at http://cvat-sam3-shim:8070 inside ${NAMESPACE}."

