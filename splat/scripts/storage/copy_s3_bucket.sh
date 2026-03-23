#!/usr/bin/env bash
set -euo pipefail

# Copy all objects from one Ceph S3 bucket to another using an in-cluster Job.
#
# This keeps large transfers close to Nautilus storage rather than routing them through the
# operator workstation.
# NOTE: Credentials must have read access to the source bucket and write access to the dest.
#
# Requires:
#   - kubectl context pointing at Nautilus
#   - an S3 credentials Secret in the namespace (default: s3-credentials)
#
# Usage:
#   # Values load from configs/storage.yaml by default (or set explicitly)
#   export K8S_NAMESPACE=ihv-cenic
#   export SECRET_SOURCE_NAMESPACE=$(kubectl config view --minify --output 'jsonpath={..namespace}')
#   export S3_SRC_BUCKET=ihv-cenic-s3
#   export S3_DST_BUCKET=ihv-cenic-s3
#   ./splat/scripts/storage/copy_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"
load_storage_config

: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_SRC_BUCKET:=${S3_BUCKET:-ihv-cenic-s3}}"
: "${S3_DST_BUCKET:=${S3_BUCKET:-}}"
: "${S3_SYNC_ARGS:=--only-show-errors}"
: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

require K8S_NAMESPACE
require S3_SRC_BUCKET
require S3_DST_BUCKET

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
		-e "s|__S3_SRC_BUCKET__|${S3_SRC_BUCKET}|g" \
		-e "s|__S3_DST_BUCKET__|${S3_DST_BUCKET}|g" \
		-e "s|__S3_SYNC_ARGS__|${S3_SYNC_ARGS}|g" \
		"$src"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render "${root}/k8s/jobs/s3-sync.job.yaml" >"${tmpdir}/s3-sync.job.yaml"

job="s3-sync-${run_id}"

echo "========================================" >&2
echo "Copying S3 bucket contents" >&2
echo "  Source: s3://${S3_SRC_BUCKET}" >&2
echo "  Dest:   s3://${S3_DST_BUCKET}" >&2
echo "========================================" >&2

kubectl -n "$K8S_NAMESPACE" apply -f "${tmpdir}/s3-sync.job.yaml"

"${root}/scripts/wait_job.sh" "$job" "$K8S_NAMESPACE"
