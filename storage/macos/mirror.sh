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
# The helper never deletes a file in DEST, so one copy of a capture cannot remove another. It
# keeps each overwritten file under ~/.rsync-backups.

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

# Backup location for overwritten files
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