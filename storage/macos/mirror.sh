#!/usr/bin/env bash

# mirror.sh
#
# Incrementally sync one directory into another using rsync.
#
# Default behavior:
# - NO deletion
# - checksum-based comparison
# - preserve overwritten files as backups
#
# Usage:
#   ./mirror.sh SOURCE DEST
#
# Example:
#   ./mirror.sh ~/Documents/project ~/Backup/project
#
# Dry run:
#   DRY_RUN=1 ./mirror.sh ~/Documents/project ~/Backup/project
#
# Optional exact mirror mode:
#   DELETE=1 ./mirror.sh ~/Documents/project ~/Backup/project
#
# This helper is intentionally conservative by default: it preserves overwritten files under
# ~/.rsync-backups and avoids deletions unless DELETE=1 is set explicitly.

set -euo pipefail

SOURCE="${1:-}"
DEST="${2:-}"

if [[ -z "$SOURCE" || -z "$DEST" ]]; then
  echo "Usage: $0 SOURCE DEST"
  exit 1
fi

# Expand ~
SOURCE="$(eval echo "$SOURCE")"
DEST="$(eval echo "$DEST")"

# Normalize trailing slashes
# source/ means "copy contents"
SOURCE="${SOURCE%/}/"
DEST="${DEST%/}/"

# Backup location for overwritten/deleted files
BACKUP_DIR="$HOME/.rsync-backups"

mkdir -p "$BACKUP_DIR"

RSYNC_FLAGS=(
  -a                    # archive mode
  -v                    # verbose
  -h                    # human-readable
  -c                    # compare via checksum instead of trusting mtimes/sizes alone
  --backup              # preserve overwritten files
  --backup-dir="$BACKUP_DIR"
  --stats
  --itemize-changes
)

# Optional exact mirror mode
if [[ "${DELETE:-0}" == "1" ]]; then
	# delete-delay removes files only after the transfer succeeds, which is safer than deleting at
	# the start of the run when this helper is used for manual storage maintenance.
  RSYNC_FLAGS+=(--delete-delay)
  echo "[DELETE MODE ENABLED]"
fi

# Optional dry-run mode
if [[ "${DRY_RUN:-0}" == "1" ]]; then
  RSYNC_FLAGS+=(--dry-run)
  echo "[DRY RUN]"
fi

echo "Syncing:"
echo "  FROM: $SOURCE"
echo "  TO:   $DEST"
echo "  BACKUPS: $BACKUP_DIR"
echo

rsync "${RSYNC_FLAGS[@]}" "$SOURCE" "$DEST"