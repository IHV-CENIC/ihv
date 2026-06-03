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
#   PERSIST_LOG_TAIL       Tail size to pass to the capture helper (default: 2000).
#   RESOURCE_TYPE          Optional explicit target resource type.
#   RESOURCE_NAME          Optional explicit target resource name.
#   JOB_NAME               Legacy alias for RESOURCE_NAME.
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
persist_log_tail="${PERSIST_LOG_TAIL:-2000}"
resource_type="${RESOURCE_TYPE:-}"
resource_name="${RESOURCE_NAME:-${JOB_NAME:-}}"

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

if [[ "${persist_logs}" == "0" ]]; then
    echo "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)"
    exit "${exit_code}"
fi

if [[ ! -f "${persist_logs_helper}" ]]; then
    echo "WARNING: failure-log helper not found: ${persist_logs_helper}" >&2
    exit "${exit_code}"
fi

bash "${persist_logs_helper}" \
    "${resource_type}" \
    "${resource_name}" \
    "${namespace}" \
    --reason "wrapped command failed with exit code ${exit_code}" \
    --tail "${persist_log_tail}" || true

exit "${exit_code}"
