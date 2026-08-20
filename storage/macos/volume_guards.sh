#!/usr/bin/env bash
# Identity guards for the macOS backup volumes.
#
# This file is sourced by mirror_backup_volume.sh and run-ihv-upload-bisync.sh. Both run
# destructive whole-tree operations against removable disks, so they must agree on exactly what
# counts as the right volume. Keeping one copy of the check prevents the two callers from
# drifting into different definitions of a verified volume.

die() {
    echo "ERROR: $*" >&2
    exit 2
}

# verify_volume exits when a path is not the mounted volume the caller expects.
# Args:
#   $1: absolute /Volumes path that must already be mounted
#   $2: diskutil volume name that path must report
# Exits:
#   2: the path is not mounted, diskutil is unavailable, or the volume name does not match.
verify_volume() {
    local volume_path="$1"
    local expected_name="$2"
    local volume_name

    [[ -d "${volume_path}" ]] || die "Volume is not mounted: ${volume_path}"
    command -v diskutil >/dev/null 2>&1 || die "diskutil is required on macOS"
    volume_name="$(diskutil info "${volume_path}" 2>/dev/null | awk -F: '/Volume Name:/ { sub(/^[[:space:]]+/, "", $2); print $2; exit }')"
    [[ "${volume_name}" == "${expected_name}" ]] || \
        die "Unexpected volume at ${volume_path}: expected ${expected_name}, found ${volume_name:-none}"
}
