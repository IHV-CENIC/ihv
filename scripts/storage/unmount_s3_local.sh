#!/usr/bin/env bash
set -euo pipefail

# Unmount a local S3 mount created by `mount_s3_local.sh`.
# This handles both rclone and s3fs mounts.
#
# Usage:
#   ./splat/scripts/storage/unmount_s3_local.sh [mount-point]
#
# If mount-point is not specified, uses default: `~/mnt/ihv-cenic`.
# On macOS, `umount` is preferred and `diskutil` is a fallback.
# On Linux, `fusermount3`/`fusermount` are preferred for FUSE mounts.

mount_point="${1:-${HOME}/mnt/ihv-cenic}"

if [[ ! -d "${mount_point}" ]]; then
	echo "Mount point not found: ${mount_point}" >&2
	exit 1
fi

echo "Unmounting: ${mount_point}"

if [[ "$OSTYPE" == "darwin"* ]]; then
	if umount "${mount_point}" 2>/dev/null; then
		echo "[OK] Successfully unmounted ${mount_point}"
		exit 0
	fi
	if command -v diskutil >/dev/null 2>&1; then
		diskutil unmount force "${mount_point}" >/dev/null
		echo "[OK] Successfully unmounted ${mount_point}"
		exit 0
	fi
	echo "ERROR: Failed to unmount ${mount_point}" >&2
	exit 1
else
	if command -v fusermount3 >/dev/null 2>&1; then
		if fusermount3 -u "${mount_point}"; then
			echo "[OK] Successfully unmounted ${mount_point}"
			exit 0
		fi
	fi
	if command -v fusermount >/dev/null 2>&1; then
		if fusermount -u "${mount_point}"; then
			echo "[OK] Successfully unmounted ${mount_point}"
			exit 0
		fi
	fi
	if umount "${mount_point}"; then
		echo "[OK] Successfully unmounted ${mount_point}"
		exit 0
	fi
	echo "ERROR: Failed to unmount ${mount_point}" >&2
	exit 1
fi
