#!/usr/bin/env bash
set -euo pipefail

# Purpose: Print the live bucket policy statements and the top level of IHV/PUBLISHED/ without
#   printing credentials or object contents.
# Usage: ./storage/scripts/s3_admin/audit_public_s3_prefix.sh
# Environment: K8S_NAMESPACE (default ihv-cenic), S3_SECRET_NAME (default s3-credentials), and
#   S3_BUCKET (default ihv-cenic). splat/scripts/storage_env.sh reads S3_ENDPOINT_URL from
#   splat/configs/storage.yaml when it is unset, then fills unset AWS keys from the Secret.
# Requires: kubectl, aws, jq, and python3 with PyYAML.
# Output: two JSON documents. The first holds the policy statements. The second holds the
#   prefixes and direct objects one level below IHV/PUBLISHED/.
# Side effects: none. The script only reads.
# Exit: 0 after both reads. A failed read exits nonzero.

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
export K8S_NAMESPACE="${K8S_NAMESPACE:-ihv-cenic}"
export S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"
export S3_BUCKET="${S3_BUCKET:-ihv-cenic}"
export STORAGE_LOAD_K8S_SECRET=1

# The absolute source path is derived from this script so the helper works from any cwd.
# shellcheck disable=SC1091
source "${repo_root}/splat/scripts/storage_env.sh"

endpoint_args=(--endpoint-url "${S3_ENDPOINT_URL}")

policy="$(aws "${endpoint_args[@]}" s3api get-bucket-policy --bucket "${S3_BUCKET}" --query Policy --output text)"
printf '%s\n' "${policy}" | jq '{Version, Statement: [.Statement[] | {Sid, Effect, Principal, Action, Resource, Condition}]}'

aws "${endpoint_args[@]}" s3api list-objects-v2 \
	--bucket "${S3_BUCKET}" \
	--prefix 'IHV/PUBLISHED/' \
	--delimiter '/' \
	--output json |
	jq '{
		top_level_prefixes: [.CommonPrefixes[]?.Prefix],
		direct_objects: [.Contents[]? | {key: .Key, bytes: .Size, last_modified: .LastModified}]
	}'
