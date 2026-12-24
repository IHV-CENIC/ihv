#!/usr/bin/env bash
set -euo pipefail

# Apply the restart-family failure-logging manifests and optionally recreate the validation Job.
# Each manifest comes from HEAD, so the uncommitted edit of another session stays out.
#
# Usage: bash k8s/failure_logging/apply_restart_failure_logging_manifests.sh
#
# Optional environment:
#   K8S_NAMESPACE            Target namespace for all applies (default: ihv-cenic)
#   RUN_VALIDATION_JOB       Set to 0 to skip deleting/recreating the validation Job
#   VALIDATION_MANIFEST_PATH Override path to the restart validation manifest

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${RUN_VALIDATION_JOB:=1}"
: "${VALIDATION_RBAC_MANIFEST_PATH:=${root}/notebooks/k8s/failure-log-validation.rbac.yaml}"
: "${VALIDATION_MANIFEST_PATH:=${root}/notebooks/k8s/failure-log-validation-restart.job.yaml}"

manifest_paths=(
	"storage/k8s/cephfs-webdav-restart.yaml"
	"notebooks/k8s/jhub-proxy-restart.yaml"
	"ingestion/deploy/dagster/k8s/dagster-restart.yaml"
	"ingestion/deploy/dagster/k8s/dagster-webdav-restart.yaml"
	"map/k8s/stac-api-restart.yaml"
)

command -v kubectl >/dev/null || { echo "Missing required command: kubectl" >&2; exit 2; }
[[ -f "${VALIDATION_RBAC_MANIFEST_PATH}" ]] || {
	echo "Missing validation RBAC manifest: ${VALIDATION_RBAC_MANIFEST_PATH}" >&2
	exit 2
}
[[ -f "${VALIDATION_MANIFEST_PATH}" ]] || {
	echo "Missing validation manifest: ${VALIDATION_MANIFEST_PATH}" >&2
	exit 2
}

apply_committed=(python3 "${root}/k8s/dev/apply_committed.py" apply -n "${K8S_NAMESPACE}")
"${apply_committed[@]}" "${manifest_paths[@]/#/${root}/}"

if [[ "${RUN_VALIDATION_JOB}" == "1" ]]; then
	"${apply_committed[@]}" "${VALIDATION_RBAC_MANIFEST_PATH}"
	# Read the Job manifest before the delete, so an uncommitted manifest keeps the old Job.
	python3 "${root}/k8s/dev/apply_committed.py" show "${VALIDATION_MANIFEST_PATH}" >/dev/null
	kubectl -n "${K8S_NAMESPACE}" delete job failure-log-validation-restart --ignore-not-found=true
	"${apply_committed[@]}" "${VALIDATION_MANIFEST_PATH}"
fi
