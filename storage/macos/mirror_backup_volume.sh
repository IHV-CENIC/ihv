#!/usr/bin/env bash
# Mirror IHV's source NVMe onto the Studio external backup volume.
#
# This command is intentionally specific to the IHV backup topology.  It mirrors every
# user-managed item at the source-volume root, including IHV, IHV-UPLOAD, i360studio, and the
# pre-upload reconcile state. macOS volume-index/trash directories plus transient Finder metadata
# are excluded because they are per-volume state and may not be readable by the backup account.
#
# Usage:
#   storage/macos/mirror_backup_volume.sh              # no-write checksum plan
#   APPLY=1 storage/macos/mirror_backup_volume.sh      # make external match the source
#
# The source is authoritative. An apply uses --delete after copying changed files, so items that
# exist only on the external backup volume are removed. No deleted-file backup is written to the
# internal disk: that would defeat an exact mirror and could exhaust the boot volume.

set -euo pipefail

readonly SOURCE_VOLUME="/Volumes/ihv-cenic-nvme"
readonly DESTINATION_VOLUME="/Volumes/ihv-studio-ext"
readonly SOURCE_VOLUME_NAME="ihv-cenic-nvme"
readonly DESTINATION_VOLUME_NAME="ihv-studio-ext"

die() {
    echo "ERROR: $*" >&2
    exit 2
}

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

verify_volume "${SOURCE_VOLUME}" "${SOURCE_VOLUME_NAME}"
verify_volume "${DESTINATION_VOLUME}" "${DESTINATION_VOLUME_NAME}"
[[ "${SOURCE_VOLUME}" != "${DESTINATION_VOLUME}" ]] || die "Source and destination must differ"

rsync_args=(
    -aE
    --checksum
    --delete
    --delete-delay
    --itemize-changes
    --stats
    --exclude='.DS_Store'
    --exclude='._*'
    --exclude='/.DocumentRevisions-V100/***'
    --exclude='/.Spotlight-V100/***'
    --exclude='/.TemporaryItems/***'
    --exclude='/.Trashes/***'
    --exclude='/.fseventsd/***'
)

if [[ "${APPLY:-0}" != "1" ]]; then
    rsync_args+=(--dry-run)
    echo "[DRY RUN] Set APPLY=1 to update ${DESTINATION_VOLUME}." >&2
else
    echo "[APPLY] ${DESTINATION_VOLUME} will exactly mirror ${SOURCE_VOLUME}." >&2
fi

echo "Source:      ${SOURCE_VOLUME}/" >&2
echo "Destination: ${DESTINATION_VOLUME}/" >&2
exec rsync "${rsync_args[@]}" "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
