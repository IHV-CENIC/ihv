#!/usr/bin/env bash
# Nightly backup: reconcile the local mirror, then upload the local backup volume to S3.
#
# Called by the com.ihv.nightly-upload LaunchAgent at 02:00 daily.
# Credentials and path configuration are sourced from ~/.config/ihv/upload.env.
# This wrapper exists so launchd can execute one stable script while the reconcile and upload
# logic stay in the shared operator-facing CLIs under storage/scripts/.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
#
# Exit codes:
#   1: The shared uploader cannot be found or the delegated upload exits non-zero.
#
# Env vars read from ~/.config/ihv/upload.env:
#   LOCAL_DIR                — directory to upload (default: /Volumes/ihv-cenic-nvme/IHV-UPLOAD)
#   S3_BUCKET                — bucket name (default: ihv-cenic)
#   S3_ENDPOINT_URL          — Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   AWS_ACCESS_KEY_ID        — S3 access key (required)
#   AWS_SECRET_ACCESS_KEY    — S3 secret key (required)
#   S3_PREFIX                — optional destination prefix inside the bucket
#                              (default: IHV_UPLOAD)
#   PREUPLOAD_RECONCILE      — set to 0 to skip the local quarantine/alignment pass
#   PREUPLOAD_RECONCILE_REQUIRED — set to 0 only to allow upload when the sorting-copy report
#                                  is unavailable (default: 1 for this nightly wrapper)
#   DELETE_REMOVED           — cleared by this wrapper; nightly uploads do not delete S3 objects

set -euo pipefail

# Include common Homebrew paths that launchd does not inherit.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    # set -a exports every assignment from the sourced env file so the final exec'd uploader sees
    # the same variables that an interactive shell run would normally export explicitly.
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
fi

# Resolve upload_ihv_data.sh relative to this script's location so the LaunchAgent keeps working
# whether it is running from the repo checkout or from the installed macOS wrapper directory.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
upload_script="${here}/upload_ihv_data.sh"
reconcile_script="${here}/reconcile_backup_before_upload.py"
if [[ ! -x "${upload_script}" ]]; then
    upload_script="${here}/../scripts/upload_ihv_data.sh"
fi
if [[ ! -x "${reconcile_script}" ]]; then
    reconcile_script="${here}/../scripts/reconcile_backup_before_upload.py"
fi

if [[ ! -x "${upload_script}" ]]; then
    echo "upload_ihv_data.sh not found or not executable: ${upload_script}" >&2
    exit 1
fi

echo "=== IHV nightly upload: $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" >&2
if [[ "${PREUPLOAD_RECONCILE:-1}" != "0" ]]; then
    if [[ ! -x "${reconcile_script}" ]]; then
        echo "reconcile_backup_before_upload.py not found or not executable: ${reconcile_script}" >&2
        exit 1
    fi
    PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}" \
        "${reconcile_script}"
fi
if [[ "${DELETE_REMOVED:-0}" == "1" ]]; then
    echo "DELETE_REMOVED=1 ignored for nightly upload after pre-upload reconcile." >&2
fi
export DELETE_REMOVED=0
# Hand off to the shared uploader so launchd tracks the real process exit status directly.
exec "${upload_script}"
