#!/usr/bin/env bash
# Archive the current splat/ tree and upload it with the build-context Job.
#
# Usage:
#   bash splat/scripts/upload_splat_buildctx.sh
#
# Optional environment:
#   K8S_NAMESPACE     Target namespace for the ConfigMap and upload Job.
#   S3_SECRET_NAME    Secret providing the S3 credentials for the Job.
#   S3_CONTEXT_BUCKET Bucket that will receive the uploaded tarball.
#   S3_CONTEXT_KEY    Object key for the uploaded tarball.
#   ARCHIVE_PATH      Local tarball path created before the upload Job runs.
#   CONFIGMAP_NAME    ConfigMap name used to pass the tarball to the Job.
#   JOB_NAME          Upload Job name.

set -euo pipefail

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
archive_path="${ARCHIVE_PATH:-$repo_root/tmp/splat-buildctx.tgz}"

mkdir -p "$(dirname "$archive_path")"
rm -f "$archive_path"

tar -C "$repo_root" -czf "$archive_path" splat

# Delegate the shared upload path to the archive-based helper so tar creation stays separate from
# the ConfigMap render/apply/wait flow.
ARCHIVE_PATH="$archive_path" bash "${repo_root}/splat/scripts/upload_buildctx_from_archive.sh"