#!/usr/bin/env bash
# Copy each S3 capture that the archive drive lacks onto the drive, copy only.
#
# Called weekly by the archive-parity LaunchAgent. Loads the upload credentials and runs
# storage.scripts.archive_parity.archive_parity from the installed payload. The module stages
# each missing capture outside the synced trees, checks it against S3, and links it into place
# under the media-tree lock without replacing a file. It skips each path that the removal
# ledger names. Its state file feeds the watchdog check archive-parity.
#
# Usage:
#   run-archive-parity.sh [--dry-run]
#
# Exit codes:
#   0: Nothing was missing, or each missing capture is in place.
#   1: The job copied a capture, or the module or Python 3.11+ is missing.
#   2: A listing, a copy, a check, a limit, or an unmounted drive stopped the job.
#
# Environment (from ~/.config/ihv/upload.env):
#   S3_BUCKET, S3_ENDPOINT_URL, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
#   IHV_PYTHON   Python 3.11+ interpreter (default: the installed upload venv)
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"
ENV_FILE="${HOME}/.config/ihv/upload.env"
if [[ -f "${ENV_FILE}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
fi
: "${S3_BUCKET:?S3_BUCKET is required in ${ENV_FILE}}"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"
export RCLONE_S3_PROVIDER="${RCLONE_S3_PROVIDER:-Ceph}"
export RCLONE_S3_ENV_AUTH="${RCLONE_S3_ENV_AUTH:-true}"
export RCLONE_S3_REGION="${RCLONE_S3_REGION:-${AWS_DEFAULT_REGION}}"
export RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS="${RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS:-false}"
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    export RCLONE_S3_ENDPOINT="${RCLONE_S3_ENDPOINT:-${S3_ENDPOINT_URL}}"
fi

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
module_path="${here}/storage/scripts/archive_parity/archive_parity.py"
if [[ ! -f "${module_path}" ]]; then
    echo "archive parity module not found: ${module_path}" >&2
    exit 1
fi
export PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}"
python_cmd=""
for candidate in "${IHV_PYTHON:-}" "${here}/upload-venv/bin/python3" /opt/homebrew/bin/python3; do
    [[ -n "${candidate}" ]] || continue
    if command -v "${candidate}" >/dev/null 2>&1 && \
        "${candidate}" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
        python_cmd="$(command -v "${candidate}")"
        break
    fi
done
if [[ -z "${python_cmd}" ]]; then
    echo "Python 3.11+ is required for archive parity. Set IHV_PYTHON to one." >&2
    exit 1
fi
exec "${python_cmd}" -m storage.scripts.archive_parity.archive_parity \
    --remote ":s3:${S3_BUCKET%/}" \
    --logs "${HOME}/Library/Logs/ihv/archive-parity" \
    --state-file "${HOME}/Library/Application Support/IHV/archive-parity-state.json" \
    "$@"
