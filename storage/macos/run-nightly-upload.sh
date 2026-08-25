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
#   NIGHTLY_UPLOAD_STATE_FILE — internal-disk state read by the minute-level Mac watchdog
#                               (default: ~/Library/Application Support/IHV/nightly-upload-state.json)
#   NIGHTLY_UPLOAD_DISABLE_CAFFEINATE — set to 1 only for isolated tests; normal runs prevent
#                                       external-disk idle for the wrapper's complete lifetime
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
state_module_path="${payload_root}/storage/scripts/nightly_upload_state.py"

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
if [[ ! -f "${state_module_path}" ]]; then
    echo "nightly upload state module not found: ${state_module_path}" >&2
    exit 1
fi

export PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"
state_file="${NIGHTLY_UPLOAD_STATE_FILE:-${HOME}/Library/Application Support/IHV/nightly-upload-state.json}"
run_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
current_stage="startup"
current_stage_started_at="${run_started_at}"
final_state_written=0
caffeinate_pid=""

write_stage_state() {
    local status="$1"
    local stage="$2"
    local reason="$3"

    "${python_cmd}" -m storage.scripts.nightly_upload_state \
        --state-file "${state_file}" \
        --status "${status}" \
        --stage "${stage}" \
        --run-started-at "${run_started_at}" \
        --stage-started-at "${current_stage_started_at}" \
        --pid "$$" \
        --reason "${reason}"
}

begin_stage() {
    current_stage="$1"
    current_stage_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "=== IHV nightly upload stage: ${current_stage} started at ${current_stage_started_at} ===" >&2
    write_stage_state "running" "${current_stage}" "$2"
}

finish_stage() {
    local finished_at
    finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "=== IHV nightly upload stage: ${current_stage} completed at ${finished_at} ===" >&2
}

cleanup() {
    local exit_code=$?

    if [[ "${exit_code}" -ne 0 && "${final_state_written}" -eq 0 ]]; then
        write_stage_state \
            "failing" \
            "${current_stage}" \
            "nightly upload exited ${exit_code} during ${current_stage}" || true
    fi
    if [[ -n "${caffeinate_pid}" ]]; then
        kill "${caffeinate_pid}" 2>/dev/null || true
        wait "${caffeinate_pid}" 2>/dev/null || true
    fi
}
trap cleanup EXIT

echo "=== IHV nightly upload: ${run_started_at} ===" >&2
if [[ "${NIGHTLY_UPLOAD_DISABLE_CAFFEINATE:-0}" != "1" && -x /usr/bin/caffeinate ]]; then
    /usr/bin/caffeinate -m -w "$$" &
    caffeinate_pid=$!
    echo "External-disk idle prevention active for nightly upload (pid ${caffeinate_pid})." >&2
fi
if [[ "${PREUPLOAD_RECONCILE:-1}" != "0" ]]; then
    if [[ ! -f "${reconcile_module_path}" ]]; then
        echo "storage reconcile module not found: ${reconcile_module_path}" >&2
        exit 1
    fi
    begin_stage "pre-upload-reconcile" "fetching reports and reconciling external storage"
    PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}" \
        "${python_cmd}" -m storage.scripts.reconcile_backup_before_upload
    finish_stage
fi
# Keep the current S3 view aligned with the reconciled local trees. The delegated uploader fails
# closed unless live bucket versioning is enabled, so removals create recoverable delete markers.
export DELETE_REMOVED=1
begin_stage "upload" "syncing raw and sorted external-storage trees to S3"
"${upload_script}"
finish_stage
current_stage="complete"
current_stage_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
write_stage_state "ok" "${current_stage}" "nightly upload completed successfully"
final_state_written=1
