#!/usr/bin/env bash
# Remove verified duplicate copies from the Mac Studio drives, one approved list at a time.
#
# Loads the upload credentials and runs storage.scripts.removals.duplicate_removal from the
# installed payload. The plan step checks each copy against its twin on the Mac and its S3
# copy. The apply step takes the SHA-256 sum of the approved plan, holds the media-tree lock,
# writes the removal ledger on the archive drive before each removal, and copies the ledger
# to S3. Run apply only with the sum of a plan that we approved.
#
# Usage:
#   run-duplicate-removal.sh pairs --remove-root DIR --kept-root DIR --s3-prefix PREFIX --out FILE
#   run-duplicate-removal.sh plan --pairs FILE --out PLAN [--mirror] [--report FILE]
#   run-duplicate-removal.sh apply --plan PLAN --approve SHA256
#
# Exit codes:
#   0: The step finished.
#   1: The module or a Python 3.11+ interpreter is missing, apply stopped at an entry, or the
#      ledger copy to S3 failed.
#   2: Apply refused the plan: the sum is not the plan's, or the file is not a plan.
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

# The canonical installer stages the payload beside this wrapper.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
module_path="${here}/storage/scripts/removals/duplicate_removal.py"
if [[ ! -f "${module_path}" ]]; then
    echo "duplicate removal module not found: ${module_path}" >&2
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
    echo "Python 3.11+ is required for duplicate removal. Set IHV_PYTHON to one." >&2
    exit 1
fi
# The module reads S3_BUCKET for the default of its --s3-remote option.
export S3_BUCKET="${S3_BUCKET%/}"
exec "${python_cmd}" -m storage.scripts.removals.duplicate_removal "$@"
