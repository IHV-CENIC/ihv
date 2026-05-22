#!/usr/bin/env bash
# Nightly backup: mirror the local backup volume → S3 via upload_ihv_data.sh.
#
# Called by the com.ihv.nightly-upload LaunchAgent at 02:00 daily.
# Credentials and path configuration are sourced from ~/.config/ihv/upload.env.
#
# Env vars read from ~/.config/ihv/upload.env:
#   LOCAL_DIR                — directory to upload (default: /Volumes/ihv-cenic-nvme/IHV-UPLOAD)
#   S3_BUCKET                — bucket name (default: ihv-cenic)
#   S3_ENDPOINT_URL          — Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   AWS_ACCESS_KEY_ID        — S3 access key (required)
#   AWS_SECRET_ACCESS_KEY    — S3 secret key (required)
#   S3_PREFIX                — optional destination prefix inside the bucket
#                              (default: IHV_UPLOAD)
#   DELETE_REMOVED           — set to 1 to delete S3 objects missing locally

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    # set -a exports all variables defined in the env file so they are
    # inherited by the upload_ihv_data.sh subprocess launched via exec.
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
fi

# Resolve upload_ihv_data.sh relative to this script's location.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
upload_script="${here}/upload_ihv_data.sh"
if [[ ! -x "${upload_script}" ]]; then
    upload_script="${here}/../scripts/upload_ihv_data.sh"
fi

if [[ ! -x "${upload_script}" ]]; then
    echo "upload_ihv_data.sh not found or not executable: ${upload_script}" >&2
    exit 1
fi

echo "=== IHV nightly upload: $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" >&2
exec "${upload_script}"
