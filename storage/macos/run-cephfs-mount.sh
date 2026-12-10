#!/usr/bin/env bash
# Mount the CephFS WebDAV endpoint at ~/mnt/ihv-cephfs via rclone.
#
# Called by the com.ihv.cephfs-mount LaunchAgent.  Credentials and the WebDAV
# URL are sourced from ~/.config/ihv/upload.env.
# Like the S3 mount wrapper, this keeps the rclone remote ephemeral so the LaunchAgent always
# reads the current per-user env file instead of depending on a long-lived rclone.conf entry.
#
# Usage:
#   launchctl stop com.ihv.cephfs-mount
#   launchctl start com.ihv.cephfs-mount
#
# Exit codes:
#   1: rclone is missing, required WebDAV credentials are unset, or the mount command fails.
#
# Env vars read from ~/.config/ihv/upload.env:
#   WEBDAV_URL    - full HTTPS base URL of the WebDAV server
#                   (default: https://cephfs-ihv-cenic.nrp-nautilus.io)
#   WEBDAV_USER   - HTTP Basic auth username (required)
#   WEBDAV_PASS   - HTTP Basic auth password, plain-text (required)
#                   rclone obscures it at runtime; never stored in rclone.conf
#   CEPHFS_MOUNT_POINT - local mount directory (default: ~/mnt/ihv-cephfs)
#
# Prerequisites: macFUSE (https://osxfuse.github.io) and rclone (brew install rclone).

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
	# LaunchAgents source this wrapper directly, so the per-user env file is the single source of
	# truth for WebDAV credentials and mount overrides.
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
fi

WEBDAV_URL="${WEBDAV_URL:-https://cephfs-ihv-cenic.nrp-nautilus.io}"
WEBDAV_USER="${WEBDAV_USER:-}"
WEBDAV_PASS="${WEBDAV_PASS:-}"
MOUNT_POINT="${CEPHFS_MOUNT_POINT:-${HOME}/mnt/ihv-cephfs}"

if ! command -v rclone >/dev/null 2>&1; then
    echo "rclone not found. Install with: brew install rclone" >&2
    exit 1
fi

if [[ -z "${WEBDAV_USER}" || -z "${WEBDAV_PASS}" ]]; then
    echo "WEBDAV_USER and WEBDAV_PASS must be set in ${ENV_FILE}" >&2
    exit 1
fi

# Create mount point directory if absent.
mkdir -p "${MOUNT_POINT}"

# If a previous mount is lingering (e.g. after a crash), force-unmount it so
# the fresh rclone mount can take over.
#
# NOTE: On macOS, 'diskutil unmount force' resolves paths through FUSE mounts
# to the underlying APFS volume, which prevents it from unmounting zombie FUSE
# mounts.  Use 'umount -f' directly on the path, with sudo as the escalated retry for
# zombie mounts where the FUSE daemon has already died.  Never use
# 'launchctl kickstart -k' to restart this agent - use 'launchctl stop' first
# to let rclone exit cleanly, then 'launchctl start'.
# Read the whole mount table first. With pipefail, an early grep -q exit can fail mount.
if grep -qF " ${MOUNT_POINT} " <<<"$(mount)"; then
    echo "Unmounting stale mount at ${MOUNT_POINT}" >&2
    if ! umount -f "${MOUNT_POINT}" 2>/dev/null; then
        sudo umount -f "${MOUNT_POINT}" 2>/dev/null || true
    fi
    sleep 2
fi

echo "Mounting WebDAV ${WEBDAV_URL} → ${MOUNT_POINT}" >&2

# rclone's on-the-fly remote syntax for WebDAV requires an obscured password
# (plain-text passwords are rejected when the remote is specified inline).
export RCLONE_WEBDAV_URL="${WEBDAV_URL}"
export RCLONE_WEBDAV_VENDOR="other"
export RCLONE_WEBDAV_USER="${WEBDAV_USER}"
RCLONE_WEBDAV_PASS="$(rclone obscure "${WEBDAV_PASS}")"
export RCLONE_WEBDAV_PASS

# Replace the shell with rclone so launchd tracks the real mount process exit status directly.
exec rclone mount \
    ":webdav:" \
    "${MOUNT_POINT}" \
    --volname "ihv-cephfs" \
    --vfs-cache-mode writes \
    --vfs-cache-max-size 2G \
    --vfs-write-back 5s \
    --dir-cache-time 5m \
    --no-checksum \
    --log-level INFO
