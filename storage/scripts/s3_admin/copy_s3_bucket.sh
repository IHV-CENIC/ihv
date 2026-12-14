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
#   ./storage/scripts/s3_admin/copy_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"

: "${S3_SRC_BUCKET:=${S3_BUCKET:-ihv-cenic}}"
: "${S3_DST_BUCKET:=${S3_BUCKET:-}}"
: "${S3_SYNC_ARGS:=--only-show-errors}"

echo "========================================" >&2
echo "Copying S3 bucket contents" >&2
echo "  Source: s3://${S3_SRC_BUCKET}" >&2
echo "  Dest:   s3://${S3_DST_BUCKET}" >&2
echo "========================================" >&2

run_incluster_storage_job \
	"s3-sync" \
	"s3-sync.job.yaml" \
	"required" \
	"S3_SRC_BUCKET,S3_DST_BUCKET" \
	"S3_SRC_BUCKET" "${S3_SRC_BUCKET}" \
	"S3_DST_BUCKET" "${S3_DST_BUCKET}" \
	"S3_SYNC_ARGS" "${S3_SYNC_ARGS}"
