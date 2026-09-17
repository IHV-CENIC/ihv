#!/usr/bin/env bash
set -euo pipefail

# Verify the anonymous ihv-cenic S3 boundary without printing credentials. If the deliberately
# unsigned write probe unexpectedly succeeds, remove that exact probe object with the operator
# identity before failing.

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export K8S_NAMESPACE="${K8S_NAMESPACE:-ihv-cenic}"
export S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"
export S3_BUCKET="${S3_BUCKET:-ihv-cenic}"
export STORAGE_LOAD_K8S_SECRET=1

# The absolute source path is derived from this script so the helper works from any cwd.
# shellcheck disable=SC1091
source "${repo_root}/splat/scripts/storage_env.sh"

base_url="${S3_ENDPOINT_URL%/}/${S3_BUCKET}"
probe_key="IHV/PUBLISHED/.anonymous-write-probe-$(date -u +%Y%m%dT%H%M%SZ)"
curl_args=(--silent --show-error --output /dev/null --connect-timeout 10 --max-time 30)

http_status() {
	curl "${curl_args[@]}" --write-out '%{http_code}' "$@"
}

root_list="$(http_status "${base_url}?list-type=2&max-keys=1")"
ihv_list="$(http_status "${base_url}?list-type=2&prefix=IHV%2F&max-keys=1")"
unsorted_list="$(http_status "${base_url}?list-type=2&prefix=IHV_UPLOAD%2F_unsorted%2F&max-keys=1")"
published_list="$(http_status "${base_url}?list-type=2&prefix=IHV%2FPUBLISHED%2F&max-keys=1")"
sibling_list="$(http_status "${base_url}?list-type=2&prefix=IHV_UPLOAD%2F_reference%2F&max-keys=1")"
direct_get="$(http_status "${base_url}/IHV/PUBLISHED/.DS_Store")"
put_status="$(http_status --request PUT --data-binary 'anonymous write probe' "${base_url}/${probe_key}")"
delete_status="$(http_status --request DELETE "${base_url}/${probe_key}")"

if [[ "${put_status}" =~ ^2 ]]; then
	aws --endpoint-url "${S3_ENDPOINT_URL}" s3api delete-object \
		--bucket "${S3_BUCKET}" \
		--key "${probe_key}" >/dev/null
	echo "ERROR: unsigned PUT succeeded; removed the exact probe object with operator credentials." >&2
	exit 1
fi

printf 'root_list=%s\n' "${root_list}"
printf 'ihv_list=%s\n' "${ihv_list}"
printf 'unsorted_list=%s\n' "${unsorted_list}"
printf 'published_list=%s\n' "${published_list}"
printf 'sibling_list=%s\n' "${sibling_list}"
printf 'published_direct_get=%s\n' "${direct_get}"
printf 'published_put=%s\n' "${put_status}"
printf 'published_delete=%s\n' "${delete_status}"

[[ "${root_list}" == "403" ]]
[[ "${ihv_list}" == "200" ]]
[[ "${unsorted_list}" == "200" ]]
[[ "${published_list}" == "200" ]]
[[ "${sibling_list}" == "403" ]]
[[ "${direct_get}" == "200" ]]
[[ "${put_status}" == "403" ]]
[[ "${delete_status}" == "403" ]]
