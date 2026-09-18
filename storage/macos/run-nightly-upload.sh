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
#   LOCAL_DIR                - directory to upload (default: /Volumes/ihv-studio-ext/IHV-UPLOAD)
#   S3_BUCKET                - bucket name (default: ihv-cenic)
#   S3_ENDPOINT_URL          - Ceph endpoint (default: https://s3-west.nrp-nautilus.io)
#   AWS_ACCESS_KEY_ID        - S3 access key (required)
#   AWS_SECRET_ACCESS_KEY    - S3 secret key (required)
#   S3_PREFIX                - optional destination prefix inside the bucket
#                              (default: IHV_UPLOAD)
#   SORTED_LOCAL_DIR          - canonical sorted source
#                               (default: /Volumes/ihv-studio-ext/IHV/SORTED)
#   SORTED_S3_PREFIX          - canonical sorted destination (default: IHV/SORTED)
#   PREUPLOAD_RECONCILE      - set to 0 to skip the local quarantine/alignment pass
#   PREUPLOAD_RECONCILE_REQUIRED - set to 0 only to allow upload when the sorting-copy report
#                                  is unavailable (default: 1 for this nightly wrapper)
#   IHV_PYTHON               - Python interpreter for the reconcile module (must be Python 3.11+)
#   NIGHTLY_UPLOAD_STATE_FILE - internal-disk state read by the minute-level Mac watchdog
#                               (default: ~/Library/Application Support/IHV/nightly-upload-state.json)
#   NIGHTLY_UPLOAD_DISABLE_CAFFEINATE - set to 1 only for isolated tests; normal runs prevent
#                                       external-disk idle for the wrapper's complete lifetime
#   IHV_MEDIA_OPERATION_LOCK_* - shared S3 lock location and timing; reports use the same values
#   IHV_LOCAL_MEDIA_OPERATION_LOCK_* - local external-tree lock shared with the bisync wrapper
#   NIGHTLY_UPLOAD_FULL_AUDIT - 0 or 1 override; default is Sunday in Pacific time
#   DELETE_REMOVED           - forced to 0; nightly backups never delete S3 objects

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
lock_module_path="${payload_root}/storage/scripts/s3_operation_lock.py"
local_lock_module_path="${payload_root}/storage/scripts/local_operation_lock.py"

python_cmd=""
for candidate in "${IHV_PYTHON:-}" "${here}/upload-venv/bin/python3" /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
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
if [[ ! -f "${lock_module_path}" ]]; then
    echo "shared operation lock module not found: ${lock_module_path}" >&2
    exit 1
fi
if [[ ! -f "${local_lock_module_path}" ]]; then
    echo "local operation lock module not found: ${local_lock_module_path}" >&2
    exit 1
fi

export PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"
# Freeze the launch-day decision before either lock wait, including the local-lock re-exec.
if [[ -z "${NIGHTLY_UPLOAD_FULL_AUDIT:-}" ]]; then
    NIGHTLY_UPLOAD_FULL_AUDIT="$("${python_cmd}" -m storage.scripts.nightly_upload_policy)"
fi
case "${NIGHTLY_UPLOAD_FULL_AUDIT}" in
    0|1) export NIGHTLY_UPLOAD_FULL_AUDIT ;;
    *) echo "NIGHTLY_UPLOAD_FULL_AUDIT must be 0 or 1." >&2; exit 2 ;;
esac
if [[ "${IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD:-0}" != "1" ]]; then
    exec "${python_cmd}" -m storage.scripts.local_operation_lock \
        --lock-file "${IHV_LOCAL_MEDIA_OPERATION_LOCK_FILE:-${HOME}/Library/Application Support/IHV/media-tree-operation.lock}" \
        --operation "nightly-upload" \
        --wait-seconds "${IHV_LOCAL_MEDIA_OPERATION_LOCK_WAIT_SECONDS:-21600}" \
        --poll-seconds "${IHV_LOCAL_MEDIA_OPERATION_LOCK_POLL_SECONDS:-15}" \
        -- "$0" "$@"
fi

state_file="${NIGHTLY_UPLOAD_STATE_FILE:-${HOME}/Library/Application Support/IHV/nightly-upload-state.json}"
run_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
current_stage="startup"
current_stage_started_at="${run_started_at}"
final_state_written=0
caffeinate_pid=""
coordination_token=""
coordination_bucket="${IHV_MEDIA_OPERATION_LOCK_BUCKET:-${S3_BUCKET:-ihv-cenic}}"
coordination_key="${IHV_MEDIA_OPERATION_LOCK_KEY:-IHV_UPLOAD/_coordination/media-inventory.lock}"
coordination_endpoint="${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"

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

release_coordination_lock() {
    [[ -n "${coordination_token}" ]] || return 0
    "${python_cmd}" -m storage.scripts.s3_operation_lock release \
        --bucket "${coordination_bucket}" \
        --key "${coordination_key}" \
        --endpoint-url "${coordination_endpoint}" \
        --token "${coordination_token}"
    coordination_token=""
}

cleanup() {
    local exit_code=$?

    # A shell signal can leave a child writer alive. Only confirmed successful completion
    # releases the durable S3 claim; failure recovery must first verify writer termination.
    # The audit starts after all writers finish and cannot mutate media, so it can release too.
    if [[ "${exit_code}" -eq 0 && "${final_state_written}" -eq 1 ]] || \
        [[ "${current_stage}" == "checksum-audit" ]]; then
        release_coordination_lock
    elif [[ -n "${coordination_token}" ]]; then
        echo "Retained inventory lock ${coordination_token}; verify all writers stopped before release." >&2
    fi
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
# Allow the 13-hour production report lease to expire, plus one hour of queue margin.
begin_stage "coordination-wait" "waiting for sorted and unsorted media reports"
coordination_token="$(
    "${python_cmd}" -m storage.scripts.s3_operation_lock acquire \
        --bucket "${coordination_bucket}" \
        --key "${coordination_key}" \
        --endpoint-url "${coordination_endpoint}" \
        --operation "nightly-upload" \
        --owner "$(hostname):$$:${run_started_at}" \
        --wait-seconds "${IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS:-50400}" \
        --lease-seconds "${IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS:-129600}" \
        --hold-until-release \
        --poll-seconds "${IHV_MEDIA_OPERATION_LOCK_POLL_SECONDS:-15}"
)"
finish_stage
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
# Nightly backup is additive. Local absence is not deletion authority for S3 because files may
# have been written through another field machine or an operator-facing mount.
export DELETE_REMOVED=0
begin_stage "upload" "copying raw and sorted external-storage trees to S3"
UPLOAD_MODE=copy "${upload_script}"
finish_stage
if [[ "${NIGHTLY_UPLOAD_FULL_AUDIT}" == "1" ]]; then
    begin_stage "checksum-audit" "comparing complete local and S3 contents without repairs"
    UPLOAD_MODE=audit "${upload_script}"
    finish_stage
fi
release_coordination_lock
current_stage="complete"
current_stage_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
write_stage_state "ok" "${current_stage}" "nightly upload completed successfully"
final_state_written=1
