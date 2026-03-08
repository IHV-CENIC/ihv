#!/usr/bin/env bash
set -euo pipefail

# Sets a public-read policy on a Ceph S3 bucket using in-cluster credentials.
# This makes all objects in the bucket publicly readable (no authentication required).
#
# Requires:
#   - kubectl context pointing at Nautilus
#   - an S3 credentials Secret in the namespace (default: s3-credentials)
#   - the bucket must already exist
#
# Usage:
#   # Values load from configs/storage.yaml by default (or set explicitly)
#   export K8S_NAMESPACE=ihv-cenic
#   export SECRET_SOURCE_NAMESPACE=$(kubectl config view --minify --output 'jsonpath={..namespace}')
#   export S3_BUCKET=ihv-cenic-s3
#   ./splat/scripts/storage/set_public_read_policy.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"
load_storage_config

: "${S3_SECRET_NAME:=s3-credentials}"
: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

require K8S_NAMESPACE
require S3_BUCKET

ensure_secret_in_namespace "${S3_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"

run_id="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"

# render templates a YAML file by substituting placeholders with env/config values.
# Args:
#   $1: template file path
render() {
	local src="$1"
	sed \
		-e "s|__RUN_ID__|${run_id}|g" \
		-e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
		-e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
		"$src"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render "${root}/k8s/jobs/s3-public-read-policy.job.yaml" >"${tmpdir}/s3-public-read-policy.job.yaml"

job="s3-public-policy-${run_id}"

echo "========================================" >&2
echo "WARNING: This will make ALL objects in bucket '${S3_BUCKET}' publicly readable!" >&2
echo "Anyone with the URL will be able to download files without authentication." >&2
echo "========================================" >&2
echo "" >&2
echo "Bucket: ${S3_BUCKET}" >&2
echo "Endpoint: ${S3_ENDPOINT_URL:-default}" >&2
echo "" >&2
read -p "Continue? [y/N] " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
	echo "Aborted." >&2
	exit 1
fi

kubectl -n "$K8S_NAMESPACE" apply -f "${tmpdir}/s3-public-read-policy.job.yaml"

echo "Waiting for job to complete..." >&2
if command -v "${root}/scripts/wait_job.sh" &>/dev/null; then
	"${root}/scripts/wait_job.sh" "$job" "$K8S_NAMESPACE"
else
	# Fallback: simple wait
	kubectl -n "$K8S_NAMESPACE" wait --for=condition=complete --timeout=60s "job/${job}" || true
fi

echo "" >&2
echo "Policy applied! Objects are now publicly readable at:" >&2
echo "  ${S3_ENDPOINT_URL:-https://s3.amazonaws.com}/${S3_BUCKET}/<object-key>" >&2
