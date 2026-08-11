#!/usr/bin/env bash

# Purpose: Query Kubernetes Job existence, terminal status, and bounded logs for Splat run
#   verification.
# Usage: Source before verify_run_stages.sh or call the verification_job_* functions directly.
# Environment: Requires kubectl to be configured by the caller; no environment values are read
#   directly.
# Inputs/outputs: Accepts explicit namespace and Job names, prints one Job summary to stderr, and
#   returns the selected Job logs on stdout.
# Side effects: Performs read-only Kubernetes API requests; it does not mutate cluster resources.
# Exit behavior: Existence and status functions return 0 only for an existing/succeeded Job;
#   log acquisition propagates kubectl's exit status.

# verification_job_exists reports whether one Job exists in the target namespace.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Job name.
#
# Returns:
#   0: The Job exists.
#   Non-zero: kubectl could not read the Job.
verification_job_exists() {
	local namespace="$1"
	local job="$2"

	kubectl -n "$namespace" get "job/${job}" >/dev/null 2>&1
}

# verification_job_succeeded reports the current counters for one Job and requires success.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Job name.
#
# Returns:
#   0: At least one Job pod succeeded and none failed.
#   1: The Job is failed, active, absent, or otherwise incomplete.
verification_job_succeeded() {
	local namespace="$1"
	local job="$2"
	local status succeeded failed active

	status="$(
		kubectl -n "$namespace" get "job/${job}" \
			-o 'jsonpath={.status.succeeded}{"|"}{.status.failed}{"|"}{.status.active}' \
			2>/dev/null || true
	)"
	IFS='|' read -r succeeded failed active <<<"$status"
	succeeded="${succeeded:-0}"
	failed="${failed:-0}"
	active="${active:-0}"

	echo "job/${job} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}" >&2

	if [[ "$failed" -ge 1 ]]; then
		return 1
	fi
	if [[ "$succeeded" -ge 1 ]]; then
		return 0
	fi

	return 1
}

# verification_job_logs returns one bounded snapshot of all container logs for a Job.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Job name.
#
# Outputs:
#   Up to 2,000 recent log lines on stdout.
#
# Returns:
#   kubectl's log-query exit status.
verification_job_logs() {
	local namespace="$1"
	local job="$2"

	kubectl -n "$namespace" logs -l "job-name=${job}" --all-containers --tail=2000 2>/dev/null
}
