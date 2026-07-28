#!/usr/bin/env bash
# Keep the two local IHV-UPLOAD working copies synchronized on the backup Mac.
#
# External storage is Path1 and wins only when both copies change the same non-identical file
# between runs. rclone leaves the losing conflict copy with a distinctive suffix; this wrapper
# immediately moves those copies from either volume into the external quarantine tree.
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

readonly EXTERNAL_VOLUME="/Volumes/ihv-studio-ext"
readonly NVME_VOLUME="/Volumes/ihv-cenic-nvme"
readonly EXTERNAL_UPLOAD="${EXTERNAL_VOLUME}/IHV-UPLOAD"
readonly NVME_UPLOAD="${NVME_VOLUME}/IHV-UPLOAD"
readonly EXTERNAL_VOLUME_NAME="ihv-studio-ext"
readonly NVME_VOLUME_NAME="ihv-cenic-nvme"
readonly STATE_ROOT="${EXTERNAL_VOLUME}/.ihv-upload-bisync-state"
readonly QUARANTINE_ROOT="${EXTERNAL_VOLUME}/IHV-UPLOAD-BISYNC-QUARANTINE"
readonly INITIALIZED_MARKER="${STATE_ROOT}/initialized"
readonly CONFLICT_MARKER=".ihv-conflict"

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

unique_destination() {
    local requested="$1"
    local candidate="${requested}"
    local index=1

    while [[ -e "${candidate}" ]]; do
        candidate="${requested}.duplicate-$(printf '%03d' "${index}")"
        ((index += 1))
    done
    printf '%s\n' "${candidate}"
}

quarantine_conflicts() {
    local source_root="$1"
    local source_name="$2"
    local marker="$3"
    local conflict_path
    local relative_path
    local target_path

    while IFS= read -r -d '' conflict_path; do
        relative_path="${conflict_path#"${source_root}/"}"
        target_path="${QUARANTINE_ROOT}/${run_stamp}/${source_name}/${relative_path}"
        target_path="$(unique_destination "${target_path}")"
        mkdir -p "$(dirname "${target_path}")"
        mv "${conflict_path}" "${target_path}"
        echo "Quarantined ${source_name} conflict: ${relative_path}" >&2
    done < <(find "${source_root}" -type f -name "*${marker}*" -print0)
}

verify_volume "${EXTERNAL_VOLUME}" "${EXTERNAL_VOLUME_NAME}"
verify_volume "${NVME_VOLUME}" "${NVME_VOLUME_NAME}"
[[ -d "${EXTERNAL_UPLOAD}" ]] || die "External upload root is missing: ${EXTERNAL_UPLOAD}"
[[ -d "${NVME_UPLOAD}" ]] || die "NVMe upload root is missing: ${NVME_UPLOAD}"
command -v rclone >/dev/null 2>&1 || die "rclone is required for IHV-UPLOAD bisync"

mkdir -p "${STATE_ROOT}" "${QUARANTINE_ROOT}"
run_stamp="$(date -u +%Y%m%dT%H%M%SZ)"

filters=(
    --exclude '.DS_Store'
    --exclude '**/.DS_Store'
    --exclude '._*'
    --exclude '**/._*'
    --exclude '.ArchiveServiceTemp*'
    --exclude '.sync_*.db*'
    --exclude '**/.sync_*.db*'
)

bisync_args=(
    --workdir "${STATE_ROOT}"
    --compare size,modtime
    --max-delete "${IHV_UPLOAD_BISYNC_MAX_DELETE:-10}"
    --max-lock 2h
    --resilient
    --recover
    --check-sync=true
    --conflict-resolve path1
    --conflict-loser num
    --conflict-suffix "ihv-conflict"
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
    if [[ -d "${bootstrap_backup}" ]] && find "${bootstrap_backup}" -mindepth 1 -print -quit | grep -q .; then
        bootstrap_quarantine="${QUARANTINE_ROOT}/${run_stamp}/nvme-before-initialize"
        mkdir -p "$(dirname "${bootstrap_quarantine}")"
        mv "${bootstrap_backup}" "${bootstrap_quarantine}"
        echo "Quarantined displaced NVMe files: ${bootstrap_quarantine}" >&2
    fi
    rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}" \
        --resync --resync-mode path1
    touch "${INITIALIZED_MARKER}"
else
    [[ -f "${INITIALIZED_MARKER}" ]] || \
        die "Bisync is not initialized; run INITIALIZE=1 after reviewing the external staging copy"
    rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}"
fi

quarantine_conflicts "${EXTERNAL_UPLOAD}" "external" "${CONFLICT_MARKER}"
quarantine_conflicts "${NVME_UPLOAD}" "nvme" "${CONFLICT_MARKER}"
echo "IHV-UPLOAD bisync completed at ${run_stamp}." >&2
