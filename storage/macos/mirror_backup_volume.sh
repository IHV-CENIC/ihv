#!/usr/bin/env bash
# Copy new and changed content from IHV's NVMe onto the Studio external archive volume.
#
# The external spinning drive is the physical archive of every capture. The NVMe holds a smaller,
# recent subset. So this command only adds to the archive: it never deletes a file there. It
# copies every user-managed item at the NVMe root, including IHV, IHV-UPLOAD, i360studio, and the
# pre-upload reconcile state. macOS volume-index/trash directories, transient Finder metadata,
# local sync databases, and explicitly named recovery quarantines are excluded because they are
# per-volume state rather than payload.
#
# Usage:
#   storage/macos/mirror_backup_volume.sh                  # no-write fast-check plan
#   APPLY=1 storage/macos/mirror_backup_volume.sh          # copy new and changed files
#   FULL_CHECKSUM=1 storage/macos/mirror_backup_volume.sh  # no-write content rehash plan
#
# rsync's fast size-and-mtime check selects the files to copy. Set FULL_CHECKSUM=1 only when
# there is time for a full content rehash. When an NVMe file replaces a different archive file,
# rsync first moves the archive copy to IHV-ARCHIVE-HOLD/mirror/<UTC stamp>/ on the archive
# volume, so a replacement never destroys the earlier archive copy. Nothing is written to the
# internal disk. Files that exist only on the archive stay in place.

set -euo pipefail

readonly SOURCE_VOLUME="/Volumes/ihv-cenic-nvme"
readonly DESTINATION_VOLUME="/Volumes/ihv-studio-ext"
readonly SOURCE_VOLUME_NAME="ihv-cenic-nvme"
readonly DESTINATION_VOLUME_NAME="ihv-studio-ext"

macos_volume_guards_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./volume_guards.sh
source "${macos_volume_guards_dir}/volume_guards.sh"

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
    # Exclude the protected directory itself as well as its children, so openrsync never
    # inspects the root of it.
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

hold_stamp="$(date -u +%Y%m%dT%H%M%SZ)"
readonly HOLD_DIR="${DESTINATION_VOLUME}/IHV-ARCHIVE-HOLD/mirror/${hold_stamp}"
# An archive file that a different NVMe file would replace moves to the hold first.
rsync_args+=(--backup "--backup-dir=${HOLD_DIR}")

echo "Source:      ${SOURCE_VOLUME}/" >&2
echo "Destination: ${DESTINATION_VOLUME}/" >&2
echo "Hold:        ${HOLD_DIR}/" >&2
if [[ "${APPLY:-0}" != "1" ]]; then
    echo "[DRY RUN] Set APPLY=1 to copy new and changed files. No file is deleted." >&2
    exec rsync "${rsync_args[@]}" --dry-run "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
fi
echo "[APPLY] Copying new and changed files. No file is deleted." >&2
exec rsync --partial "${rsync_args[@]}" "${SOURCE_VOLUME}/" "${DESTINATION_VOLUME}/"
