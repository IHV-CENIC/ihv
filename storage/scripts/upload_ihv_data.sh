#!/usr/bin/env bash
set -euo pipefail

# Back up a local filesystem tree to IHV's primary S3 bucket.
#
# This is the local-machine side of the local → S3 → CephFS flow. By default it backs up the
# IHV-UPLOAD folder on the external "ihv-cenic-nvme" volume mounted at
# /Volumes/ihv-cenic-nvme to the historical IHV_UPLOAD/ prefix in the existing S3 bucket.
# Canonical sorted media lives below the sibling IHV/SORTED/BLOCKS tree. The IHV/SORTED parent is
# synced separately to S3 so newly organized media never returns to the operational intake tree.
#
# Required env vars:
#   S3_BUCKET              — target bucket (e.g. ihv-cenic)
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL        — override endpoint (recommended for laptop uploads;
#                            e.g. https://s3-west.nrp-nautilus.io)
#   LOCAL_DIR              — source directory (default: /Volumes/ihv-cenic-nvme/IHV-UPLOAD)
#   S3_PREFIX              — optional destination prefix inside the bucket
#                            (default: IHV_UPLOAD)
#   SORTED_LOCAL_DIR        — canonical sorted directory
#                            (default: /Volumes/ihv-cenic-nvme/IHV/SORTED)
#   SORTED_S3_PREFIX        — canonical sorted destination (default: IHV/SORTED)
#   DELETE_REMOVED         — set to 1 to delete S3 objects missing locally (default: 0)
#   DRY_RUN                — set to 1 to print the aws command without executing it
#   EXPECTED_VOLUME_DEVICE — macOS disk identifier to verify when diskutil exists;
#                            optional — omit to skip the device check (disk identifiers
#                            can change between reconnects; volume name is the primary guard)
#   EXPECTED_VOLUME_NAME   — macOS volume name to verify when diskutil exists
#                            (default: ihv-cenic-nvme)
#   SKIP_VOLUME_CHECK      — set to 1 to skip diskutil device/name verification
#
# Example:
#   S3_BUCKET=ihv-cenic \
#   S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io \
#   ./storage/scripts/upload_ihv_data.sh
#
# Ceph S3 note (Nautilus NRP):
#   The NRP Ceph cluster requires path-style addressing and benefits from raising the
#   multipart threshold to avoid fragmented UploadPart requests for large video files.
#   See: https://nrp.ai/documentation/userdocs/storage/ceph-s3/

# This script deliberately keeps the AWS CLI configuration ephemeral: it builds one temporary
# config per run so path-style addressing and multipart tuning apply only to this upload and do
# not overwrite the operator's normal ~/.aws/config defaults.

if ! command -v aws >/dev/null 2>&1; then
    echo "Missing 'aws' CLI. Install awscli v2 to proceed." >&2
    exit 2
fi

: "${S3_BUCKET:?S3_BUCKET is required}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID is required}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY is required}"

local_dir="${1:-${LOCAL_DIR:-/Volumes/ihv-cenic-nvme/IHV-UPLOAD}}"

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
    expected_name="${EXPECTED_VOLUME_NAME:-ihv-cenic-nvme}"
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

sorted_local_dir="${SORTED_LOCAL_DIR:-/Volumes/ihv-cenic-nvme/IHV/SORTED}"
legacy_sorted_dir="${local_dir%/}/_sorted_data"
if [[ ! -d "${sorted_local_dir}" ]]; then
    echo "Canonical sorted directory not found: ${sorted_local_dir}" >&2
    echo "Migrate the backup machine to SORTED before deploying this synchronized upload change." >&2
    exit 2
fi
if [[ -e "${legacy_sorted_dir}" ]]; then
    echo "Legacy sorted directory remains: ${legacy_sorted_dir}" >&2
    echo "Move its verified contents to ${sorted_local_dir} before this upload can run." >&2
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

# Build a temporary AWS CLI config tuned for Ceph path-style addressing and large files.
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
    echo "    multipart_threshold = 1GB"
    echo "    multipart_chunksize = 256MB"
    if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
        echo "    endpoint_url = ${S3_ENDPOINT_URL}"
    fi
} >"$aws_config_file"

export AWS_CONFIG_FILE="$aws_config_file"

sync_base=(aws)
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    sync_base+=(--endpoint-url "$S3_ENDPOINT_URL")
fi
sync_base+=(
    s3 sync
    --only-show-errors
    --exclude ".DS_Store"
    --exclude "**/.DS_Store"
    --exclude "._*"
    --exclude "*/._*"
    --exclude ".*.~*"
    --exclude "*/.*.~*"
    --exclude ".sync_*.db*"
    --exclude "*/.sync_*.db*"
)
if [[ "${DELETE_REMOVED:-0}" == "1" ]]; then
    sync_base+=(--delete)
fi
raw_sync_cmd=(
    "${sync_base[@]}"
    "${local_dir%/}/"
    "${dst}"
)
sorted_sync_cmd=("${sync_base[@]}" "${sorted_local_dir%/}/" "${sorted_dst}")

echo "Source:  ${local_dir}" >&2
echo "Target:  ${dst}" >&2
echo "Sorted source: ${sorted_local_dir}" >&2
echo "Sorted target: ${sorted_dst}" >&2

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	# Echo the fully assembled sync command so operators can verify the resolved source, prefix, and
	# delete behavior before enabling the real upload on a backup workstation.
    echo "[DRY RUN] Would run: ${raw_sync_cmd[*]}" >&2
    echo "[DRY RUN] Would run: ${sorted_sync_cmd[*]}" >&2
    exit 0
fi

"${raw_sync_cmd[@]}"
"${sorted_sync_cmd[@]}"
echo "OK: upload complete" >&2
