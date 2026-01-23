#!/usr/bin/env bash
set -euo pipefail

# Mount a Nautilus Ceph S3 bucket to a local directory using s3fs-fuse.
#
# NOTE: Homebrew no longer provides `s3fs` on macOS (formula is Linux-only). If you're on
# macOS, use the rclone-based helper instead:
#   ./splat/scripts/mount_s3_import_export_rclone.sh
#
# This script sets up a FUSE mount for easy file transfer between local machine
# and S3 storage (input images/video and exports/output).
#
# Required env vars:
#   S3_BUCKET              S3 bucket name
#   AWS_ACCESS_KEY_ID      S3 access key
#   AWS_SECRET_ACCESS_KEY  S3 secret key
#
# Optional env vars:
#   S3_ENDPOINT_URL        Custom S3 endpoint (default: https://s3-west.nrp-nautilus.io for Nautilus)
#   MOUNT_POINT            Local directory to mount (default: ./s3-mount)
#   S3FS_OPTS              Additional s3fs options (default: allows read/write, no strict permissions)
#
# Prerequisites:
#   - Linux: s3fs-fuse must be installed:
#     Ubuntu/Debian: sudo apt-get install s3fs
#     RHEL/CentOS: sudo yum install s3fs-fuse
#   - macOS: use rclone instead (see note above)
#
# Usage:
#   export S3_BUCKET=ihv-splat-ordingj-xxxx
#   export AWS_ACCESS_KEY_ID='...'
#   export AWS_SECRET_ACCESS_KEY='...'
#   ./splat/scripts/mount_s3_local.sh
#
# To unmount:
#   macOS: umount ./s3-mount
#   Linux: fusermount -u ./s3-mount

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

# Check for s3fs (Linux-only via common package managers)
if ! command -v s3fs >/dev/null 2>&1; then
	echo "ERROR: s3fs-fuse not found." >&2
	echo "" >&2
	echo "Install s3fs-fuse first:" >&2
	echo "  Ubuntu/Debian: sudo apt-get install s3fs" >&2
	echo "  RHEL/CentOS: sudo yum install s3fs-fuse" >&2
	echo "" >&2
	echo "On macOS, use rclone instead:" >&2
	echo "  brew install rclone" >&2
	echo "  brew install --cask macfuse" >&2
	echo "  ./splat/scripts/mount_s3_import_export_rclone.sh" >&2
	echo "" >&2
	exit 2
fi

require S3_BUCKET
require AWS_ACCESS_KEY_ID
require AWS_SECRET_ACCESS_KEY

# Defaults
: "${S3_ENDPOINT_URL:=https://s3-west.nrp-nautilus.io}"
: "${MOUNT_POINT:=${root}/s3-mount}"
: "${S3FS_OPTS:=allow_other,use_path_request_style,default_acl=private,enable_noobj_cache}"

# Parse endpoint to extract URL
endpoint_host="${S3_ENDPOINT_URL#https://}"
endpoint_host="${endpoint_host#http://}"
endpoint_url="${S3_ENDPOINT_URL}"

# Create mount point if it doesn't exist
if [[ ! -d "${MOUNT_POINT}" ]]; then
	echo "Creating mount point: ${MOUNT_POINT}"
	mkdir -p "${MOUNT_POINT}"
fi

# Check if already mounted
if mount | grep -q "s3fs.*${MOUNT_POINT}"; then
	echo "WARNING: ${MOUNT_POINT} appears to already be mounted." >&2
	echo "To unmount first:" >&2
	if [[ "$OSTYPE" == "darwin"* ]]; then
		echo "  umount \"${MOUNT_POINT}\"" >&2
	else
		echo "  fusermount -u \"${MOUNT_POINT}\"" >&2
	fi
	exit 1
fi

# Create credentials file (s3fs requires this format)
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

creds_file="${tmpdir}/s3fs-passwd"
echo "${AWS_ACCESS_KEY_ID}:${AWS_SECRET_ACCESS_KEY}" >"${creds_file}"
chmod 600 "${creds_file}"

echo "Mounting S3 bucket: s3://${S3_BUCKET}"
echo "  Endpoint: ${endpoint_url}"
echo "  Mount point: ${MOUNT_POINT}"
echo ""

# Mount the bucket
if s3fs "${S3_BUCKET}" "${MOUNT_POINT}" \
	-o passwd_file="${creds_file}" \
	-o url="${endpoint_url}" \
	-o "${S3FS_OPTS}"; then
	echo ""
	echo "✓ Successfully mounted s3://${S3_BUCKET} to ${MOUNT_POINT}"
	echo ""
	echo "To unmount:"
	if [[ "$OSTYPE" == "darwin"* ]]; then
		echo "  umount \"${MOUNT_POINT}\""
	else
		echo "  fusermount -u \"${MOUNT_POINT}\""
	fi
	echo ""

	# Show contents
	echo "Current bucket contents:"
	find "${MOUNT_POINT}" -maxdepth 1 -mindepth 1 -print | head -20

	entry_count=$(find "${MOUNT_POINT}" -maxdepth 1 -mindepth 1 -print | wc -l)
	if [[ "$entry_count" -gt 20 ]]; then
		echo "... (showing first 20 entries)"
	fi
else
	echo ""
	echo "ERROR: Failed to mount S3 bucket" >&2
	echo "Check your credentials and endpoint URL" >&2
	exit 1
fi
