#!/usr/bin/env bash
set -euo pipefail

# require_cmd fails fast when a required local CLI dependency is unavailable.
# Args:
#   $1: Command name to look up on PATH.
require_cmd() {
	local cmd="$1"
	if ! command -v "$cmd" >/dev/null 2>&1; then
		echo "Missing required command: ${cmd}" >&2
		return 1
	fi
}

# persist_k8s_failure_logs_if_enabled captures one triage bundle when configured.
# Args:
#   $1: helper script path
#   $2: resource type
#   $3: resource name
#   $4: namespace
#   $5: reason string
persist_k8s_failure_logs_if_enabled() {
	local persist_logs_helper="$1"
	local resource_type="$2"
	local resource_name="$3"
	local namespace="$4"
	local reason="$5"

	if [[ "${PERSIST_FAILURE_LOGS:-1}" == "0" ]]; then
		return 0
	fi
	if [[ ! -f "${persist_logs_helper}" ]]; then
		echo "WARNING: failure-log helper not found: ${persist_logs_helper}" >&2
		return 0
	fi
	bash "${persist_logs_helper}" "${resource_type}" "${resource_name}" "${namespace}" --reason "${reason}" --tail 2000 || true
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