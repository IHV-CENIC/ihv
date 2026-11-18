#!/usr/bin/env bash
set -euo pipefail

# Purpose: Share bounded Kubernetes target discovery, persistence, and Job diagnostics.
# Usage: Source this file from Bash failure-log wrappers and Job check/wait helpers.
# Environment: FAILURE_LOG_TARGET_REQUEST_TIMEOUT bounds the single pod-owner lookup (default: 5s).
# Notes: Target lookup is fail-soft so an unavailable API falls back to the supplied resource.

job_failure_logging_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=k8s/failure_logging/failure_logging_path_common.sh
source "${job_failure_logging_dir}/failure_logging_path_common.sh"

failure_log_persist_helper="${job_failure_logging_dir}/persist_k8s_failure_logs.sh"

# persist_k8s_failure_logs_if_enabled captures one triage bundle when configured.
# Args:
#   $1: resource type
#   $2: resource name
#   $3: namespace
#   $4: reason string
#   $5: tail lines (optional, default: 2000)
persist_k8s_failure_logs_if_enabled() {
    local resource_type="$1"
    local resource_name="$2"
    local namespace="$3"
    local reason="$4"
    local persist_log_tail="${5:-2000}"

    if [[ "${PERSIST_FAILURE_LOGS:-1}" == "0" ]]; then
        return 0
    fi
    if [[ ! -f "${failure_log_persist_helper}" ]]; then
        echo "WARNING: failure-log helper not found: ${failure_log_persist_helper}" >&2
        return 0
    fi
    bash "${failure_log_persist_helper}" "${resource_type}" "${resource_name}" "${namespace}" --reason "${reason}" --tail "${persist_log_tail}" || true
}

# resolve_failure_log_target chooses the workload resource whose logs should be persisted.
# Args:
#   $1: namespace
#   $2: default resource type
#   $3: default resource name
# Prints:
#   One tab-delimited line: <resource-type> <resource-name>
resolve_failure_log_target() {
    local namespace="$1"
    local default_type="$2"
    local default_name="$3"
    local resource_type resource_name target_lookup_timeout
    resource_type="${LOG_CAPTURE_RESOURCE_TYPE:-${RESOURCE_TYPE:-}}"
    resource_name="${LOG_CAPTURE_RESOURCE_NAME:-${RESOURCE_NAME:-}}"
    target_lookup_timeout="${FAILURE_LOG_TARGET_REQUEST_TIMEOUT:-5s}"

    if [[ -z "${resource_type}" || -z "${resource_name}" ]]; then
        if [[ -n "${POD_NAME:-}" ]] && command -v kubectl >/dev/null 2>&1; then
            resource_name="$(kubectl --request-timeout="${target_lookup_timeout}" -n "${namespace}" get "pod/${POD_NAME}" -o 'jsonpath={.metadata.labels.job-name}' 2>/dev/null || true)"
            if [[ -n "${resource_name}" ]]; then
                resource_type='job'
            fi
        fi
    fi

    resource_type="${resource_type:-${default_type}}"
    resource_name="${resource_name:-${default_name}}"
    printf '%s\t%s\n' "${resource_type}" "${resource_name}"
}

# persist_current_k8s_failure_logs_if_enabled resolves the active workload target first.
# Args:
#   $1: namespace
#   $2: reason string
#   $3: default resource type (optional, default: pod)
#   $4: default resource name (optional, default: POD_NAME or hostname)
persist_current_k8s_failure_logs_if_enabled() {
    local namespace="$1"
    local reason="$2"
    local default_type="${3:-pod}"
    local default_name="${4:-${POD_NAME:-$(hostname)}}"
    local target resource_type resource_name

    target="$(resolve_failure_log_target "${namespace}" "${default_type}" "${default_name}")"
    resource_type="${target%%$'\t'*}"
    resource_name="${target#*$'\t'}"
    persist_k8s_failure_logs_if_enabled \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}" \
        "${reason}"
}

# print_k8s_job_failure_diagnostics prints the selected triage commands for one Job.
# Args:
#   $1: job name
#   $2: namespace
#   $3: include pods flag (1|0, default: 0)
#   $4: include logs flag (1|0, default: 1)
print_k8s_job_failure_diagnostics() {
    local job_name="$1"
    local namespace="$2"
    local include_pods="${3:-0}"
    local include_logs="${4:-1}"

    kubectl -n "${namespace}" describe "job/${job_name}" >&2 || true
    if [[ "${include_pods}" == "1" ]]; then
        kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o wide >&2 || true
    fi
    if [[ "${include_logs}" == "1" ]]; then
        kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=2000 >&2 || true
    fi
}
