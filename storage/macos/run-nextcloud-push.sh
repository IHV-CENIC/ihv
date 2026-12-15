#!/usr/bin/env bash
# Push the Mac Studio trees one way to the Nextcloud shares.
#
# Called by the com.ihv.nextcloud-push LaunchAgent every 10 minutes. Each run sends the files
# that media landing put in S3 to the IHV-UPLOAD share. Once a day it syncs each share, and it
# moves each server file that the Mac no longer has into IHV-PUSH-HOLD/<share>/<run stamp>/ on
# the server. It never deletes a server file and never changes a local file. It refuses to run
# while the Nextcloud desktop client runs.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.nextcloud-push
#   run-nextcloud-push.sh --dry-run --sync-now --report-dir DIR   # review, changes nothing
#
# Exit codes:
#   1: The push module, a Python 3.11+ interpreter, or a Nextcloud setting is missing, or the
#      run failed. A failed run writes its reason to the state file.
#
# Environment (from ~/.config/ihv/nextcloud-push.env, mode 600):
#   NEXTCLOUD_URL            WebDAV files URL of the account
#   NEXTCLOUD_USER           account name
#   NEXTCLOUD_APP_PASSWORD   Nextcloud app password
# Optional:
#   NEXTCLOUD_PUSH_NVME_UPLOAD, NEXTCLOUD_PUSH_EXTERNAL_UPLOAD, NEXTCLOUD_PUSH_SORTED
#                            local trees (defaults: the NVMe and external IHV-UPLOAD, external IHV)
#   NEXTCLOUD_PUSH_MAX_MOVES largest number of server files that one sync can hold (default 2000)
#   IHV_PYTHON               Python 3.11+ interpreter (default: the installed upload venv)
#   RCLONE                   rclone executable (default: rclone on PATH)
#
# Output: the state file ~/Library/Application Support/IHV/nextcloud-push-state.json, which
# the Mac archive watchdog reads.

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

ENV_FILE="${HOME}/.config/ihv/nextcloud-push.env"
if [[ -f "${ENV_FILE}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
fi
: "${NEXTCLOUD_URL:?NEXTCLOUD_URL is required in ${ENV_FILE}}"
: "${NEXTCLOUD_USER:?NEXTCLOUD_USER is required in ${ENV_FILE}}"
: "${NEXTCLOUD_APP_PASSWORD:?NEXTCLOUD_APP_PASSWORD is required in ${ENV_FILE}}"

# The canonical installer stages the payload beside this wrapper.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
payload_root="${here}"
if [[ ! -f "${payload_root}/storage/scripts/landing/nextcloud_push.py" ]]; then
    echo "nextcloud push module not found: ${payload_root}/storage/scripts/landing/nextcloud_push.py" >&2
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
    echo "Python 3.11+ is required for the Nextcloud push. Set IHV_PYTHON to one." >&2
    exit 1
fi

rclone_cmd="${RCLONE:-$(command -v rclone || true)}"
if [[ -z "${rclone_cmd}" ]]; then
    echo "rclone is required for the Nextcloud push." >&2
    exit 1
fi

# rclone reads the remote from the environment. The password goes through stdin, so it never
# appears in a process argument list.
export RCLONE_CONFIG_NEXTCLOUD_TYPE=webdav
export RCLONE_CONFIG_NEXTCLOUD_VENDOR=nextcloud
export RCLONE_CONFIG_NEXTCLOUD_URL="${NEXTCLOUD_URL}"
export RCLONE_CONFIG_NEXTCLOUD_USER="${NEXTCLOUD_USER}"
RCLONE_CONFIG_NEXTCLOUD_PASS="$(printf '%s' "${NEXTCLOUD_APP_PASSWORD}" | "${rclone_cmd}" obscure -)"
export RCLONE_CONFIG_NEXTCLOUD_PASS
unset NEXTCLOUD_APP_PASSWORD

exec "${python_cmd}" -m storage.scripts.landing.nextcloud_push \
    --remote nextcloud: \
    --rclone "${rclone_cmd}" \
    --max-moves "${NEXTCLOUD_PUSH_MAX_MOVES:-2000}" \
    --share IHV-UPLOAD \
    "${NEXTCLOUD_PUSH_NVME_UPLOAD:-/Volumes/ihv-cenic-nvme/IHV-UPLOAD}" \
    "${NEXTCLOUD_PUSH_EXTERNAL_UPLOAD:-/Volumes/ihv-studio-ext/IHV-UPLOAD}" \
    --share IHV "${NEXTCLOUD_PUSH_SORTED:-/Volumes/ihv-studio-ext/IHV}" \
    "$@"
