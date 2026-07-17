#!/usr/bin/env bash
set -euo pipefail

# Inspect one Kubernetes Job and optionally wait for it to finish.
#
# This helper is intentionally lightweight: it prints the current Job counters, a pod summary,
# and a recent log tail so operators can triage failures without hand-assembling multiple
# `kubectl` commands every time.

# usage prints brief CLI usage to stderr.
usage() {
	echo "Usage: $0 <job-name> [namespace] [--wait] [--poll <seconds>] [--timeout <seconds>]" >&2
	echo "Exit codes: 0=succeeded, 1=running, 2=failed, 3=not-found" >&2
	echo "Env: SCENE_CONFIG_PATH to load default namespace from YAML" >&2
}

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
common_sh="${here}/common.sh"
if [[ ! -f "${common_sh}" ]]; then
	common_sh="${here}/../splat/scripts/common.sh"
fi
# shellcheck source=scripts/job_failure_logging_common.sh
source "${here}/job_failure_logging_common.sh"
# shellcheck source=/dev/null # The checked-in common helper has a runtime fallback path.
source "${common_sh}"
load_scene_config
failure_log_require_command kubectl || exit 2

persist_logs_helper="${PERSIST_K8S_LOGS_HELPER:-${here}/persist_k8s_failure_logs.sh}"

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-ihv-cenic}}"
shift_count=0
if [[ -n "${job_name}" ]]; then
	shift_count=$((shift_count + 1))
fi
if [[ -n "${2:-}" ]]; then
	# Accept the namespace as the second positional argument so existing ad hoc operator invocations
	# can add `--wait` flags afterward without rewriting muscle-memory command order.
	shift_count=$((shift_count + 1))
fi
shift ${shift_count} || true

wait_mode=0
# Default to a long timeout because many cluster jobs here legitimately run for hours; the
# helper should only time out when the operator asks for a bounded wait, not during normal work.
poll_seconds="${WAIT_POLL_SECONDS:-15}"
timeout_seconds="${WAIT_TIMEOUT_SECONDS:-172800}"

while [[ $# -gt 0 ]]; do
	case "$1" in
		--wait)
			wait_mode=1
			shift
			;;
		--poll)
			poll_seconds="$2"
			shift 2
			;;
		--timeout)
			timeout_seconds="$2"
			shift 2
			;;
		-h|--help)
			usage
			exit 0
			;;
		*)
			echo "Unknown option: $1" >&2
			usage
			exit 2
			;;
	esac
done

if [[ -z "${job_name}" ]]; then
	usage
	exit 2
fi

	# Treat an absent Job as its own exit class so wrapper scripts and operators can distinguish
	# "not submitted yet" from a still-running or failed Job.
if ! kubectl -n "${namespace}" get "job/${job_name}" >/dev/null 2>&1; then
	echo "Job not found: ${job_name} (ns=${namespace})" >&2
	exit 3
fi

if [[ "${wait_mode}" == "1" ]]; then
	start_epoch="$(date +%s)"
	while true; do
		# Poll only the top-level Job counters here; detailed pod/log output is deferred until a
		# terminal state so repeated waits stay readable during long-running jobs.
		succeeded="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
		failed="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
		active="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

		succeeded="${succeeded:-0}"
		failed="${failed:-0}"
		active="${active:-0}"

		echo "job/${job_name} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}"

		if [[ "${failed}" -ge 1 ]]; then
			print_k8s_job_failure_diagnostics "${job_name}" "${namespace}" 1 1
			persist_k8s_failure_logs_if_enabled \
				"${persist_logs_helper}" \
				"job" \
				"${job_name}" \
				"${namespace}" \
				"job reported failed while waiting"
			exit 2
		fi
		if [[ "${succeeded}" -ge 1 ]]; then
			kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=2000
			exit 0
		fi

		now_epoch="$(date +%s)"
		if ((now_epoch - start_epoch > timeout_seconds)); then
			echo "Timed out waiting for job: ${job_name} (ns=${namespace})" >&2
			print_k8s_job_failure_diagnostics "${job_name}" "${namespace}" 1 0
			persist_k8s_failure_logs_if_enabled \
				"${persist_logs_helper}" \
				"job" \
				"${job_name}" \
				"${namespace}" \
				"job wait timed out"
			exit 2
		fi

		sleep "${poll_seconds}"
	done
fi

succeeded="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
failed="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
active="$(kubectl -n "${namespace}" get "job/${job_name}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

succeeded="${succeeded:-0}"
failed="${failed:-0}"
active="${active:-0}"

echo "job/${job_name} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}"

echo "--- pods ---"
kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o wide || true

pod_name="$(kubectl -n "${namespace}" get pods -l "job-name=${job_name}" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
if [[ -n "${pod_name}" ]]; then
	# Show the first matching pod as a quick triage shortcut; this helper is optimized for the
	# common single-pod Job case rather than exhaustive multi-pod debugging.
	echo "--- pod describe (tail) ---"
	kubectl -n "${namespace}" describe "pod/${pod_name}" | tail -n 60 || true
	echo "--- logs (tail; all containers) ---"
	kubectl -n "${namespace}" logs "pod/${pod_name}" --all-containers --tail=120 || true
fi

if [[ "${failed}" -ge 1 ]]; then
	persist_k8s_failure_logs_if_enabled \
		"${persist_logs_helper}" \
		"job" \
		"${job_name}" \
		"${namespace}" \
		"job already reported failed during inspection"
	exit 2
fi

if [[ "${succeeded}" -ge 1 ]]; then
	# Preserve a conventional success exit code when the Job already reached completion before the
	# helper was called in non-wait mode.
	exit 0
fi

exit 1
