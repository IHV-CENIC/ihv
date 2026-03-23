#!/usr/bin/env bash
set -euo pipefail

# Unmount an S3 bucket mount created by `mount_s3_local.sh`.
#
# Usage:
#   ./splat/scripts/storage/unmount_s3_local.sh [mount-point]
#
# If mount-point is not specified, uses default: `~/mnt/ihv-cenic`.
# This helper only detects `s3fs`-style root mounts; use `unmount_rclone_local.sh` for rclone.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

mount_point="${1:-${HOME}/mnt/ihv-cenic}"

if [[ ! -d "${mount_point}" ]]; then
	echo "Mount point not found: ${mount_point}" >&2
	exit 1
fi

# Check if actually mounted
if ! mount | grep -q "s3fs.*${mount_point}"; then
	echo "WARNING: ${mount_point} does not appear to be mounted" >&2
	exit 1
fi

echo "Unmounting: ${mount_point}"

# Unmount based on OS
if [[ "$OSTYPE" == "darwin"* ]]; then
	if umount "${mount_point}"; then
		echo "✓ Successfully unmounted ${mount_point}"
	else
		echo "ERROR: Failed to unmount ${mount_point}" >&2
		exit 1
	fi
else
	if fusermount -u "${mount_point}"; then
		echo "✓ Successfully unmounted ${mount_point}"
	else
		echo "ERROR: Failed to unmount ${mount_point}" >&2
		exit 1
	fi
fi
