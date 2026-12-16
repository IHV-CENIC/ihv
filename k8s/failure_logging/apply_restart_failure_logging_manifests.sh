#!/usr/bin/env bash
set -euo pipefail

# Apply the restart-family failure-logging manifests and optionally recreate the validation Job.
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
	"map/k8s/postgis-restart.yaml"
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

for manifest_path in "${manifest_paths[@]}"; do
	src_path="${root}/${manifest_path}"
	[[ -f "${src_path}" ]] || {
		echo "Missing manifest: ${src_path}" >&2
		exit 2
	}
	kubectl -n "${K8S_NAMESPACE}" apply -f "${src_path}"
done

if [[ "${RUN_VALIDATION_JOB}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply -f "${VALIDATION_RBAC_MANIFEST_PATH}"
	kubectl -n "${K8S_NAMESPACE}" delete job failure-log-validation-restart --ignore-not-found=true
	kubectl -n "${K8S_NAMESPACE}" apply -f "${VALIDATION_MANIFEST_PATH}"
fi
