#!/usr/bin/env bash
set -euo pipefail

# wait_job.sh <job-name> <namespace>
# Waits for a Kubernetes Job to complete and prints logs on failure.

job_name="${1:-}"
namespace="${2:-${K8S_NAMESPACE:-ihv-cenic}}"

if [[ -z "${job_name}" ]]; then
	echo "Usage: $0 <job-name> <namespace>" >&2
	exit 2
fi

if ! command -v kubectl >/dev/null 2>&1; then
	echo "kubectl not found." >&2
	exit 2
fi

# Wait for completion (timeout can be overridden via WAIT_TIMEOUT, default 20m)
wait_timeout="${WAIT_TIMEOUT:-20m}"

if ! kubectl -n "${namespace}" wait --for=condition=complete --timeout="${wait_timeout}" "job/${job_name}" >/dev/null; then
	echo "Job did not complete: ${job_name}" >&2
	kubectl -n "${namespace}" describe "job/${job_name}" >&2 || true
	kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=2000 >&2 || true
	exit 1
fi

# Success path: show last logs for context
kubectl -n "${namespace}" logs -l "job-name=${job_name}" --all-containers --tail=200 >&2 || true
