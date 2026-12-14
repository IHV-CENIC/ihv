#!/usr/bin/env bash
# Land new IHV-UPLOAD media in S3 every few minutes on the backup Mac.
#
# Called by the com.ihv.media-landing LaunchAgent every 5 minutes. It loads the upload
# credentials and runs storage.scripts.landing.media_landing from the installed payload. The
# first run walks the external tree, which the nightly uploads, and seeds the ledger from it.
# Later runs walk the NVMe tree each time and the external tree once an hour. The job copies
# each new file to the nightly's S3 prefix once the file stops changing. It never moves or
# deletes a file.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.media-landing
#
# Exit codes:
#   1: The landing module, a Python 3.11+ interpreter, or S3_BUCKET is missing, or the
#      landing run failed. A failed run writes its reason to the state file.
#
# Environment (from ~/.config/ihv/upload.env):
#   S3_BUCKET, S3_ENDPOINT_URL, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
#   S3_PREFIX                     destination prefix (default: IHV_UPLOAD)
#   MEDIA_LANDING_NVME_ROOT       tree walked on each run (default: NVMe IHV-UPLOAD)
#   MEDIA_LANDING_EXTERNAL_ROOT   nightly source tree, walked once an hour (default: external)
#   IHV_PYTHON                    Python 3.11+ interpreter (default: the installed upload venv)
#
# Output: the state file ~/Library/Application Support/IHV/media-landing-state.json, which the
# Mac archive watchdog reads.

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
fi

# The canonical installer stages the payload beside this wrapper.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
payload_root="${here}"
if [[ ! -f "${payload_root}/storage/scripts/landing/media_landing.py" ]]; then
    echo "media landing module not found: ${payload_root}/storage/scripts/landing/media_landing.py" >&2
    exit 1
fi
export PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"

python_cmd=""
for candidate in "${IHV_PYTHON:-}" "${here}/upload-venv/bin/python3" /opt/homebrew/bin/python3 python3; do
    [[ -n "${candidate}" ]] || continue
    if command -v "${candidate}" >/dev/null 2>&1 && \
        "${candidate}" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
        python_cmd="$(command -v "${candidate}")"
        break
    fi
done
if [[ -z "${python_cmd}" ]]; then
    echo "Python 3.11+ is required for media landing. Set IHV_PYTHON to one." >&2
    exit 1
fi
: "${S3_BUCKET:?S3_BUCKET is required}"

# Use the same rclone S3 settings as storage/scripts/nightly_upload/upload_ihv_data.sh, so a
# landed object matches the nightly's copy and the nightly does not send it again.
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"
export RCLONE_S3_PROVIDER="${RCLONE_S3_PROVIDER:-Ceph}"
export RCLONE_S3_ENV_AUTH="${RCLONE_S3_ENV_AUTH:-true}"
export RCLONE_S3_REGION="${RCLONE_S3_REGION:-${AWS_DEFAULT_REGION}}"
export RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS="${RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS:-false}"
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    export RCLONE_S3_ENDPOINT="${RCLONE_S3_ENDPOINT:-${S3_ENDPOINT_URL}}"
fi

s3_prefix="${S3_PREFIX:-IHV_UPLOAD}"
s3_prefix="${s3_prefix#/}"
s3_prefix="${s3_prefix%/}"

exec "${python_cmd}" -m storage.scripts.landing.media_landing \
    --nightly-tree "${MEDIA_LANDING_EXTERNAL_ROOT:-/Volumes/ihv-studio-ext/IHV-UPLOAD}" \
    --tree "${MEDIA_LANDING_NVME_ROOT:-/Volumes/ihv-cenic-nvme/IHV-UPLOAD}" \
    --destination ":s3:${S3_BUCKET%/}/${s3_prefix}"
