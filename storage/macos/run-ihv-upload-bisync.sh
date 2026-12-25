#!/usr/bin/env bash
# Keep the two local IHV-UPLOAD working copies synchronized on the backup Mac.
#
# External storage is Path1 and wins only when both copies change the same non-identical file
# between runs. rclone leaves the losing conflict copy with a distinctive suffix; this wrapper
# immediately moves those copies from either volume into the external quarantine tree.
#
# bisync never destroys a file. When a delete or a replacement on one volume reaches the other
# volume, rclone moves the old file into IHV-UPLOAD-HOLD/bisync/<run_stamp>/ on that volume.
# The hold sits beside IHV-UPLOAD, outside both synced trees, so bisync never lists it.
#
# A file that is missing on one volume is not by itself a reason to hide the other copy. After
# each run, storage.scripts.removals.bisync_hold_guard reads the two holds of the run. It keeps
# a held file that bisync replaced, that the removal ledger names, or that a recent pre-upload
# reconcile moved. It moves each other held file back into its tree, so the next run copies it
# to the other volume again. Its state file tells the watchdog the bisync status and each
# restore.
#
# Usage:
#   storage/macos/run-ihv-upload-bisync.sh
#   INITIALIZE=1 storage/macos/run-ihv-upload-bisync.sh
#
# The one-time INITIALIZE=1 operation first makes the NVMe IHV-UPLOAD tree match the external
# staging tree, preserving displaced NVMe files under the external quarantine, then creates the
# rclone bisync baseline. Do not use it for normal scheduled runs: it is intentionally a
# one-way external-to-NVMe bootstrap.

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
local_lock_module_path="${here}/storage/scripts/locks/local_operation_lock.py"
if [[ -f "${local_lock_module_path}" ]]; then
    payload_root="${here}"
else
    local_lock_module_path="${here}/../scripts/locks/local_operation_lock.py"
    payload_root="$(cd "${here}/../.." && pwd)"
fi
export PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"
command -v python3 >/dev/null 2>&1 || {
    echo "python3 is required for local operation coordination" >&2
    exit 1
}
if [[ ! -f "${local_lock_module_path}" ]]; then
    echo "local operation lock module not found: ${local_lock_module_path}" >&2
    exit 1
fi
if [[ "${IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD:-0}" != "1" ]]; then
    exec python3 -m storage.scripts.locks.local_operation_lock \
        --lock-file "${IHV_LOCAL_MEDIA_OPERATION_LOCK_FILE:-${HOME}/Library/Application Support/IHV/media-tree-operation.lock}" \
        --operation "ihv-upload-bisync" \
        --wait-seconds "${IHV_LOCAL_MEDIA_OPERATION_LOCK_WAIT_SECONDS:-43200}" \
        --poll-seconds "${IHV_LOCAL_MEDIA_OPERATION_LOCK_POLL_SECONDS:-15}" \
        -- "$0" "$@"
fi

readonly EXTERNAL_VOLUME="/Volumes/ihv-studio-ext"
readonly NVME_VOLUME="/Volumes/ihv-cenic-nvme"
readonly EXTERNAL_UPLOAD="${EXTERNAL_VOLUME}/IHV-UPLOAD"
readonly NVME_UPLOAD="${NVME_VOLUME}/IHV-UPLOAD"
readonly EXTERNAL_VOLUME_NAME="ihv-studio-ext"
readonly NVME_VOLUME_NAME="ihv-cenic-nvme"
readonly STATE_ROOT="${EXTERNAL_VOLUME}/.ihv-upload-bisync-state"
readonly QUARANTINE_ROOT="${EXTERNAL_VOLUME}/IHV-UPLOAD-BISYNC-QUARANTINE"
readonly EXTERNAL_HOLD_ROOT="${EXTERNAL_VOLUME}/IHV-UPLOAD-HOLD/bisync"
readonly NVME_HOLD_ROOT="${NVME_VOLUME}/IHV-UPLOAD-HOLD/bisync"
readonly INITIALIZED_MARKER="${STATE_ROOT}/initialized"
readonly CONFLICT_MARKER=".ihv-conflict"
readonly FILE_SETTLE_AGE="${IHV_UPLOAD_BISYNC_MIN_AGE:-30m}"
readonly CHECK_SYNC="${IHV_UPLOAD_BISYNC_CHECK_SYNC:-false}"
readonly REMOVAL_LEDGER="${EXTERNAL_VOLUME}/.ihv-removal-ledger/removals.jsonl"
readonly RECONCILE_REPORTS="${EXTERNAL_VOLUME}/.ihv-preupload-reconcile/reports"
readonly BISYNC_STATE_FILE="${IHV_UPLOAD_BISYNC_STATE_FILE:-${HOME}/Library/Application Support/IHV/upload-bisync-state.json}"

