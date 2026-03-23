#!/usr/bin/env bash
set -euo pipefail

# Create or validate a Ceph S3 bucket using an in-cluster Job.
#
# The operation runs inside Kubernetes so every operator can reuse the same namespace-scoped
# credential flow instead of configuring local AWS CLI state first.
#
# Requires:
#   - kubectl context pointing at Nautilus
#   - an S3 credentials Secret in the namespace (default: s3-credentials)
#
# Usage:
#   # Values load from configs/storage.yaml by default (or set explicitly)
#   export K8S_NAMESPACE=ihv-cenic
#   export SECRET_SOURCE_NAMESPACE=$(kubectl config view --minify --output 'jsonpath={..namespace}')
#   export S3_BUCKET=my-bucket-name
#   ./splat/scripts/storage/create_s3_bucket.sh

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

render "${root}/k8s/jobs/s3-mkbucket.job.yaml" >"${tmpdir}/s3-mkbucket.job.yaml"

job="s3-mkbucket-${run_id}"

kubectl -n "$K8S_NAMESPACE" apply -f "${tmpdir}/s3-mkbucket.job.yaml"
"${root}/scripts/wait_job.sh" "$job" "$K8S_NAMESPACE"

echo "OK: bucket ready: ${S3_BUCKET}" >&2
