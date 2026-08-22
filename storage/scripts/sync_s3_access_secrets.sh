#!/usr/bin/env bash
set -euo pipefail

# Synchronize distinct read-only and read/write S3 identities from an ignored dotenv file into
# runtime-only Kubernetes Secrets. Parse the requested assignments as data; never source the
# whole file because unrelated dotenv values need not be valid shell syntax.

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
env_file="${S3_ACCESS_ENV_FILE:-${repo_root}/.env}"
namespace="${K8S_NAMESPACE:-ihv-cenic}"

read_env_value() {
	local key="$1" value
	value="$(sed -n "s/^${key}=//p" "${env_file}" | tail -n 1)"
	value="${value%\"}"
	value="${value#\"}"
	if [[ -z "${value}" ]]; then
		echo "${env_file} is missing a non-empty ${key} assignment." >&2
		exit 2
	fi
	printf %s "${value}"
}

endpoint_url="$(read_env_value S3_ENDPOINT_URL)"
read_username="$(read_env_value S3_READ_USERNAME)"
read_access_key="$(read_env_value S3_READ_ACCESS_KEY)"
read_secret_key="$(read_env_value S3_READ_SECRET_KEY)"
readwrite_username="$(read_env_value S3_READWRITE_USERNAME)"
readwrite_access_key="$(read_env_value S3_READWRITE_ACCESS_KEY)"
readwrite_secret_key="$(read_env_value S3_READWRITE_SECRET_KEY)"

sync_secret() {
	local secret_name="$1" username="$2" access_key="$3" secret_key="$4"
	kubectl -n "${namespace}" create secret generic "${secret_name}" \
		"--from-literal=S3_USERNAME=${username}" \
		"--from-literal=AWS_ACCESS_KEY_ID=${access_key}" \
		"--from-literal=AWS_SECRET_ACCESS_KEY=${secret_key}" \
		"--from-literal=S3_ENDPOINT_URL=${endpoint_url}" \
		--dry-run=client -o yaml | kubectl -n "${namespace}" apply -f -
}

sync_secret s3-readonly-credentials \
	"${read_username}" "${read_access_key}" "${read_secret_key}"
sync_secret s3-readwrite-credentials \
	"${readwrite_username}" "${readwrite_access_key}" "${readwrite_secret_key}"

unset endpoint_url read_username read_access_key read_secret_key
unset readwrite_username readwrite_access_key readwrite_secret_key
