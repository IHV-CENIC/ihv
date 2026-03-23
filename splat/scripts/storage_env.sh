#!/usr/bin/env bash
set -euo pipefail

# Load storage-related defaults and, optionally, Ceph S3 credentials from Kubernetes.
#
# Local helper scripts source this file so they agree on bucket names, endpoints, mount
# defaults, and the optional "pull creds from secret" behavior.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./load_yaml_env.sh
source "${here}/load_yaml_env.sh"

STORAGE_CONFIG_PATH="${STORAGE_CONFIG_PATH:-${root}/configs/storage.yaml}"
STORAGE_CONFIG_OVERRIDE="${STORAGE_CONFIG_OVERRIDE:-0}"
if [[ -f "${STORAGE_CONFIG_PATH}" ]]; then
	load_yaml_env "${STORAGE_CONFIG_PATH}" "${STORAGE_CONFIG_OVERRIDE}"
else
	echo "WARN: storage config not found at ${STORAGE_CONFIG_PATH}" >&2
fi

STORAGE_LOAD_K8S_SECRET="${STORAGE_LOAD_K8S_SECRET:-0}"

_decode_b64() {
	local value="$1"
	if [[ -z "${value}" ]]; then
		return 0
	fi
	if base64 --decode >/dev/null 2>&1 <<<"${value}"; then
		base64 --decode <<<"${value}"
	else
		base64 -D <<<"${value}"
	fi
}

_get_k8s_secret_field() {
	local key="$1"
	kubectl -n "${K8S_NAMESPACE}" get secret "${S3_SECRET_NAME}" -o "jsonpath={.data.${key}}" 2>/dev/null || true
}

_load_k8s_secret_creds() {
	if ! command -v kubectl >/dev/null 2>&1; then
		echo "WARN: kubectl not found; skipping k8s secret load." >&2
		return 0
	fi
	if [[ -z "${K8S_NAMESPACE:-}" || -z "${S3_SECRET_NAME:-}" ]]; then
		echo "WARN: K8S_NAMESPACE or S3_SECRET_NAME not set; skipping k8s secret load." >&2
		return 0
	fi

	if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
		AWS_ACCESS_KEY_ID="$(_decode_b64 "$(_get_k8s_secret_field AWS_ACCESS_KEY_ID)")"
		export AWS_ACCESS_KEY_ID
	fi
	if [[ -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
		AWS_SECRET_ACCESS_KEY="$(_decode_b64 "$(_get_k8s_secret_field AWS_SECRET_ACCESS_KEY)")"
		export AWS_SECRET_ACCESS_KEY
	fi
	if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
		S3_ENDPOINT_URL="$(_decode_b64 "$(_get_k8s_secret_field S3_ENDPOINT_URL)")"
		export S3_ENDPOINT_URL
	fi
}

if [[ "${STORAGE_LOAD_K8S_SECRET}" == "1" ]]; then
	_load_k8s_secret_creds
fi

# Defaults for storage-related scripts.
export S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
export RCLONE_DAEMON="${RCLONE_DAEMON:-1}"
export RCLONE_LOG_LEVEL="${RCLONE_LOG_LEVEL:-INFO}"
export IMPORT_READONLY="${IMPORT_READONLY:-1}"
export S3FS_OPTS="${S3FS_OPTS:-allow_other,use_path_request_style,default_acl=private,enable_noobj_cache}"
export AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

export STORAGE_CONFIG_LOADED=1
