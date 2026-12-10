#!/usr/bin/env bash

# Purpose: Load missing failure-log S3 credentials from the configured Kubernetes Secret.
# Usage: Source from a Bash failure-log entrypoint, then call failure_log_load_k8s_s3_credentials.
# Environment: PERSIST_LOAD_K8S_SECRET and PERSIST_K8S_SECRET_NAME control the optional lookup.
# Notes: The caller must provide a namespace and ensure kubectl is available when lookup is enabled.
#   k8s/runtime/k8s_secret_values.sh reads and decodes the Secret values.

# shellcheck source=k8s/runtime/k8s_secret_values.sh
source "$(dirname "${BASH_SOURCE[0]}")/../runtime/k8s_secret_values.sh"

failure_log_load_k8s_s3_credentials() {
    local namespace="$1"
    local endpoint_from_secret=0

    if [[ "${PERSIST_LOAD_K8S_SECRET:-1}" == "0" ]]; then
        return 0
    fi
    if ! command -v kubectl >/dev/null 2>&1; then
        return 0
    fi
    if [[ -z "${LOG_S3_ENDPOINT_URL:-}" ]]; then
        endpoint_from_secret=1
    fi
    k8s_secret_fill_unset_env "${namespace}" "${PERSIST_K8S_SECRET_NAME:-s3-credentials}" \
        AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY LOG_S3_ENDPOINT_URL=S3_ENDPOINT_URL
    # A local observer cannot resolve the West gateway's Kubernetes service name.
    # Only translate the known Secret endpoint. An explicit override stays unchanged.
    if [[ "${endpoint_from_secret}" == "1" && -z "${KUBERNETES_SERVICE_HOST:-}" && \
        "${LOG_S3_ENDPOINT_URL}" =~ ^http://rook-ceph-rgw-nautiluss3\.rook(\.svc(\.cluster\.local)?)?(:80)?/?$ ]]; then
        LOG_S3_ENDPOINT_URL='https://s3-west.nrp-nautilus.io'
    fi
}
