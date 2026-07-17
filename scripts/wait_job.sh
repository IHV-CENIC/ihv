#!/usr/bin/env bash
set -euo pipefail

# Wait for one Kubernetes Job to complete and print recent logs on exit.
#
# This is the blocking helper used by submit/build scripts when `WAIT_FOR_*` flags are enabled.
# It prefers a short, deterministic success path and a verbose failure path.
#
# Usage:
#   scripts/wait_job.sh <job-name> [namespace]
#
# Environment:
#   WAIT_TIMEOUT   Override the `kubectl wait` timeout (default: 20m).
#   K8S_NAMESPACE  Default namespace when the second CLI argument is omitted.
#   PERSIST_FAILURE_LOGS   Set to 0 to disable S3-backed failure triage capture.
#   PERSIST_K8S_LOGS_HELPER Override the capture helper path.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=scripts/job_failure_logging_common.sh
source "${here}/job_failure_logging_common.sh"

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-ihv-cenic}}"
persist_logs_helper="${PERSIST_K8S_LOGS_HELPER:-${here}/persist_k8s_failure_logs.sh}"

if [[ -z "${job_name}" ]]; then
	echo "Usage: $0 <job-name> <namespace>" >&2
	exit 2
fi

failure_log_require_command kubectl || exit 2

# Wait for completion (timeout can be overridden via WAIT_TIMEOUT, default 20m)
wait_timeout="${WAIT_TIMEOUT:-20m}"

if ! kubectl -n "${namespace}" wait --for=condition=complete --timeout="${wait_timeout}" "job/${job_name}" >/dev/null; then
	# On failure, surface both the Job describe output and recent logs so callers do not need a
	# second manual inspection step to understand whether the Job failed, hung, or never scheduled.
	echo "Job did not complete: ${job_name}" >&2
	print_k8s_job_failure_diagnostics "${job_name}" "${namespace}" 0 1
	persist_k8s_failure_logs_if_enabled \
		"${persist_logs_helper}" \
		"job" \
		"${job_name}" \
		"${namespace}" \
		"job wait for completion failed"
	exit 1
fi

# Success path: show last logs for context
kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=200 >&2 || true
