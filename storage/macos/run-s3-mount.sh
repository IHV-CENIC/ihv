#!/usr/bin/env bash
# Mount s3://ihv-s3 at /Volumes/ihv-s3 (r/w) via rclone.
#
# Called by the com.ihv.s3-mount LaunchAgent.  Credentials and mount
# configuration are sourced from ~/.config/ihv/upload.env.
#
# Env vars read from ~/.config/ihv/upload.env (all optional with sensible defaults):
#   AWS_ACCESS_KEY_ID        — S3 access key (required for auth)
#   AWS_SECRET_ACCESS_KEY    — S3 secret key (required for auth)
#   S3_BUCKET                — bucket name (default: ihv-s3)
#   S3_ENDPOINT_URL          — Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   IHV_MOUNT_POINT          — local mount directory (default: /Volumes/<S3_BUCKET>)
#
# Prerequisites: macFUSE (https://osxfuse.github.io) and rclone (brew install rclone).

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
fi

S3_BUCKET="${S3_BUCKET:-ihv-s3}"
S3_ENDPOINT_URL="${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
MOUNT_POINT="${IHV_MOUNT_POINT:-/Volumes/${S3_BUCKET}}"
USER_NAME="$(id -un)"
GROUP_NAME="$(id -gn)"

if ! command -v rclone >/dev/null 2>&1; then
    echo "rclone not found. Install with: brew install rclone" >&2
    exit 1
fi

# Create mount point directory if absent.
if [[ ! -d "${MOUNT_POINT}" ]]; then
    if mkdir -p "${MOUNT_POINT}" 2>/dev/null; then
        :
    elif [[ "${MOUNT_POINT}" == /Volumes/* ]]; then
        echo "Mount point ${MOUNT_POINT} is missing and launchd cannot create it under /Volumes without prior provisioning." >&2
        echo "Run storage/macos/install.sh again or create it once with:" >&2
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
# underlying APFS volume — wrong for FUSE cleanup.  Use 'umount -f' directly.
if mount | grep -qF " ${MOUNT_POINT} "; then
    echo "Unmounting stale mount at ${MOUNT_POINT}" >&2
    if ! umount -f "${MOUNT_POINT}" 2>/dev/null; then
        sudo umount -f "${MOUNT_POINT}" 2>/dev/null || true
    fi
    sleep 2
fi

echo "Mounting s3://${S3_BUCKET} → ${MOUNT_POINT}" >&2

# Pass S3 backend config via env vars to avoid the ':' in the endpoint URL
# being misinterpreted as a path delimiter in the rclone connection string.
export RCLONE_S3_PROVIDER="Ceph"
export RCLONE_S3_ENV_AUTH="true"
export RCLONE_S3_ENDPOINT="${S3_ENDPOINT_URL}"

exec rclone mount \
    ":s3:${S3_BUCKET}" \
    "${MOUNT_POINT}" \
    --volname "${S3_BUCKET}" \
    --vfs-cache-mode writes \
    --vfs-cache-max-size 2G \
    --vfs-write-back 5s \
    --dir-cache-time 5m \
    --no-checksum \
    --log-level INFO
