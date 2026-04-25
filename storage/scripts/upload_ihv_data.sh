#!/usr/bin/env bash
set -euo pipefail

# Upload a local directory to IHV's primary S3 staging area.
#
# This is the general-purpose field-data upload script for the local → S3 → Nextcloud flow.
# It writes all files (no file-type filter) to:
#   s3://<S3_BUCKET>/IHV_UPLOAD/_unsorted/<UPLOAD_DATE>/<SOURCE>/
#
# Required env vars:
#   S3_BUCKET              — target bucket (e.g. ihv-cenic)
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL        — override endpoint (recommended for laptop uploads;
#                            e.g. https://s3-west.nrp-nautilus.io)
#   UPLOAD_DATE            — override upload date partition (default: today, YYYY-MM-DD)
#   SOURCE                 — logical source name subfolder (default: misc)
#   DRY_RUN                — set to 1 to print the aws command without executing it
#   LOCAL_DIR              — source directory (alternative to positional argument)
#
# Example:
#   S3_BUCKET=ihv-cenic \
#   S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io \
#   SOURCE=gopro \
#   ./storage/scripts/upload_ihv_data.sh /Volumes/Field/GoPro/2026-05-01
#
# Ceph S3 note (Nautilus NRP):
#   The NRP Ceph cluster requires path-style addressing and benefits from raising the
#   multipart threshold to avoid fragmented UploadPart requests for large video files.
#   See: https://nrp.ai/documentation/userdocs/storage/ceph-s3/

if ! command -v aws >/dev/null 2>&1; then
    echo "Missing 'aws' CLI. Install awscli v2 to proceed." >&2
    exit 2
fi

: "${S3_BUCKET:?S3_BUCKET is required}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID is required}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY is required}"

local_dir="${LOCAL_DIR:-${1:-}}"
if [[ -z "${local_dir}" ]]; then
    echo "Usage: $0 <local-dir>" >&2
    echo "  or:  LOCAL_DIR=<path> $0" >&2
    exit 2
fi

if [[ ! -d "${local_dir}" ]]; then
    echo "Local directory not found: ${local_dir}" >&2
    exit 2
fi

UPLOAD_DATE="${UPLOAD_DATE:-$(date +%Y-%m-%d)}"
SOURCE="${SOURCE:-misc}"

upload_prefix="IHV_UPLOAD/_unsorted/${UPLOAD_DATE}/${SOURCE}"
dst="s3://${S3_BUCKET%/}/${upload_prefix}/"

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

endpoint_args=()
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    endpoint_args=(--endpoint-url "$S3_ENDPOINT_URL")
fi

sync_cmd=(
    aws "${endpoint_args[@]}" s3 sync
    --only-show-errors
    --exclude ".DS_Store"
    --exclude "*.DS_Store"
    "${local_dir%/}/"
    "${dst}"
)

echo "Source:  ${local_dir}" >&2
echo "Target:  ${dst}" >&2

if [[ "${DRY_RUN:-0}" == "1" ]]; then
    echo "[DRY RUN] Would run: ${sync_cmd[*]}" >&2
    exit 0
fi

"${sync_cmd[@]}"
echo "OK: upload complete" >&2
