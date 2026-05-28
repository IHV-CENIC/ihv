#!/usr/bin/env bash
set -euo pipefail

# Set a public-read policy on a Ceph S3 bucket using an in-cluster Job.
# This makes all objects in the bucket publicly readable (no authentication required).
#
# Because the result is externally visible and effectively irreversible without a follow-up policy
# change, this wrapper keeps the operator confirmation in the local shell before the Job is ever
# submitted.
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
#   export S3_BUCKET=ihv-cenic
#   ./storage/scripts/set_public_read_policy.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/common.sh
source "${root}/splat/scripts/common.sh"
load_storage_config

run_id="$(prepare_incluster_storage_job S3_BUCKET)"

job="s3-public-policy-${run_id}"

echo "========================================" >&2
echo "WARNING: This will make ALL objects in bucket '${S3_BUCKET}' publicly readable!" >&2
echo "Anyone with the URL will be able to download files without authentication." >&2
echo "========================================" >&2
echo "" >&2
echo "Bucket: ${S3_BUCKET}" >&2
echo "Endpoint: ${S3_ENDPOINT_URL:-default}" >&2
echo "" >&2
# Require an explicit local confirmation so automated shells or pasted commands do not silently
# publish the bucket contents without an operator acknowledging the impact.
read -p "Continue? [y/N] " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
	echo "Aborted." >&2
	exit 1
fi

echo "Waiting for job to complete..." >&2
run_rendered_k8s_job \
	"${root}/splat/k8s/jobs/s3-public-read-policy.job.yaml" \
	"s3-public-read-policy.job.yaml" \
	"${K8S_NAMESPACE}" \
	"${job}" \
	"fallback" \
	"RUN_ID" "${run_id}" \
	"S3_SECRET_NAME" "${S3_SECRET_NAME}" \
	"S3_BUCKET" "${S3_BUCKET}"

echo "" >&2
echo "Policy applied! Objects are now publicly readable at:" >&2
echo "  ${S3_ENDPOINT_URL:-https://s3.amazonaws.com}/${S3_BUCKET}/<object-key>" >&2
