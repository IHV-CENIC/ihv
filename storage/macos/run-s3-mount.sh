#!/usr/bin/env bash
# Mount the configured S3 bucket at /Volumes/ihv-s3 (r/w) via rclone.
#
# Called by the com.ihv.s3-mount LaunchAgent. Credentials and mount configuration are sourced
# from ~/.config/ihv/upload.env.
# This wrapper intentionally keeps the rclone remote ephemeral: the LaunchAgent reads current env
# values on each start instead of depending on a persistent rclone.conf entry.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
#
# Installer entrypoints:
#   storage/macos/install.sh --only-s3-mount --install-rclone
#
# Runtime layout: The installer places this LaunchAgent wrapper beside its required
# s3_mount_paths.sh helper under ~/Library/Scripts/ihv. For a manual checkout mount, use
# storage/scripts/s3_mount/mount_s3_local.sh instead.
#
# Exit codes:
#   1: rclone is missing, the mountpoint cannot be prepared, or the mount command fails.
#
# Env vars read from ~/.config/ihv/upload.env (all optional with sensible defaults):
#   AWS_ACCESS_KEY_ID        - S3 access key (required for auth)
#   AWS_SECRET_ACCESS_KEY    - S3 secret key (required for auth)
#   S3_BUCKET                - bucket name (default: ihv-s3)
#   S3_ENDPOINT_URL          - Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   IHV_MOUNT_POINT          - local mount directory (default: /Volumes/ihv-s3)
#   RCLONE_VFS_CACHE_MODE    - rclone VFS cache mode (default: full)
#   RCLONE_VFS_CACHE_MAX_SIZE - maximum local VFS cache size (default: 20G)
#
# Prerequisites: macFUSE (https://osxfuse.github.io) and rclone (brew install rclone).

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=s3_mount_paths.sh
source "${script_dir}/s3_mount_paths.sh"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
	# LaunchAgents source this wrapper directly, so the per-user env file is the single source of
	# truth for credentials and mount overrides.
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
fi

S3_BUCKET="${S3_BUCKET:-ihv-s3}"
S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
MOUNT_POINT="${IHV_MOUNT_POINT:-$(default_s3_mount_point "${S3_BUCKET}")}"
RCLONE_VFS_CACHE_MODE="${RCLONE_VFS_CACHE_MODE:-full}"
RCLONE_VFS_CACHE_MAX_SIZE="${RCLONE_VFS_CACHE_MAX_SIZE:-20G}"
RCLONE_VFS_DISK_SPACE_TOTAL_SIZE="${RCLONE_VFS_DISK_SPACE_TOTAL_SIZE:-1P}"
USER_NAME="$(id -un)"
GROUP_NAME="$(id -gn)"
MACOS_MOUNT_FLAGS=()
if [[ "${OSTYPE}" == darwin* ]]; then
    # Finder and macOS cp may try to preserve com.apple.* extended attributes on copied files.
    # Let macFUSE/rclone accept those writes so Finder/cp report success. Downstream sync and
    # ingestion paths explicitly ignore the resulting AppleDouble `._*` metadata sidecars.
    MACOS_MOUNT_FLAGS=(--noapplexattr=false --noappledouble=false)
fi

if ! command -v rclone >/dev/null 2>&1; then
    echo "rclone not found. Install with: brew install rclone" >&2
    exit 1
fi

# Create mount point directory if absent.
if [[ ! -d "${MOUNT_POINT}" ]]; then
    if mkdir -p "${MOUNT_POINT}" 2>/dev/null; then
        :
    elif [[ "${MOUNT_POINT}" == /Volumes/* ]]; then
		# launchd runs without elevated privileges, so a missing /Volumes mount point must be created
		# ahead of time by the installer or one manual sudo provisioning step.
        echo "Mount point ${MOUNT_POINT} is missing and launchd cannot create it under /Volumes without prior provisioning." >&2
        echo "Run storage/macos/install.sh --only-s3-mount --install-rclone again, or create it once with:" >&2
        echo "  sudo mkdir -p \"${MOUNT_POINT}\" && sudo chown \"${USER_NAME}:${GROUP_NAME}\" \"${MOUNT_POINT}\"" >&2
        exit 1
    else
        echo "Failed to create mount point: ${MOUNT_POINT}" >&2
        exit 1
    fi
fi

# If a previous mount is lingering (e.g. after a crash), force-unmount it so
# the fresh rclone mount can take over.
#
# NOTE: 'diskutil unmount force' resolves paths through FUSE mounts to the
# underlying APFS volume - wrong for FUSE cleanup.  Use 'umount -f' directly.
# mount_point_listed reads the whole mount table first. With pipefail, an early grep -q
# exit can fail mount.
mount_point_listed() {
    grep -qF " ${MOUNT_POINT} " <<<"$(mount)"
}

if mount_point_listed; then
    echo "Unmounting stale mount at ${MOUNT_POINT}" >&2
    if ! umount -f "${MOUNT_POINT}" 2>/dev/null; then
        sudo umount -f "${MOUNT_POINT}" 2>/dev/null || true
    fi
    sleep 2
    if mount_point_listed; then
        echo "ERROR: Stale mount is still present at ${MOUNT_POINT}; refusing to layer another rclone mount over it." >&2
        exit 1
    fi
fi

echo "Mounting s3://${S3_BUCKET} → ${MOUNT_POINT}" >&2

# Pass S3 backend config via env vars to avoid the ':' in the endpoint URL
# being misinterpreted as a path delimiter in the rclone connection string.
# This also avoids writing long-lived S3 credentials into a persisted rclone config file.
export RCLONE_S3_PROVIDER="Ceph"
export RCLONE_S3_ENV_AUTH="true"
export RCLONE_S3_ENDPOINT="${S3_ENDPOINT_URL}"

set +e
rclone mount \
    ":s3:${S3_BUCKET}" \
    "${MOUNT_POINT}" \
    --volname "${S3_BUCKET}" \
    --vfs-cache-mode "${RCLONE_VFS_CACHE_MODE}" \
    --vfs-cache-max-size "${RCLONE_VFS_CACHE_MAX_SIZE}" \
    --vfs-disk-space-total-size "${RCLONE_VFS_DISK_SPACE_TOTAL_SIZE}" \
    --vfs-write-back 5s \
    --dir-cache-time 5m \
    --no-checksum \
    "${MACOS_MOUNT_FLAGS[@]}" \
    --log-level INFO
status=$?
set -e

if mount_point_listed; then
    echo "Cleaning up mount entry after rclone exit at ${MOUNT_POINT}" >&2
    if ! umount -f "${MOUNT_POINT}" 2>/dev/null; then
        sudo umount -f "${MOUNT_POINT}" 2>/dev/null || true
    fi
fi

exit "${status}"
