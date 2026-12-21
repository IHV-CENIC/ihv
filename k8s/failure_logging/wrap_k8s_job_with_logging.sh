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
#   SEND_FAILURE_ALERTS     Set to 0 to disable SMTP failure alerts.
#   PERSIST_LOG_TAIL       Tail size to pass to the capture helper (default: 2000).
#   RESOURCE_TYPE          Optional explicit target resource type.
#   RESOURCE_NAME          Optional explicit target resource name.
#   POD_NAMESPACE          Namespace override.
#   K8S_NAMESPACE          Fallback namespace override.
#   FAILURE_LOG_TARGET_REQUEST_TIMEOUT  Bounds pod-owner discovery (default: 5s).
#   KUBECTL_RETRY_*         Bounds direct kubectl command retries.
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

# shellcheck source=./failure_logging_path_common.sh
source "${HERE}/failure_logging_path_common.sh"

# The generated ConfigMap always ships this paired job-resolution helper.
# shellcheck source=./job_failure_logging_common.sh
source "${HERE}/job_failure_logging_common.sh"

if [[ $# -eq 0 ]]; then
    usage
    exit 2
fi

namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}"
persist_logs="${PERSIST_FAILURE_LOGS:-1}"
persist_log_tail="${PERSIST_LOG_TAIL:-2000}"
resource_type="${RESOURCE_TYPE:-}"
resource_name="${RESOURCE_NAME:-}"
command_stderr="$(mktemp "${TMPDIR:-/tmp}/ihv-wrapped-command.XXXXXX")"
trap 'rm -f "${command_stderr}"' EXIT

if [[ -z "${resource_type}" || -z "${resource_name}" ]]; then
    IFS=$'\t' read -r default_type default_name <<<"$(resolve_failure_log_target "${namespace}" pod "${POD_NAME:-$(hostname)}")"
    resource_type="${resource_type:-${default_type}}"
    resource_name="${resource_name:-${default_name}}"
fi

wrapped_command=("$@")
if [[ "${wrapped_command[0]}" == "kubectl" ]]; then
    wrapped_command=("${HERE}/../jobs/run_kubectl_with_retry.sh" "${wrapped_command[@]:1}")
fi

exit_code=0
# tee copies stderr to the file through descriptor 3. We close descriptor 3 and wait for tee
# before the alert. So the alert reads all of stderr, and the EXIT trap removes the file last.
exec 3> >(tee "${command_stderr}" >&2)
stderr_copy_pid=$!
"${wrapped_command[@]}" 2>&3 3>&- || exit_code=$?
exec 3>&-
wait "${stderr_copy_pid}" || true

if [[ "${exit_code}" -eq 0 ]]; then
    failure_log_record_wrapped_command_ok_if_enabled \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}"
    exit 0
fi

echo "Wrapped command failed with exit code ${exit_code}" >&2
failure_reason="$(failure_log_wrapped_command_reason "${exit_code}")"

send_failure_alert() {
    failure_log_send_wrapped_command_alert_if_enabled \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}" \
        "${exit_code}" \
        "${command_stderr}"
}

if [[ "${persist_logs}" == "0" ]]; then
    echo "Failure log capture disabled (PERSIST_FAILURE_LOGS=0)"
    send_failure_alert
    exit "${exit_code}"
fi

persist_k8s_failure_logs_if_enabled \
    "${resource_type}" \
    "${resource_name}" \
    "${namespace}" \
    "${failure_reason}" \
    "${persist_log_tail}"

send_failure_alert

exit "${exit_code}"
