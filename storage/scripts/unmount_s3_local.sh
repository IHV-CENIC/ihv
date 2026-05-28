#!/usr/bin/env bash
set -euo pipefail

# Unmount a local S3 mount created by `mount_s3_local.sh`.
# This handles both rclone and s3fs mounts.
#
# Usage:
#   ./storage/scripts/unmount_s3_local.sh [mount-point]
#
# If mount-point is not specified, uses `/Volumes/<S3_BUCKET>` on macOS and
# `~/mnt/<S3_BUCKET>` on Linux.
# On macOS, `umount` is preferred and `diskutil` is a fallback.
# On Linux, `fusermount3`/`fusermount` are preferred for FUSE mounts.
# The helper treats a missing mount directory as already cleaned up so repeated teardown steps can
# stay idempotent in installers and recovery scripts.

default_mount_point="${HOME}/mnt/${S3_BUCKET:-ihv-s3}"
if [[ "$OSTYPE" == "darwin"* ]]; then
	default_mount_point="/Volumes/${S3_BUCKET:-ihv-s3}"
fi

mount_point="${1:-${MOUNT_POINT:-${default_mount_point}}}"


# If the mount point does not exist, treat as already unmounted and exit 0
if [[ ! -d "${mount_point}" ]]; then
	echo "Mount point not found (already unmounted): ${mount_point}"
	exit 0
fi

echo "Unmounting: ${mount_point}"

if [[ "$OSTYPE" == "darwin"* ]]; then
	# Prefer plain umount first; diskutil is only a fallback for stubborn macOS mount state.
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
	# FUSE-aware helpers give cleaner Linux unmount behavior than a raw umount when the mount was
	# created by rclone or s3fs.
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
