#!/usr/bin/env bash
set -euo pipefail

# Purpose: Mirror the SAM3 model weights from Hugging Face into the project S3 bucket.
# Usage: ./vision/scripts/mirror_sam3_to_s3.sh
# Environment: NAMESPACE, JOB_NAME, and TIMEOUT bound the run. The Hugging Face token comes
#   from the HF_SECRET_NAME Secret, else HF_TOKEN_FILE, else the HF_TOKEN variable.
# Side effects: Creates the token Secret when it is absent, replaces the mirror Job, and waits
#   for it. The s3-credentials Secret must already exist.
# Exit: 1 for a missing command or token, or when the Job does not complete.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
JOB_NAME="${JOB_NAME:-sam3-s3-mirror}"
HF_SECRET_NAME="${HF_SECRET_NAME:-huggingface-token}"
HF_TOKEN_FILE="${HF_TOKEN_FILE:-${HOME}/.cache/huggingface/token}"
TIMEOUT="${TIMEOUT:-8h}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

need_cmd() {
  local cmd="$1"
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Missing required command: ${cmd}" >&2
    exit 1
  fi
}

ensure_hf_secret() {
  local tmp_token=""

  if kubectl -n "${NAMESPACE}" get secret "${HF_SECRET_NAME}" >/dev/null 2>&1; then
    echo "Secret ${HF_SECRET_NAME} already exists"
    return
  fi

  if [[ -s "${HF_TOKEN_FILE}" ]]; then
    kubectl -n "${NAMESPACE}" create secret generic "${HF_SECRET_NAME}" \
      --from-file=HF_TOKEN="${HF_TOKEN_FILE}"
    return
  fi

  if [[ -n "${HF_TOKEN:-}" ]]; then
    tmp_token="$(mktemp "${TMPDIR:-/tmp}/hf-token.XXXXXX")"
    chmod 600 "${tmp_token}"
    printf '%s' "${HF_TOKEN}" >"${tmp_token}"
    kubectl -n "${NAMESPACE}" create secret generic "${HF_SECRET_NAME}" \
      --from-file=HF_TOKEN="${tmp_token}"
    rm -f "${tmp_token}"
    return
  fi

  echo "No ${HF_SECRET_NAME} Secret, ${HF_TOKEN_FILE}, or HF_TOKEN env var found" >&2
  exit 1
}

need_cmd kubectl

kubectl get namespace "${NAMESPACE}" >/dev/null
kubectl -n "${NAMESPACE}" get secret s3-credentials >/dev/null
ensure_hf_secret

kubectl -n "${NAMESPACE}" delete job "${JOB_NAME}" --ignore-not-found
kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/sam3-mirror-job.yaml"

if ! kubectl -n "${NAMESPACE}" wait --for=condition=complete "job/${JOB_NAME}" --timeout="${TIMEOUT}"; then
  kubectl -n "${NAMESPACE}" get pods -l "job-name=${JOB_NAME}" || true
  kubectl -n "${NAMESPACE}" logs "job/${JOB_NAME}" --all-containers=true || true
  exit 1
fi

kubectl -n "${NAMESPACE}" logs "job/${JOB_NAME}" --all-containers=true
