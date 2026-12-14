#!/usr/bin/env bash
set -euo pipefail

# Unmount a local S3 mount created by `mount_s3_local.sh`.
#
# Usage:
#   ./storage/scripts/s3_mount/unmount_s3_local.sh [mount-point]
#
# If mount-point is not specified, uses `/Volumes/ihv-s3` on macOS and `~/mnt/<S3_BUCKET>` on
# Linux.
# On macOS, `umount` is preferred and `diskutil` is the secondary recovery path.
# On Linux, `fusermount3`/`fusermount` are preferred for FUSE mounts.
# The helper treats a missing mount directory as already cleaned up so repeated teardown steps can
# stay idempotent in installers and recovery scripts.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=./s3_mount_paths.sh
source "${here}/s3_mount_paths.sh"

default_mount_point="$(default_s3_mount_point "${S3_BUCKET:-ihv-s3}")"
mount_point="${1:-${MOUNT_POINT:-${default_mount_point}}}"

# If the mount point does not exist, treat as already unmounted and exit 0
if [[ ! -d "${mount_point}" ]]; then
	echo "Mount point not found (already unmounted): ${mount_point}"
	exit 0
fi

echo "Unmounting: ${mount_point}"

if [[ "$OSTYPE" == "darwin"* ]]; then
	# Prefer plain umount first; diskutil is only the secondary recovery path for stubborn macOS mount state.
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
	# FUSE-aware helpers give cleaner Linux unmount behavior than a raw umount for mounts created by
	# the local S3 helper.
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
