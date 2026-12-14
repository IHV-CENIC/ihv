#!/usr/bin/env bash
set -euo pipefail

# Back up a local filesystem tree to IHV's primary S3 bucket.
#
# This is the local-machine side of the local → S3 → CephFS flow. By default it backs up the
# IHV-UPLOAD folder on the external "ihv-studio-ext" volume mounted at
# /Volumes/ihv-studio-ext to the historical IHV_UPLOAD/ prefix in the existing S3 bucket.
# Canonical sorted media lives below the sibling IHV/SORTED/BLOCKS tree. The IHV/SORTED parent is
# synced separately to S3 so newly organized media never returns to the operational intake tree.
#
# Required env vars:
#   S3_BUCKET              - target bucket (e.g. ihv-cenic)
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL        - override endpoint (recommended for laptop uploads;
#                            e.g. https://s3-west.nrp-nautilus.io)
#   LOCAL_DIR              - source directory (default: /Volumes/ihv-studio-ext/IHV-UPLOAD)
#   S3_PREFIX              - optional destination prefix inside the bucket
#                            (default: IHV_UPLOAD)
#   SORTED_LOCAL_DIR        - canonical sorted directory
#                            (default: /Volumes/ihv-studio-ext/IHV/SORTED)
#   SORTED_S3_PREFIX        - canonical sorted destination (default: IHV/SORTED)
#   DELETE_REMOVED         - set to 1 to version-delete S3 objects missing locally (default: 0);
#                            the command fails unless bucket versioning is enabled
#   UPLOAD_MODE            - copy (default) or audit (read-only full content comparison)
#   UPLOAD_AUDIT_REPORT_DIR - audit result directory (default: timestamped internal-disk logs)
#   UPLOAD_CHECKERS        - parallel metadata requests (default: 32)
#   UPLOAD_TRANSFERS       - concurrent file transfers (default: 8)
#   UPLOAD_PLAN_ONLY       - set to 1 to select changes without uploading
#   UPLOAD_METADATA_CACHE_DIR - internal-disk remote timestamp cache
#   UPLOAD_PYTHON          - Python interpreter with boto3 installed
#   DRY_RUN                - set to 1 to print the rclone command without executing it
#   EXPECTED_VOLUME_DEVICE - macOS disk identifier to verify when diskutil exists;
#                            optional - omit to skip the device check (disk identifiers
#                            can change between reconnects; volume name is the primary guard)
#   EXPECTED_VOLUME_NAME   - macOS volume name to verify when diskutil exists
#                            (default: ihv-studio-ext)
#   SKIP_VOLUME_CHECK      - set to 1 to skip diskutil device/name verification
#
# Example:
#   S3_BUCKET=ihv-cenic \
#   S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io \
#   ./storage/scripts/nightly_upload/upload_ihv_data.sh
#
# Ceph S3 note (Nautilus NRP):
#   The NRP Ceph cluster requires path-style addressing. Rclone's S3 backend performs multipart
#   uploads and server-side copies while retaining whole-file MD5 metadata when available.
#   See: https://nrp.ai/documentation/userdocs/storage/ceph-s3/

# AWS CLI verifies the bucket's live versioning state before any delete-enabled run. Rclone owns
# the transfers so content-identical path changes can use S3 server-side copies instead of sending
# the same bytes over the network again. Its S3 backend stores MD5 metadata for multipart uploads,
# making future hash-based move detection available for large objects too.

if ! command -v aws >/dev/null 2>&1; then
    echo "Missing 'aws' CLI. Install awscli v2 to proceed." >&2
    exit 2
fi
if ! command -v rclone >/dev/null 2>&1; then
    echo "Missing 'rclone'. Install rclone to proceed." >&2
    exit 2
fi

: "${S3_BUCKET:?S3_BUCKET is required}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID is required}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY is required}"

local_dir="${1:-${LOCAL_DIR:-/Volumes/ihv-studio-ext/IHV-UPLOAD}}"

if [[ ! -d "${local_dir}" ]]; then
    echo "Local directory not found: ${local_dir}" >&2
    exit 2
fi

# verify_expected_volume confirms that LOCAL_DIR resolves to the expected backup volume.
#
# The guard is intentionally macOS-specific and quietly skips itself when diskutil is not
# available because the primary deployment target is the backup Mac that mounts the external
# field-data drive under /Volumes.
#
# Returns:
#   0: Volume checks passed or were intentionally skipped.
#   2: The target volume could not be verified or did not match the expected device/name.
verify_expected_volume() {
    local info expected_device expected_name diskutil_target volume_subpath

	# The volume-name/device guard is a last check against uploading the wrong mounted disk when the
	# backup Mac has several removable volumes attached.
    if [[ "${SKIP_VOLUME_CHECK:-0}" == "1" ]]; then
        return 0
    fi
    if ! command -v diskutil >/dev/null 2>&1; then
        return 0
    fi

    expected_device="${EXPECTED_VOLUME_DEVICE:-}"
    expected_name="${EXPECTED_VOLUME_NAME:-ihv-studio-ext}"
    diskutil_target="${local_dir%/}"
    if [[ "${diskutil_target}" == /Volumes/*/* ]]; then
        volume_subpath="${diskutil_target#/Volumes/}"
        diskutil_target="/Volumes/${volume_subpath%%/*}"
    fi

    info="$(diskutil info "${diskutil_target}" 2>/dev/null || true)"
    if [[ -z "${info}" ]]; then
        echo "Could not verify volume with diskutil: ${diskutil_target}" >&2
        echo "LOCAL_DIR may point inside a mounted volume; verification runs against the volume root." >&2
        echo "Set SKIP_VOLUME_CHECK=1 to bypass this guard." >&2
        exit 2
    fi
    # Device identifier check is opt-in: only runs when EXPECTED_VOLUME_DEVICE is set.
    # Disk identifiers (e.g. disk5s2) can change between reconnects, so the volume
    # name check below is the primary guard.
    if [[ -n "${expected_device}" ]] && \
       ! grep -q "Device Identifier:[[:space:]]*${expected_device}" <<<"${info}"; then
        echo "Unexpected backup volume device for ${local_dir}; expected ${expected_device}." >&2
        echo "Set EXPECTED_VOLUME_DEVICE or SKIP_VOLUME_CHECK=1 if this is intentional." >&2
        exit 2
    fi
    if ! grep -q "Volume Name:[[:space:]]*${expected_name}" <<<"${info}"; then
        echo "Unexpected backup volume name for ${local_dir}; expected ${expected_name}." >&2
        echo "Set EXPECTED_VOLUME_NAME or SKIP_VOLUME_CHECK=1 if this is intentional." >&2
        exit 2
    fi
}

verify_expected_volume

sorted_local_dir="${SORTED_LOCAL_DIR:-/Volumes/ihv-studio-ext/IHV/SORTED}"
if [[ ! -d "${sorted_local_dir}" ]]; then
    echo "Canonical sorted directory not found: ${sorted_local_dir}" >&2
    echo "SORTED_LOCAL_DIR must identify the mounted canonical sorted tree." >&2
    exit 2
fi

s3_prefix="${S3_PREFIX:-IHV_UPLOAD}"
s3_prefix="${s3_prefix#/}"
s3_prefix="${s3_prefix%/}"
if [[ -n "${s3_prefix}" ]]; then
    dst="s3://${S3_BUCKET%/}/${s3_prefix}/"
else
    dst="s3://${S3_BUCKET%/}/"
fi
sorted_s3_prefix="${SORTED_S3_PREFIX:-IHV/SORTED}"
sorted_s3_prefix="${sorted_s3_prefix#/}"
sorted_s3_prefix="${sorted_s3_prefix%/}"
if [[ -z "${sorted_s3_prefix}" ]]; then
    echo "SORTED_S3_PREFIX must not be empty." >&2
    exit 2
fi
sorted_dst="s3://${S3_BUCKET%/}/${sorted_s3_prefix}/"

export AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

# Build a temporary AWS CLI config for the versioning guard without changing the operator's
# normal AWS profile or Ceph path-style behavior.
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

aws_config_file="${tmpdir}/aws-config"
aws_profile="${AWS_PROFILE:-}"
cfg_section="[default]"
if [[ -n "$aws_profile" ]]; then
    cfg_section="[profile ${aws_profile}]"
fi

{
    echo "$cfg_section"
    echo "output = json"
    echo "s3 ="
    echo "    signature_version = s3v4"
    echo "    addressing_style = path"
    if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
        echo "    endpoint_url = ${S3_ENDPOINT_URL}"
    fi
} >"$aws_config_file"

export AWS_CONFIG_FILE="$aws_config_file"

aws_base=(aws)
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    aws_base+=(--endpoint-url "$S3_ENDPOINT_URL")
fi

upload_mode="${UPLOAD_MODE:-copy}"
case "${upload_mode}" in
    copy|audit) ;;
    *) echo "UPLOAD_MODE must be copy or audit." >&2; exit 2 ;;
esac
delete_removed="${DELETE_REMOVED:-0}"
if [[ "${upload_mode}" == "audit" ]]; then
    delete_removed=0
fi
if [[ "${delete_removed}" == "1" ]]; then
    versioning_status="$(
        "${aws_base[@]}" s3api get-bucket-versioning \
            --bucket "${S3_BUCKET%/}" \
            --query Status \
            --output text
    )"
    if [[ "${versioning_status}" != "Enabled" ]]; then
        echo "Refusing delete-enabled upload: bucket ${S3_BUCKET%/} versioning is ${versioning_status:-not enabled}." >&2
        exit 2
    fi
    echo "Versioning guard passed for delete-enabled bucket ${S3_BUCKET%/}." >&2
fi

export RCLONE_S3_PROVIDER="${RCLONE_S3_PROVIDER:-Ceph}"
export RCLONE_S3_ENV_AUTH="${RCLONE_S3_ENV_AUTH:-true}"
export RCLONE_S3_REGION="${RCLONE_S3_REGION:-${AWS_DEFAULT_REGION}}"
export RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS="${RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS:-false}"
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    export RCLONE_S3_ENDPOINT="${RCLONE_S3_ENDPOINT:-${S3_ENDPOINT_URL}}"
fi

transfer_base=(rclone)
if [[ "${delete_removed}" == "1" ]]; then
    transfer_base+=(
        sync
        --track-renames
        --track-renames-strategy hash
        --checksum
        --check-first
    )
else
    transfer_base+=(copy)
fi
common_filters=(
    --fast-list
    --exclude ".DS_Store"
    --exclude "**/.DS_Store"
    --exclude "._*"
    --exclude "**/._*"
    --exclude ".*.~*"
    --exclude "**/.*.~*"
    --exclude ".sync_*.db*"
    --exclude "**/.sync_*.db*"
    # Nextcloud desktop large-transfer fragments are never complete media objects. A separate
    # periodic backup-storage audit reports aged/orphaned chunks without sending them to S3.
    --exclude "*-chunking-*-*-*"
    --exclude "**/*-chunking-*-*-*"
)
raw_filters=(
    "${common_filters[@]}"
    # Dagster owns these S3-only namespaces. They intentionally have no local counterpart and
    # must stay outside both upload comparison and delete propagation.
    --exclude "_dagster_artifacts/**"
    --exclude "_watch/**"
    --exclude "_coordination/**"
)
sorted_filters=(
    "${common_filters[@]}"
    # Processing outputs belong to PUBLISHED and must never return to the raw tree.
    --exclude "**/derivatives/**"
    --exclude "MISSIONS/**"
    # Dagster owns durable set-lineage markers. Keep local mirror sync from deleting or replacing
    # them when the backup volume predates a reviewed split or combination decision.
    --exclude "**/_COMBINED SET - continues *.txt"
    --exclude "**/_SPLIT SET - from set *.txt"
)
raw_rclone_destination=":s3:${S3_BUCKET%/}/${s3_prefix}"
sorted_rclone_destination=":s3:${S3_BUCKET%/}/${sorted_s3_prefix}"
if [[ "${upload_mode}" == "audit" ]]; then
    audit_report_dir="${UPLOAD_AUDIT_REPORT_DIR:-${HOME}/Library/Logs/ihv/checksum-audit/$(date -u +%Y%m%dT%H%M%SZ)}"
    transfer_base=(rclone check --download --one-way --stats 1m --stats-log-level NOTICE)
    raw_filters+=(--combined "${audit_report_dir}/raw.txt")
    sorted_filters+=(--combined "${audit_report_dir}/sorted.txt")
    # Audit roots are directories. A final slash skips rclone's optional S3 root-file probe.
    raw_rclone_destination+="/"
    sorted_rclone_destination+="/"
    echo "Content audit reports: ${audit_report_dir}" >&2
fi
raw_sync_cmd=("${transfer_base[@]}" "${raw_filters[@]}" "${local_dir%/}/" "${raw_rclone_destination}")
sorted_sync_cmd=("${transfer_base[@]}" "${sorted_filters[@]}" "${sorted_local_dir%/}/" "${sorted_rclone_destination}")

# Metadata selection is shared by raw and sorted copies. The delete-enabled operator mode
# and weekly content audit retain their existing rclone commands.
if [[ "${upload_mode}" == "copy" && "${delete_removed}" != "1" ]]; then
    script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    metadata_script="${script_dir}/upload_metadata.py"
    if [[ ! -f "${metadata_script}" ]]; then
        metadata_script="${script_dir}/storage/scripts/nightly_upload/upload_metadata.py"
    fi
    upload_python="${UPLOAD_PYTHON:-${script_dir}/upload-venv/bin/python3}"
    if [[ ! -x "${upload_python}" ]]; then
        upload_python="${UPLOAD_PYTHON:-python3}"
    fi
    metadata_base=("${upload_python}" "${metadata_script}"
        --cache-dir "${UPLOAD_METADATA_CACHE_DIR:-${HOME}/Library/Caches/IHV/upload-metadata}"
        --workers "${UPLOAD_CHECKERS:-32}" --transfers "${UPLOAD_TRANSFERS:-8}")
    if [[ "${UPLOAD_PLAN_ONLY:-0}" == "1" ]]; then
        metadata_base+=(--plan-only)
    fi
    raw_sync_cmd=("${metadata_base[@]}" "${local_dir%/}/" ":s3:${S3_BUCKET%/}/${s3_prefix}" -- "${raw_filters[@]}")
    sorted_sync_cmd=("${metadata_base[@]}" "${sorted_local_dir%/}/" ":s3:${S3_BUCKET%/}/${sorted_s3_prefix}" -- "${sorted_filters[@]}")
fi

echo "Source:  ${local_dir}" >&2
echo "Target:  ${dst}" >&2
echo "Sorted source: ${sorted_local_dir}" >&2
echo "Sorted target: ${sorted_dst}" >&2

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	# Echo the fully assembled command so operators can verify the resolved sources, prefixes, and
	# move/delete behavior before enabling the real upload on a backup workstation.
    echo "[DRY RUN] Would run: ${raw_sync_cmd[*]}" >&2
    echo "[DRY RUN] Would run: ${sorted_sync_cmd[*]}" >&2
    exit 0
fi

if [[ "${upload_mode}" == "audit" ]]; then
    mkdir -p "${audit_report_dir}"
    audit_status=0
    "${raw_sync_cmd[@]}" || audit_status=$?
    "${sorted_sync_cmd[@]}" || audit_status=$?
    if [[ "${audit_status}" -ne 0 ]]; then
        echo "Content audit failed. Inspect ${audit_report_dir}." >&2
        exit "${audit_status}"
    fi
    echo "OK: content audit complete" >&2
else
    "${raw_sync_cmd[@]}"
    "${sorted_sync_cmd[@]}"
    echo "OK: upload complete" >&2
fi
