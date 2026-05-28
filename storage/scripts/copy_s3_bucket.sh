#!/usr/bin/env bash
set -euo pipefail

# Copy all objects from one Ceph S3 bucket to another using an in-cluster Job.
#
# This keeps large transfers close to Nautilus storage rather than routing them through the
# operator workstation.
# NOTE: Credentials must have read access to the source bucket and write access to the dest.
# The local shell wrapper is intentionally small: it normalizes source/destination defaults,
# prints a human-readable transfer summary, and then hands the heavy copy to the rendered
# Kubernetes Job.
#
# Requires:
#   - kubectl context pointing at Nautilus
#   - an S3 credentials Secret in the namespace (default: s3-credentials)
#
# Usage:
#   # Values load from configs/storage.yaml by default (or set explicitly)
#   export K8S_NAMESPACE=ihv-cenic
#   export SECRET_SOURCE_NAMESPACE=$(kubectl config view --minify --output 'jsonpath={..namespace}')
#   export S3_SRC_BUCKET=ihv-cenic
#   export S3_DST_BUCKET=ihv-cenic
#   ./storage/scripts/copy_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/common.sh
source "${root}/splat/scripts/common.sh"
load_storage_config

: "${S3_SRC_BUCKET:=${S3_BUCKET:-ihv-cenic}}"
: "${S3_DST_BUCKET:=${S3_BUCKET:-}}"
: "${S3_SYNC_ARGS:=--only-show-errors}"
# prepare_incluster_storage_job validates the required env and gives this one-off copy a bounded
# token that fits the Job naming constraints shared across the storage helpers.
run_id="$(prepare_incluster_storage_job S3_SRC_BUCKET S3_DST_BUCKET)"

job="s3-sync-${run_id}"

echo "========================================" >&2
echo "Copying S3 bucket contents" >&2
echo "  Source: s3://${S3_SRC_BUCKET}" >&2
echo "  Dest:   s3://${S3_DST_BUCKET}" >&2
echo "========================================" >&2

run_rendered_k8s_job \
	"${root}/splat/k8s/jobs/s3-sync.job.yaml" \
	"s3-sync.job.yaml" \
	"${K8S_NAMESPACE}" \
	"${job}" \
	"required" \
	"RUN_ID" "${run_id}" \
	"S3_SECRET_NAME" "${S3_SECRET_NAME}" \
	"S3_SRC_BUCKET" "${S3_SRC_BUCKET}" \
	"S3_DST_BUCKET" "${S3_DST_BUCKET}" \
	"S3_SYNC_ARGS" "${S3_SYNC_ARGS}"
