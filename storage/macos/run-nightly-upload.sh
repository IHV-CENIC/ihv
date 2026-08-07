#!/usr/bin/env bash
# Nightly backup: reconcile the local mirror, then upload the local backup volume to S3.
#
# Called by the com.ihv.nightly-upload LaunchAgent at 02:00 daily.
# Credentials and path configuration are sourced from ~/.config/ihv/upload.env.
# This wrapper exists so launchd can execute one stable script while the reconcile and upload
# logic stay in the shared operator-facing CLIs under storage/scripts/.
# The canonical installer stages the wrapper, uploader, and storage package together under
# ~/Library/Scripts/ihv. For a manual checkout upload, invoke storage/scripts/upload_ihv_data.sh.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
#
# Exit codes:
#   1: The shared uploader cannot be found or the delegated upload exits non-zero.
#
# Env vars read from ~/.config/ihv/upload.env:
#   LOCAL_DIR                — directory to upload (default: /Volumes/ihv-studio-ext/IHV-UPLOAD)
#   S3_BUCKET                — bucket name (default: ihv-cenic)
#   S3_ENDPOINT_URL          — Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   AWS_ACCESS_KEY_ID        — S3 access key (required)
#   AWS_SECRET_ACCESS_KEY    — S3 secret key (required)
#   S3_PREFIX                — optional destination prefix inside the bucket
#                              (default: IHV_UPLOAD)
#   SORTED_LOCAL_DIR          — canonical sorted source
#                               (default: /Volumes/ihv-studio-ext/IHV/SORTED)
#   SORTED_S3_PREFIX          — canonical sorted destination (default: IHV/SORTED)
#   PREUPLOAD_RECONCILE      — set to 0 to skip the local quarantine/alignment pass
#   PREUPLOAD_RECONCILE_REQUIRED — set to 0 only to allow upload when the sorting-copy report
#                                  is unavailable (default: 1 for this nightly wrapper)
#   IHV_PYTHON               — Python interpreter for the reconcile module (must be Python 3.11+)
#   DELETE_REMOVED           — forced to 1; the uploader requires bucket versioning before deletes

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

# The canonical installer stages this complete payload beside the LaunchAgent wrapper.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
upload_script="${here}/upload_ihv_data.sh"
payload_root="${here}"
reconcile_module_path="${payload_root}/storage/scripts/reconcile_backup_before_upload.py"

python_cmd=""
for candidate in "${IHV_PYTHON:-}" /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    [[ -n "${candidate}" ]] || continue
    if command -v "${candidate}" >/dev/null 2>&1 && \
        "${candidate}" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
        python_cmd="$(command -v "${candidate}")"
        break
    fi
done

if [[ -z "${python_cmd}" ]]; then
    echo "Python 3.11+ is required for the pre-upload reconcile; set IHV_PYTHON to a compatible interpreter." >&2
    exit 1
fi

if [[ ! -x "${upload_script}" ]]; then
    echo "upload_ihv_data.sh not found or not executable: ${upload_script}" >&2
    exit 1
fi

echo "=== IHV nightly upload: $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" >&2
if [[ "${PREUPLOAD_RECONCILE:-1}" != "0" ]]; then
    if [[ ! -f "${reconcile_module_path}" ]]; then
        echo "storage reconcile module not found: ${reconcile_module_path}" >&2
        exit 1
    fi
    PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}" \
        PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}" \
        "${python_cmd}" -m storage.scripts.reconcile_backup_before_upload
fi
# Keep the current S3 view aligned with the reconciled local trees. The delegated uploader fails
# closed unless live bucket versioning is enabled, so removals create recoverable delete markers.
export DELETE_REMOVED=1
# Hand off to the shared uploader so launchd tracks the real process exit status directly.
exec "${upload_script}"
