#!/usr/bin/env bash
set -euo pipefail

# Mount Nautilus Ceph S3 prefixes to local directories using rclone.
#
# NOTE: This script is now a thin wrapper around:
#   ./splat/scripts/storage/mount_s3_bucket_root_rclone.sh --mode import-export
#
# This is the recommended local-mount approach on macOS (Homebrew no longer ships `s3fs`).
# It mounts *two* prefixes:
#   - import: `s3://$S3_BUCKET/$S3_PREFIX_IN`
#   - export: `s3://$S3_BUCKET/$S3_PREFIX_OUT`
#
# Required env vars (loaded from configs/storage.yaml by default):
#   S3_BUCKET
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#   S3_PREFIX_OUT
#   S3_PREFIX_IN            (required unless you mount the whole bucket)
#
# Optional env vars:
#   S3_ENDPOINT_URL         (default: https://s3-west.nrp-nautilus.io)
#   MOUNT_ROOT              (default: <repo>/splat/s3-mount)
#   MOUNT_IMPORT            (default: $MOUNT_ROOT/import)
#   MOUNT_EXPORT            (default: $MOUNT_ROOT/export)
#   IMPORT_READONLY         (default: 1)
#   RCLONE_IMPORT_OPTS      (extra flags appended to import mount)
#   RCLONE_EXPORT_OPTS      (extra flags appended to export mount)
#
# Prerequisites:
#   - macOS: use the official rclone binary for `rclone mount` (Homebrew builds may not
#     include mount support): https://rclone.org/downloads/
#   - FUSE (macOS): `brew install --cask macfuse` (reboot may be required)
#   - Linux: rclone from your package manager is usually fine
#
# Usage:
#   export S3_BUCKET=ihv-splat-ordingj-xxxx
#   export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/mini/images/
#   export S3_PREFIX_OUT=BLOCKS/H4/2026-1-7/mini/splat/${RUN_ID}/
#   export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
#   export AWS_ACCESS_KEY_ID='...'
#   export AWS_SECRET_ACCESS_KEY='...'
#   export RCLONE_BIN="$HOME/bin/rclone-official"   # if you installed the official binary here
#   ./splat/scripts/storage/mount_s3_import_export_rclone.sh
#
# Unmount:
#   ./splat/scripts/storage/unmount_rclone_local.sh <mount-path>

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"
load_storage_config

"${here}/mount_s3_bucket_root_rclone.sh" --mode import-export "$@"
exit $?
