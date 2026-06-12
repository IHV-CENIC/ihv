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
	local resource_type resource_name
	resource_type="${LOG_CAPTURE_RESOURCE_TYPE:-${RESOURCE_TYPE:-}}"
	resource_name="${LOG_CAPTURE_RESOURCE_NAME:-${RESOURCE_NAME:-}}"

	if [[ -z "${resource_type}" || -z "${resource_name}" ]]; then
		if [[ -n "${POD_NAME:-}" ]] && command -v kubectl >/dev/null 2>&1; then
			resource_name="$(kubectl -n "${namespace}" get "pod/${POD_NAME}" -o 'jsonpath={.metadata.labels.job-name}' 2>/dev/null || true)"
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
#   $1: helper script path
#   $2: namespace
#   $3: reason string
#   $4: default resource type (optional, default: pod)
#   $5: default resource name (optional, default: POD_NAME or hostname)
persist_current_k8s_failure_logs_if_enabled() {
	local persist_logs_helper="$1"
	local namespace="$2"
	local reason="$3"
	local default_type="${4:-pod}"
	local default_name="${5:-${POD_NAME:-$(hostname)}}"
	local target resource_type resource_name

	target="$(resolve_failure_log_target "${namespace}" "${default_type}" "${default_name}")"
	resource_type="${target%%$'\t'*}"
	resource_name="${target#*$'\t'}"
	persist_k8s_failure_logs_if_enabled \
		"${persist_logs_helper}" \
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
