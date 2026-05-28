#!/usr/bin/env bash
set -euo pipefail

# Create or validate a Ceph S3 bucket using an in-cluster Job.
#
# The operation runs inside Kubernetes so every operator can reuse the same namespace-scoped
# credential flow instead of configuring local AWS CLI state first.
# This wrapper is the thin local entrypoint: it resolves the shared storage defaults, allocates a
# bounded run ID for the Job name, and delegates the actual bucket creation/validation to the
# rendered in-cluster manifest.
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
#   ./storage/scripts/create_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/common.sh
source "${root}/splat/scripts/common.sh"
load_storage_config

run_id="$(prepare_incluster_storage_job S3_BUCKET)"

# Keep the local wrapper and rendered manifest on the same run token so logs and Job names remain
# easy to correlate when operators inspect manual bucket operations later.
job="s3-mkbucket-${run_id}"

run_rendered_k8s_job \
	"${root}/splat/k8s/jobs/s3-mkbucket.job.yaml" \
	"s3-mkbucket.job.yaml" \
	"${K8S_NAMESPACE}" \
	"${job}" \
	"required" \
	"RUN_ID" "${run_id}" \
	"S3_SECRET_NAME" "${S3_SECRET_NAME}" \
	"S3_BUCKET" "${S3_BUCKET}"

echo "OK: bucket ready: ${S3_BUCKET}" >&2
