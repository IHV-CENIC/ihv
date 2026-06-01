#!/usr/bin/env bash
# Upload a prebuilt splat build-context archive with the checked-in upload Job.
#
# Usage:
#   ARCHIVE_PATH=/path/to/buildctx.tgz bash splat/scripts/upload_buildctx_from_archive.sh
#
# Required environment:
#   ARCHIVE_PATH      Local tarball path to upload through the Job.
#
# Optional environment:
#   K8S_NAMESPACE     Target namespace for the ConfigMap and upload Job.
#   S3_SECRET_NAME    Secret providing the S3 credentials for the Job.
#   S3_CONTEXT_BUCKET Bucket that will receive the uploaded tarball.
#   S3_CONTEXT_KEY    Object key for the uploaded tarball.
#   CONFIGMAP_NAME    ConfigMap name used to pass the tarball to the Job.
#   JOB_NAME          Upload Job name.

set -euo pipefail

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"

# shellcheck source=./common.sh
source "${repo_root}/splat/scripts/common.sh"
ensure_kubectl_binary

namespace="${K8S_NAMESPACE:-ihv-cenic}"
s3_secret_name="${S3_SECRET_NAME:-s3-credentials}"
s3_context_bucket="${S3_CONTEXT_BUCKET:-ihv-cenic}"
s3_context_key="${S3_CONTEXT_KEY:-buildctx/splat-buildctx-latest.tgz}"
archive_path="${ARCHIVE_PATH:?set ARCHIVE_PATH}"
configmap_name="${CONFIGMAP_NAME:-buildctx-latest}"
job_name="${JOB_NAME:-upload-buildctx}"

apply_file_configmap "$namespace" "$configmap_name" --from-file=context.tgz="$archive_path"

delete_k8s_job_if_present "$namespace" "$job_name"
apply_rendered_k8s_manifest \
  "$repo_root/splat/k8s/jobs/upload-buildctx.job.yaml" \
  "$namespace" \
  S3_SECRET_NAME "$s3_secret_name" \
  S3_CONTEXT_BUCKET "$s3_context_bucket" \
  S3_CONTEXT_KEY "$s3_context_key" >/dev/null
kubectl -n "$namespace" wait --for=condition=complete --timeout=300s "job/$job_name" >/dev/null
kubectl -n "$namespace" logs "job/$job_name" --tail=50

echo "Uploaded $archive_path to s3://$s3_context_bucket/$s3_context_key"
