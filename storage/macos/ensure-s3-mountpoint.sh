#!/usr/bin/env bash
# Ensure the Finder-visible S3 mountpoint exists for the user LaunchAgent.
#
# Purpose: Create and re-own /Volumes/ihv-s3 before com.ihv.s3-mount starts.
# Usage: ensure-s3-mountpoint.sh <mount-point> <owner> <group>
# Inputs: The mount point must be a single direct child of /Volumes; owner and group should
# match the logged-in user that runs the rclone LaunchAgent.
# Side effects: Creates the mountpoint directory when absent and resets ownership/mode only when
# the path is not an active mount.
# Exit behavior: Exits 0 when the directory is ready or already mounted, 1 for unsafe existing
# paths, and 2 for invalid arguments or unsupported mountpoint paths.
# Notes: Installed as a root LaunchDaemon because user LaunchAgents cannot create paths under
# /Volumes after macOS removes stale mount directories during reboot, sleep, or volume cleanup.

set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./s3_mount_health.sh
# shellcheck disable=SC1091
source "${script_dir}/s3_mount_health.sh"

start_mount_agent() {
    local owner="$1"
    local uid service

    uid="$(id -u "${owner}")"
    service="gui/${uid}/com.ihv.s3-mount"
    echo "Starting S3 mount agent: ${service}" >&2
    launchctl kickstart -k "${service}"
}

prepare_mountpoint() {
    local mount_point="$1" owner="$2" group="$3"

    if [[ -e "${mount_point}" && ! -d "${mount_point}" ]]; then
        echo "Refusing to replace non-directory mountpoint path: ${mount_point}" >&2
        return 1
    fi

    mkdir -p "${mount_point}"
    # The user LaunchAgent owns the FUSE mount process, so hand the empty directory back to that
    # account before rclone attempts to mount into it.
    chown "${owner}:${group}" "${mount_point}"
    chmod 755 "${mount_point}"
}

recreate_unmounted_mountpoint() {
    local mount_point="$1" owner="$2" group="$3"

    if s3_mount_is_active "${mount_point}"; then
        echo "Refusing to recreate active mountpoint: ${mount_point}" >&2
        return 1
    fi

    if [[ -d "${mount_point}" ]]; then
        # Removing only the mountpoint directory is intentionally narrow. It clears macFUSE
        # Resource-busy leftovers without touching bucket contents; rmdir refuses non-empty paths.
        rmdir "${mount_point}" 2>/dev/null || true
    fi
    prepare_mountpoint "${mount_point}" "${owner}" "${group}"
}

# Recover a mount after the CLI has validated its production path.
recover_mountpoint() {
    local mount_point="$1" owner="$2" group="$3"
    local uid service _attempt

    if s3_mount_is_active "${mount_point}"; then
        # A stale FUSE mount remains visible to `mount` after rclone loses its S3 connection. Probe
        # capacity before treating the mount as healthy so launchd can recover the user agent.
        if s3_mount_health_check "${mount_point}"; then
            # Do not chmod/chown a healthy FUSE mount; the mounted filesystem owns its root view.
            return 0
        fi

        echo "Detected unhealthy S3 mount at ${mount_point}: ${S3_MOUNT_HEALTH_REASON}" >&2
        uid="$(id -u "${owner}")"
        service="gui/${uid}/com.ihv.s3-mount"
        echo "Stopping stale S3 mount agent: ${service}" >&2
        launchctl stop "${service}" 2>/dev/null || true
        sleep 2
        if ! umount -f "${mount_point}"; then
            echo "ERROR: privileged forced unmount failed for ${mount_point}" >&2
            return 1
        fi

        # Do not race a new rclone process against an orphaned kernel mount. macFUSE can take a
        # moment to remove the entry even after umount returns successfully.
        for _attempt in 1 2 3 4 5; do
            if ! s3_mount_is_active "${mount_point}"; then
                break
            fi
            sleep 1
        done
        if s3_mount_is_active "${mount_point}"; then
            echo "ERROR: stale mount entry remains after privileged unmount: ${mount_point}" >&2
            return 1
        fi

        recreate_unmounted_mountpoint "${mount_point}" "${owner}" "${group}"
        start_mount_agent "${owner}"
        return 0
    fi

    recreate_unmounted_mountpoint "${mount_point}" "${owner}" "${group}"
    # rclone can exit cleanly when macOS tears down FUSE during sleep, logout, or a network
    # transition. `NetworkState` alone does not restart a cleanly exited LaunchAgent, so make the
    # root watchdog repair the no-mount state as well as stale listed mounts.
    start_mount_agent "${owner}"
}

main() {
    local mount_point="${1:-}" owner="${2:-}" group="${3:-}"

    if [[ -z "${mount_point}" || -z "${owner}" || -z "${group}" ]]; then
        echo "Usage: $0 <mount-point> <owner> <group>" >&2
        return 2
    fi

    case "${mount_point}" in
        # Manage exactly /Volumes/<name>; refusing /Volumes itself or nested paths avoids broad
        # ownership changes from a root LaunchDaemon.
        /Volumes/*/*|/Volumes|/Volumes/)
            echo "Refusing to manage non-standard S3 mountpoint: ${mount_point}" >&2
            return 2
            ;;
        /Volumes/*)
            ;;
        *)
            echo "Refusing to manage non-standard S3 mountpoint: ${mount_point}" >&2
            return 2
            ;;
    esac

    recover_mountpoint "${mount_point}" "${owner}" "${group}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
