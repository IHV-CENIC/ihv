#!/usr/bin/env bash
set -euo pipefail

# Wrapper script for CronJobs to capture and upload failure logs to S3.
#
# This script is designed to be executed as the main entrypoint for a CronJob.
# It runs the provided command, captures its exit status, and when the command
# fails it delegates bundle capture to persist_k8s_failure_logs.sh.
#
# Usage:
#   wrap_k8s_job_with_logging.sh <actual-command> [args...]
#
# Environment:
#   PERSIST_FAILURE_LOGS   Set to 0 to disable failure log capture.
#   PERSIST_K8S_LOGS_HELPER Override the capture helper path.
#   FAILURE_ALERT_HELPER    Override the SMTP alert helper path.
#   SEND_FAILURE_ALERTS     Set to 0 to disable SMTP failure alerts.
#   PERSIST_LOG_TAIL       Tail size to pass to the capture helper (default: 2000).
#   RESOURCE_TYPE          Optional explicit target resource type.
#   RESOURCE_NAME          Optional explicit target resource name.
#   POD_NAMESPACE          Namespace override.
#   NAMESPACE              Fallback namespace override.
#   K8S_NAMESPACE          Fallback namespace override.
#
# The script will:
# 1. Run the provided command
# 2. If it succeeds (exit 0), exit normally
# 3. If it fails, capture kubectl diagnostics for the resolved target resource
# 4. Exit with the original command's exit code

usage() {
    echo "Usage: $0 <actual-command> [args...]" >&2
}

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -f "${HERE}/job_failure_logging_common.sh" ]]; then
    # shellcheck source=/dev/null
    source "${HERE}/job_failure_logging_common.sh"
fi

if [[ $# -eq 0 ]]; then
    usage
    exit 2
fi

namespace="${POD_NAMESPACE:-${NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}}"
persist_logs="${PERSIST_FAILURE_LOGS:-1}"
persist_logs_helper="${PERSIST_K8S_LOGS_HELPER:-${HERE}/persist_k8s_failure_logs.sh}"
failure_alert_helper="${FAILURE_ALERT_HELPER:-${HERE}/send_k8s_failure_alert.py}"
persist_log_tail="${PERSIST_LOG_TAIL:-2000}"
resource_type="${RESOURCE_TYPE:-}"
resource_name="${RESOURCE_NAME:-}"

if [[ -z "${resource_type}" || -z "${resource_name}" ]]; then
    IFS=$'\t' read -r default_type default_name <<<"$(resolve_failure_log_target "${namespace}" pod "${POD_NAME:-$(hostname)}")"
    resource_type="${resource_type:-${default_type}}"
    resource_name="${resource_name:-${default_name}}"
fi

exit_code=0
"$@" || exit_code=$?

if [[ "${exit_code}" -eq 0 ]]; then
    exit 0
fi

echo "Wrapped command failed with exit code ${exit_code}" >&2

send_failure_alert() {
    if [[ "${SEND_FAILURE_ALERTS:-1}" == "0" ]]; then
        return 0
    fi
    if [[ ! -f "${failure_alert_helper}" ]]; then
        echo "WARNING: failure-alert helper not found: ${failure_alert_helper}" >&2
        return 0
    fi
    local python_bin
    if command -v python3 >/dev/null 2>&1; then
        python_bin="python3"
    elif command -v python >/dev/null 2>&1; then
        python_bin="python"
    else
        echo "WARNING: Python runtime not found; skipping SMTP failure alert" >&2
        return 0
    fi
    "${python_bin}" "${failure_alert_helper}" \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}" \
        --reason "wrapped command failed with exit code ${exit_code}" \
        --exit-code "${exit_code}" || true
}

if [[ "${persist_logs}" == "0" ]]; then
    echo "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)"
    send_failure_alert
    exit "${exit_code}"
fi

if [[ ! -f "${persist_logs_helper}" ]]; then
    echo "WARNING: failure-log helper not found: ${persist_logs_helper}" >&2
    send_failure_alert
    exit "${exit_code}"
fi

bash "${persist_logs_helper}" \
    "${resource_type}" \
    "${resource_name}" \
    "${namespace}" \
    --reason "wrapped command failed with exit code ${exit_code}" \
    --tail "${persist_log_tail}" || true

send_failure_alert

exit "${exit_code}"
