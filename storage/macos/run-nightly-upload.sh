#!/usr/bin/env bash
# Nightly upload: mirror LOCAL_DIR → S3 via upload_ihv_data.sh.
#
# Called by the com.ihv.nightly-upload LaunchAgent at 02:00 daily.
# Credentials and path configuration are sourced from ~/.config/ihv/upload.env.
#
# Env vars read from ~/.config/ihv/upload.env:
#   LOCAL_DIR                — directory to upload (required)
#   S3_BUCKET                — bucket name (default: ihv-cenic)
#   S3_ENDPOINT_URL          — Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   AWS_ACCESS_KEY_ID        — S3 access key (required)
#   AWS_SECRET_ACCESS_KEY    — S3 secret key (required)
#   SOURCE                   — source label subfolder in S3 (default: misc)
#   UPLOAD_DATE              — date partition override (default: today YYYY-MM-DD)

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
fi

# Resolve upload_ihv_data.sh relative to this script's location.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
upload_script="${here}/../scripts/upload_ihv_data.sh"

if [[ ! -x "${upload_script}" ]]; then
    echo "upload_ihv_data.sh not found or not executable: ${upload_script}" >&2
    exit 1
fi

echo "=== IHV nightly upload: $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" >&2
exec "${upload_script}"
