#!/usr/bin/env bash
set -euo pipefail

# Purpose: Register intake, sorted, and output S3 cloud storages in CVAT.
# Usage: ./vision/cvat/scripts/configure_cvat_s3_cloudstorages.sh
# Environment: NAMESPACE and SECRET_NAME locate the S3 credentials. CVAT_S3_BUCKET,
#   CVAT_S3_SOURCE_PREFIX, CVAT_S3_SORTED_PREFIX, CVAT_S3_OUTPUT_PREFIX, CVAT_STORAGE_OWNER,
#   and CVAT_STORAGE_ORG set what it registers. CVAT_S3_ENDPOINT_URL overrides the Secret.
# Side effects: Runs configure_cvat_s3_cloudstorages.py in the CVAT backend Pod. The
#   credentials pass through the exec environment and never reach the disk.
# Exit: 1 when no CVAT backend server Pod is running.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
SECRET_NAME="${SECRET_NAME:-s3-credentials}"
CVAT_S3_BUCKET="${CVAT_S3_BUCKET:-ihv-cenic}"
CVAT_S3_SOURCE_PREFIX="${CVAT_S3_SOURCE_PREFIX:-IHV_UPLOAD/_unsorted}"
CVAT_S3_SORTED_PREFIX="${CVAT_S3_SORTED_PREFIX:-IHV/SORTED}"
CVAT_S3_OUTPUT_PREFIX="${CVAT_S3_OUTPUT_PREFIX:-_cvat}"
CVAT_STORAGE_OWNER="${CVAT_STORAGE_OWNER:-ordingj}"
CVAT_STORAGE_ORG="${CVAT_STORAGE_ORG:-IHVCENIC}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=k8s/runtime/k8s_secret_values.sh
source "${SCRIPT_DIR}/../../../k8s/runtime/k8s_secret_values.sh"

BACKEND_POD="$(
  kubectl -n "${NAMESPACE}" get pod \
    -l app.kubernetes.io/instance=cvat,tier=backend,component=server \
    -o jsonpath='{.items[0].metadata.name}'
)"

if [[ -z "${BACKEND_POD}" ]]; then
  echo "No CVAT backend server pod found in namespace ${NAMESPACE}" >&2
  exit 1
fi

AWS_ACCESS_KEY_ID="$(k8s_secret_value "${NAMESPACE}" "${SECRET_NAME}" AWS_ACCESS_KEY_ID)"
AWS_SECRET_ACCESS_KEY="$(k8s_secret_value "${NAMESPACE}" "${SECRET_NAME}" AWS_SECRET_ACCESS_KEY)"
if [[ -z "${CVAT_S3_ENDPOINT_URL:-}" ]]; then
  CVAT_S3_ENDPOINT_URL="$(k8s_secret_value "${NAMESPACE}" "${SECRET_NAME}" S3_ENDPOINT_URL)"
fi

kubectl -n "${NAMESPACE}" exec -i "${BACKEND_POD}" -c cvat-backend -- env \
  AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}" \
  AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}" \
  S3_ENDPOINT_URL="${CVAT_S3_ENDPOINT_URL}" \
  CVAT_S3_BUCKET="${CVAT_S3_BUCKET}" \
  CVAT_S3_SOURCE_PREFIX="${CVAT_S3_SOURCE_PREFIX}" \
  CVAT_S3_SORTED_PREFIX="${CVAT_S3_SORTED_PREFIX}" \
  CVAT_S3_OUTPUT_PREFIX="${CVAT_S3_OUTPUT_PREFIX}" \
  CVAT_STORAGE_OWNER="${CVAT_STORAGE_OWNER}" \
  CVAT_STORAGE_ORG="${CVAT_STORAGE_ORG}" \
  python manage.py shell <"${SCRIPT_DIR}/configure_cvat_s3_cloudstorages.py"
