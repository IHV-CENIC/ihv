#!/usr/bin/env bash

# Purpose: Load missing failure-log S3 credentials from the configured Kubernetes Secret.
# Usage: Source from a Bash failure-log entrypoint, then call failure_log_load_k8s_s3_credentials.
# Environment: PERSIST_LOAD_K8S_SECRET and PERSIST_K8S_SECRET_NAME control the optional lookup.
# Notes: The caller must provide a namespace and ensure kubectl is available when lookup is enabled.

_failure_log_decode_base64() {
    local value="$1"

    [[ -z "${value}" ]] && return 0
    if base64 --decode >/dev/null 2>&1 <<<"${value}"; then
        base64 --decode <<<"${value}"
    else
        base64 -D <<<"${value}"
    fi
}

failure_log_load_k8s_s3_credentials() {
    local namespace="$1"
    local secret_name field_value

    if [[ "${PERSIST_LOAD_K8S_SECRET:-1}" == "0" ]]; then
        return 0
    fi
    if [[ -n "${AWS_ACCESS_KEY_ID:-}" && -n "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
        return 0
    fi
    if ! command -v kubectl >/dev/null 2>&1; then
        return 0
    fi
    secret_name="${PERSIST_K8S_SECRET_NAME:-s3-credentials}"
    if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
        field_value="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_ACCESS_KEY_ID}' 2>/dev/null || true)"
        AWS_ACCESS_KEY_ID="$(_failure_log_decode_base64 "${field_value}")"
        export AWS_ACCESS_KEY_ID
    fi
    if [[ -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
        field_value="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.AWS_SECRET_ACCESS_KEY}' 2>/dev/null || true)"
        AWS_SECRET_ACCESS_KEY="$(_failure_log_decode_base64 "${field_value}")"
        export AWS_SECRET_ACCESS_KEY
    fi
    if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
        field_value="$(kubectl -n "${namespace}" get secret "${secret_name}" -o 'jsonpath={.data.S3_ENDPOINT_URL}' 2>/dev/null || true)"
        S3_ENDPOINT_URL="$(_failure_log_decode_base64 "${field_value}")"
        export S3_ENDPOINT_URL
    fi
}
