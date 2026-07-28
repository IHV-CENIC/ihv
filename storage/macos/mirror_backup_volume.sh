#!/usr/bin/env bash
# Mirror IHV's source NVMe onto the Studio external backup volume.
#
# This command is intentionally specific to the IHV backup topology.  It mirrors every
# user-managed item at the source-volume root, including IHV, IHV-UPLOAD, i360studio, and the
# pre-upload reconcile state. macOS volume-index/trash directories, transient Finder metadata,
# local sync databases, and explicitly named recovery quarantines are excluded because they are
# per-volume state rather than payload.
#
# Usage:
#   storage/macos/mirror_backup_volume.sh              # no-write fast-check plan
#   APPLY=1 storage/macos/mirror_backup_volume.sh      # make external match the source
#   FULL_CHECKSUM=1 storage/macos/mirror_backup_volume.sh  # no-write content rehash plan
#   APPLY=1 PRUNE_ONLY=1 storage/macos/mirror_backup_volume.sh  # resume only Phase 2 after Phase 1 succeeded
#
# The source is authoritative. An apply first uses rsync's fast size-and-mtime check to populate
# every source item without deleting anything. Only after that phase succeeds does it run the
# exact-mirror prune for every path in scope. Excluded per-volume macOS metadata remains on each
# volume; deleting it can fail even when all backup data matches. This prevents a transient
# source-side failure from turning a partial copy into an incomplete external backup. Set
# FULL_CHECKSUM=1 only when there is time for a full content rehash; the normal recovery path
# avoids rereading a multi-terabyte transfer that rsync has already copied. No deleted-file
# backup is written to the internal disk: that would defeat an exact mirror and could exhaust
# the boot volume.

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
    -a
    --itemize-changes
    --stats
    --exclude='.DS_Store'
    --exclude='._*'
    --exclude='**/._*'
    --exclude='.ArchiveServiceTemp*'
    --exclude='.sync_*.db*'
    --exclude='**/.sync_*.db*'
    --exclude='IHV-UPLOAD/research papers/_datasets/grape-leaf-disease-augmented-dataset/.git/lfs/incomplete/***'
    --exclude='IHV-UPLOAD/research papers/_datasets/grape-leaf-disease-augmented-dataset/.git/lfs/tmp/***'
    --exclude='IHV-UPLOAD/research papers/_datasets/grape-leaf-disease-augmented-dataset/.git/objects/info/***'
    --exclude='IHV-UPLOAD/research papers/_datasets/grape-leaf-disease-augmented-dataset/.git/refs/tags/***'
    --exclude='/.DocumentRevisions-V100/***'
    --exclude='/.Spotlight-V100/***'
    --exclude='/.TemporaryItems/***'
    # A same-volume recovery quarantine must never be traversed or pruned as source content.
    --exclude='/.backup-quarantine-*'
    --exclude='/.backup-quarantine-*/***'
    # Exclude the protected directory itself as well as its children.  openrsync can still try
    # to inspect the root during a delete pass when only the /*** contents pattern is present.
    --exclude='/.Trashes'
    --exclude='/.Trashes/***'
    --exclude='/.fseventsd/***'
)

if [[ "${FULL_CHECKSUM:-0}" == "1" ]]; then
    rsync_args+=(--checksum)
    echo "[FULL CHECKSUM] Rehashing source and destination content before deciding changes." >&2
else
    # macOS openrsync's -E/copyfile path creates AppleDouble sidecars for long names and can
    # abort an otherwise-complete data copy. The explicit ._* filters plus archive mode retain
    # user data while omitting that per-filesystem metadata.
    echo "[FAST CHECK] Comparing names, sizes, and mtimes; set FULL_CHECKSUM=1 for a full rehash." >&2
fi

if [[ "${PRUNE_ONLY:-0}" == "1" ]]; then
    [[ "${APPLY:-0}" == "1" ]] || die "PRUNE_ONLY=1 requires APPLY=1 after a successful Phase 1"
    echo "[APPLY] Phase 2/2 only: fast-check and prune in-scope items absent from ${SOURCE_VOLUME}." >&2
    exec rsync "${rsync_args[@]}" --delete --delete-delay \
        "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
fi

if [[ "${APPLY:-0}" != "1" ]]; then
    rsync_args+=(--delete --delete-delay --dry-run)
    echo "[DRY RUN] Set APPLY=1 to populate and then exactly mirror ${DESTINATION_VOLUME}." >&2
    echo "Source:      ${SOURCE_VOLUME}/" >&2
    echo "Destination: ${DESTINATION_VOLUME}/" >&2
    exec rsync "${rsync_args[@]}" "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
else
    echo "[APPLY] Phase 1/2: populate and fast-check ${DESTINATION_VOLUME}; no deletion occurs in this phase." >&2
fi

echo "Source:      ${SOURCE_VOLUME}/" >&2
echo "Destination: ${DESTINATION_VOLUME}/" >&2
rsync --partial "${rsync_args[@]}" "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"

echo "[APPLY] Phase 2/2: fast-check and prune in-scope items absent from ${SOURCE_VOLUME}." >&2
exec rsync "${rsync_args[@]}" --delete --delete-delay \
    "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