macos_volume_guards_dir="${here}"
# shellcheck source=./volume_guards.sh
source "${macos_volume_guards_dir}/volume_guards.sh"

rclone_path_exists() {
    rclone lsjson "$1" --stat >/dev/null 2>&1
}

quarantine_conflicts() {
    local source_root="$1"
    local source_name="$2"
    local marker="$3"
    local relative_path
    local target_path

    # launchd's removable-volume grant belongs to rclone, not to generic tools such as find,
    # mkdir, or mv. Keep every scheduled scan and move behind that approved executable. CSV
    # quoting preserves newlines and other unusual filename characters before Python emits a
    # NUL-delimited stream for Bash.
    rclone lsf "${source_root}" \
        --recursive \
        --files-only \
        --links \
        --include "*${marker}*" \
        --format p \
        --csv |
        python3 -c '
import csv
import os
import sys

for row in csv.reader(sys.stdin):
    if row:
        sys.stdout.buffer.write(os.fsencode(row[0]) + b"\0")
' |
    while IFS= read -r -d '' relative_path; do
        target_path="${QUARANTINE_ROOT}/${run_stamp}/${source_name}/${relative_path}"
        rclone moveto "${source_root}/${relative_path}" "${target_path}" --immutable --links
        echo "Quarantined ${source_name} conflict: ${relative_path}" >&2
    done
}

verify_volume "${EXTERNAL_VOLUME}" "${EXTERNAL_VOLUME_NAME}"
verify_volume "${NVME_VOLUME}" "${NVME_VOLUME_NAME}"
[[ -d "${EXTERNAL_UPLOAD}" ]] || die "External upload root is missing: ${EXTERNAL_UPLOAD}"
[[ -d "${NVME_UPLOAD}" ]] || die "NVMe upload root is missing: ${NVME_UPLOAD}"
rclone_bin="$(command -v rclone)" || die "rclone is required for IHV-UPLOAD bisync"
[[ -r "${rclone_bin}" ]] || \
    die "rclone must be readable for macOS privacy attribution: sudo chmod 0755 ${rclone_bin}"
command -v python3 >/dev/null 2>&1 || die "python3 is required for conflict quarantine parsing"

# macOS removable-volume approval is executable-scoped under launchd. Create and inspect
# external support paths through the approved rclone binary instead of generic shell tools.
rclone mkdir "${STATE_ROOT}"
rclone mkdir "${QUARANTINE_ROOT}"
# rclone makes the dated folder under each hold root only when it holds a file.
rclone mkdir "${EXTERNAL_HOLD_ROOT}"
rclone mkdir "${NVME_HOLD_ROOT}"
run_stamp="$(date -u +%Y%m%dT%H%M%SZ)"
run_started="${SECONDS}"
guard_status=0
echo "IHV-UPLOAD bisync started at ${run_stamp}." >&2

filters=(
    # Preserve app-bundle links as links on both local volumes, without following targets.
    --links
    --min-age "${FILE_SETTLE_AGE}"
    --exclude '.DS_Store'
    --exclude '**/.DS_Store'
    --exclude '._*'
    --exclude '**/._*'
    --exclude '.ArchiveServiceTemp*'
    --exclude '.sync_*.db*'
    --exclude '**/.sync_*.db*'
    --exclude '*-chunking-*-*-*'
    --exclude '**/*-chunking-*-*-*'
)

