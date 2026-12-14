#!/usr/bin/env bash
set -euo pipefail

# Set a prefix-scoped public-read policy on a Ceph S3 bucket using an in-cluster Job.
# This makes only objects below S3_PUBLIC_READ_PREFIX publicly readable without authentication.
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
#   export S3_PUBLIC_READ_PREFIX=IHV/PUBLISHED/
#   ./storage/scripts/s3_admin/set_public_read_policy.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source-path=SCRIPTDIR
# shellcheck source=../common.sh
source "${here}/../common.sh"

: "${S3_PUBLIC_READ_PREFIX:=IHV/PUBLISHED/}"
if [[ -z "${S3_PUBLIC_READ_PREFIX}" || "${S3_PUBLIC_READ_PREFIX}" == /* || "${S3_PUBLIC_READ_PREFIX}" == *..* ]]; then
	echo "S3_PUBLIC_READ_PREFIX must be a non-empty relative object prefix without '..'." >&2
	exit 2
fi
S3_PUBLIC_READ_PREFIX="${S3_PUBLIC_READ_PREFIX%/}/"

echo "========================================" >&2
echo "WARNING: This will make objects below '${S3_PUBLIC_READ_PREFIX}' in bucket '${S3_BUCKET}' publicly readable!" >&2
echo "Anyone with the URL will be able to download matching files without authentication." >&2
echo "========================================" >&2
echo "" >&2
echo "Bucket: ${S3_BUCKET}" >&2
echo "Public prefix: ${S3_PUBLIC_READ_PREFIX}" >&2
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
run_incluster_storage_job \
	"s3-public-policy" \
	"s3-public-read-policy.job.yaml" \
	"required" \
	"S3_BUCKET,S3_PUBLIC_READ_PREFIX" \
	"S3_BUCKET" "${S3_BUCKET}" \
	"S3_PUBLIC_READ_PREFIX" "${S3_PUBLIC_READ_PREFIX}"

echo "" >&2
echo "Policy applied! Matching objects are now publicly readable at:" >&2
echo "  ${S3_ENDPOINT_URL:-https://s3.amazonaws.com}/${S3_BUCKET}/${S3_PUBLIC_READ_PREFIX}<object-key>" >&2
