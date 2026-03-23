#!/usr/bin/env bash
set -euo pipefail

# Unmount a FUSE mount created by rclone.
#
# This is the expected counterpart for both the bucket-root and import/export rclone mount
# helpers.
#
# Usage:
#   ./splat/scripts/storage/unmount_rclone_local.sh <mount-path>
#
# Notes:
# - macOS prefers `umount` or `diskutil unmount`.
# - Linux typically uses `fusermount -u`.

mount_point="${1:-}"
if [[ -z "${mount_point}" ]]; then
	echo "Usage: $0 <mount-path>" >&2
	exit 2
fi

if [[ ! -d "${mount_point}" ]]; then
	echo "Mount point not found: ${mount_point}" >&2
	exit 1
fi

echo "Unmounting: ${mount_point}" >&2

if [[ "$OSTYPE" == "darwin"* ]]; then
	if umount "${mount_point}" 2>/dev/null; then
		echo "✓ Unmounted ${mount_point}" >&2
		exit 0
	fi
	if command -v diskutil >/dev/null 2>&1; then
		diskutil unmount force "${mount_point}" >/dev/null
		echo "✓ Unmounted ${mount_point}" >&2
		exit 0
	fi
	echo "ERROR: Failed to unmount ${mount_point}" >&2
	exit 1
else
	if command -v fusermount >/dev/null 2>&1; then
		fusermount -u "${mount_point}"
		echo "✓ Unmounted ${mount_point}" >&2
		exit 0
	fi
	umount "${mount_point}"
	echo "✓ Unmounted ${mount_point}" >&2
fi
