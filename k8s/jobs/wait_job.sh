#!/usr/bin/env bash
set -euo pipefail

# Wait for one Kubernetes Job to complete and print recent logs on exit.
#
# This is the blocking helper used by submit/build scripts when `WAIT_FOR_*` flags are enabled.
# It prefers a short, deterministic success path and a verbose failure path.
#
# Usage:
#   k8s/jobs/wait_job.sh <job-name> [namespace]
#
# Environment:
#   WAIT_TIMEOUT   Override the `kubectl wait` timeout (default: 20m).
#   K8S_NAMESPACE  Default namespace when the second CLI argument is omitted.
#   PERSIST_FAILURE_LOGS   Set to 0 to disable S3-backed failure triage capture.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=k8s/failure_logging/job_failure_logging_common.sh
source "${here}/../failure_logging/job_failure_logging_common.sh"

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-ihv-cenic}}"

if [[ -z "${job_name}" ]]; then
	echo "Usage: $0 <job-name> <namespace>" >&2
	exit 2
fi

failure_log_require_command kubectl || exit 2

# Wait for completion (timeout can be overridden via WAIT_TIMEOUT, default 20m)
wait_timeout="${WAIT_TIMEOUT:-20m}"

completion_wait_pid=""
failure_watch_pid=""
wait_directory=""
stop_wait_child() {
	local child_pid="$1" running_children
	running_children=" $(jobs -pr | tr '\n' ' ') "
	if [[ -n "${child_pid}" ]]; then
		# Only signal a child that this shell still owns.
		if [[ "${running_children}" == *" ${child_pid} "* ]]; then
			kill -TERM "${child_pid}" 2>/dev/null || true
		fi
		wait "${child_pid}" 2>/dev/null || true
	fi
}
cleanup_waiters() {
	stop_wait_child "${completion_wait_pid}"
	stop_wait_child "${failure_watch_pid}"
	completion_wait_pid=""
	failure_watch_pid=""
	if [[ -n "${wait_directory}" ]]; then
		exec 3>&-
		rm -f "${wait_directory}/result"
		rmdir "${wait_directory}"
		wait_directory=""
	fi
}
trap cleanup_waiters EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

wait_directory="$(mktemp -d "${TMPDIR:-/tmp}/ihv-job-wait.XXXXXXXX")"
mkfifo "${wait_directory}/result"
exec 3<>"${wait_directory}/result"

# kubectl writes the literal only when its requested condition is true.
# Both observers are direct children; cleanup never relies on a wrapper trap.
kubectl -n "${namespace}" wait --for=condition=complete --timeout="${wait_timeout}" \
	-o 'jsonpath={"complete:0\n"}' "job/${job_name}" >&3 2>/dev/null &
completion_wait_pid=$!
kubectl -n "${namespace}" wait --for=condition=failed --timeout="${wait_timeout}" \
	-o 'jsonpath={"failed:0\n"}' "job/${job_name}" >&3 2>/dev/null &
failure_watch_pid=$!

wait_result=""
while ! read -r -t 1 wait_result <&3; do
	running_children=" $(jobs -pr | tr '\n' ' ') "
	if [[ "${running_children}" != *" ${completion_wait_pid} "* ]]; then
		# Drain a result written just as the completion observer exited.
		if read -r -t 0 <&3; then
			read -r -t 1 wait_result <&3 || true
		fi
		break
	fi
done
wait_status=1
if [[ "${wait_result}" == "complete:0" ]]; then
	wait_status=0
fi
cleanup_waiters

if [[ "${wait_status}" != "0" ]]; then
	# On failure, surface both the Job describe output and recent logs so callers do not need a
	# second manual inspection step to understand whether the Job failed, hung, or never scheduled.
	echo "Job did not complete: ${job_name}" >&2
	print_k8s_job_failure_diagnostics "${job_name}" "${namespace}" 0 1
	persist_k8s_failure_logs_if_enabled \
		"job" \
		"${job_name}" \
		"${namespace}" \
		"job wait for completion failed"
	exit 1
fi

# Success path: show last logs for context
kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=200 >&2 || true
