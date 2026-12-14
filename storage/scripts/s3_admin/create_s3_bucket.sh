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
#   ./storage/scripts/s3_admin/create_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"

run_single_bucket_storage_job "s3-mkbucket" "s3-mkbucket.job.yaml"

echo "OK: bucket ready: ${S3_BUCKET}" >&2
