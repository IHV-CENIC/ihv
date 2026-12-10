#!/usr/bin/env bash
set -euo pipefail

# Load storage-related defaults and, optionally, Ceph S3 credentials from Kubernetes.
#
# Local helper scripts source this file so they agree on bucket names, endpoints, mount
# defaults, and the optional "pull creds from secret" behavior. It is the storage-side twin of
# scene_env.sh: checked-in YAML sets non-secret defaults, while optional secret loading fills in
# credentials only when a caller explicitly opts in.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./load_yaml_env.sh
source "${here}/load_yaml_env.sh"

STORAGE_CONFIG_PATH="${STORAGE_CONFIG_PATH:-${root}/configs/storage.yaml}"
STORAGE_CONFIG_OVERRIDE="${STORAGE_CONFIG_OVERRIDE:-0}"
load_yaml_env "${STORAGE_CONFIG_PATH}" "${STORAGE_CONFIG_OVERRIDE}"

STORAGE_LOAD_K8S_SECRET="${STORAGE_LOAD_K8S_SECRET:-0}"

# _load_k8s_secret_creds fills missing S3 credential env vars from the namespace Secret.
# Existing shell exports win so callers can override individual values for one run without
# mutating the shared Secret.
_load_k8s_secret_creds() {
	if ! command -v kubectl >/dev/null 2>&1; then
		echo "WARN: kubectl not found; skipping k8s secret load." >&2
		return 0
	fi
	if [[ -z "${K8S_NAMESPACE:-}" || -z "${S3_SECRET_NAME:-}" ]]; then
		echo "WARN: K8S_NAMESPACE or S3_SECRET_NAME not set; skipping k8s secret load." >&2
		return 0
	fi
	# Source the shared reader only on this opt-in path, so the default path needs no k8s/ files.
	# shellcheck source=k8s/runtime/k8s_secret_values.sh
	source "${root}/../k8s/runtime/k8s_secret_values.sh"
	k8s_secret_fill_unset_env "${K8S_NAMESPACE}" "${S3_SECRET_NAME}" \
		AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY S3_ENDPOINT_URL
}

if [[ "${STORAGE_LOAD_K8S_SECRET}" == "1" ]]; then
	_load_k8s_secret_creds
fi

# Defaults for storage-related scripts.
export S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
export RCLONE_DAEMON="${RCLONE_DAEMON:-1}"
export RCLONE_LOG_LEVEL="${RCLONE_LOG_LEVEL:-INFO}"
export IMPORT_READONLY="${IMPORT_READONLY:-1}"
export AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

export STORAGE_CONFIG_LOADED=1