bisync_args=(
    --workdir "${STATE_ROOT}"
    --compare "size,modtime"
    # bisync reads --max-delete as a percent of the files of each side, not a count. With
    # about 508,000 files, 1 is about 5,000 deletes. A nightly reconcile moves at most tens.
    --max-delete "${IHV_UPLOAD_BISYNC_MAX_DELETE:-1}"
    --max-lock 2h
    # A run that holds the media-tree lock for long leaves its progress in the log.
    --stats 10m
    --stats-one-line
    --stats-log-level NOTICE
    --resilient
    --recover
    # The built-in final history comparison is optional and pathological at this tree's scale.
    # Operators can request it explicitly; normal runs retain all pre-transfer safety checks.
    --check-sync="${CHECK_SYNC}"
    --conflict-resolve path1
    --conflict-loser num
    --conflict-suffix "ihv-conflict"
    # Move each file that a delete or a replacement displaces into a hold on its own volume.
    --backup-dir1 "${EXTERNAL_HOLD_ROOT}/${run_stamp}"
    --backup-dir2 "${NVME_HOLD_ROOT}/${run_stamp}"
    "${filters[@]}"
)

if [[ "${INITIALIZE:-0}" == "1" ]]; then
    bootstrap_backup="${NVME_VOLUME}/.ihv-upload-bisync-bootstrap/${run_stamp}"
    echo "[INITIALIZE] External staging copy is authoritative for the one-time NVMe baseline." >&2
    echo "[INITIALIZE] Displaced NVMe files are first backed up, then moved to ${QUARANTINE_ROOT}." >&2
    rclone sync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" \
        --backup-dir "${bootstrap_backup}" \
        --suffix ".nvme-before-external-${run_stamp}" \
        "${filters[@]}"
    if rclone_path_exists "${bootstrap_backup}"; then
        bootstrap_quarantine="${QUARANTINE_ROOT}/${run_stamp}/nvme-before-initialize"
        rclone move "${bootstrap_backup}" "${bootstrap_quarantine}" --delete-empty-src-dirs --links
        echo "Quarantined displaced NVMe files: ${bootstrap_quarantine}" >&2
    fi
    rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}" \
        --resync --resync-mode path1
    rclone touch "${INITIALIZED_MARKER}"
else
    rclone_path_exists "${INITIALIZED_MARKER}" || \
        die "Bisync is not initialized; run INITIALIZE=1 after reviewing the external staging copy"
    # Match identical content at old and new paths so normal runs can propagate moves with a
    # local filesystem rename instead of deleting and recopying the file. rclone evaluates
    # --max-delete before rename matching, so the mass-deletion safety brake remains effective.
    bisync_status=0
    rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}" \
        --track-renames || bisync_status=$?
    # The guard runs after a failed run too, because a failed run can hold files.
    python3 -m storage.scripts.removals.bisync_hold_guard \
        --run-stamp "${run_stamp}" \
        --external-tree "${EXTERNAL_UPLOAD}" \
        --external-hold "${EXTERNAL_HOLD_ROOT}/${run_stamp}" \
        --nvme-tree "${NVME_UPLOAD}" \
        --nvme-hold "${NVME_HOLD_ROOT}/${run_stamp}" \
        --ledger "${REMOVAL_LEDGER}" \
        --reports-root "${RECONCILE_REPORTS}" \
        --bisync-status "${bisync_status}" \
        --state-file "${BISYNC_STATE_FILE}" \
        --rclone "${rclone_bin}" || guard_status=$?
    if (( bisync_status != 0 )); then
        echo "IHV-UPLOAD bisync failed with status ${bisync_status}." >&2
        exit "${bisync_status}"
    fi
fi

quarantine_conflicts "${EXTERNAL_UPLOAD}" "external" "${CONFLICT_MARKER}"
quarantine_conflicts "${NVME_UPLOAD}" "nvme" "${CONFLICT_MARKER}"
echo "IHV-UPLOAD bisync completed at $(date -u +%Y%m%dT%H%M%SZ)," \
    "$((SECONDS - run_started)) s after its start at ${run_stamp}." >&2
# 1: the guard moved a held file back. 2: the guard could not finish.
exit "${guard_status}"
