#!/usr/bin/env bash
set -euo pipefail

# Creates (or validates) a Ceph S3 bucket using in-cluster credentials.
#
# Requires:
#   - kubectl context pointing at Nautilus
#   - an S3 credentials Secret in the namespace (default: s3-credentials)
#
# Usage:
#   export K8S_NAMESPACE=ordingj
#   export S3_BUCKET=my-bucket-name
#   ./splat/scripts/create_s3_bucket.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "Missing required env var: ${name}" >&2
    exit 2
  fi
}

: "${S3_SECRET_NAME:=s3-credentials}"

require K8S_NAMESPACE
require S3_BUCKET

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

render "${root}/k8s/jobs/s3-mkbucket.job.yaml" > "${tmpdir}/s3-mkbucket.job.yaml"

job="s3-mkbucket-${run_id}"

kubectl -n "$K8S_NAMESPACE" apply -f "${tmpdir}/s3-mkbucket.job.yaml"
"${here}/wait_job.sh" "$job" "$K8S_NAMESPACE"

echo "OK: bucket ready: ${S3_BUCKET}" >&2
