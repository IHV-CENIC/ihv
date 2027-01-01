#!/usr/bin/env bash
# Nightly backup: reconcile the local mirror, then upload the local backup volume to S3.
#
# Called by the com.ihv.nightly-upload LaunchAgent at 02:00 daily.
# Credentials and path configuration are sourced from ~/.config/ihv/upload.env.
# This wrapper exists so launchd can execute one stable script while the reconcile and upload
# logic stay in the shared operator-facing CLIs under storage/scripts/.
# The canonical installer stages the wrapper, uploader, and storage package together under
# ~/Library/Scripts/ihv. For a manual checkout upload, invoke
# storage/scripts/nightly_upload/upload_ihv_data.sh.
#
# Usage:
#   launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
#
# Exit codes:
#   1: The shared uploader cannot be found or the delegated upload exits non-zero.
#   2: NIGHTLY_UPLOAD_ATTEMPTS or NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS is not valid.
#   The last failed upload attempt gives its own exit code; a signal gives 128 plus its number.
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
#   NIGHTLY_UPLOAD_ATTEMPTS  - upload attempts in one run (default: 3)
#   NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS - waits before the second and later attempts
#                                       (default: "1200 3600"; the last one repeats)
#   NIGHTLY_UPLOAD_WRITER_GROUP_FILE - records the process group of the running upload
#                               (default: ~/Library/Application Support/IHV/nightly-upload-writer-group)
#   IHV_MEDIA_OPERATION_LOCK_* - shared S3 lock location and timing; reports use the same values
#   IHV_LOCAL_MEDIA_OPERATION_LOCK_* - local external-tree lock shared with the bisync wrapper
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
reconcile_module_path="${payload_root}/storage/scripts/preupload/reconcile_backup_before_upload.py"
state_module_path="${payload_root}/storage/scripts/nightly_upload/nightly_upload_state.py"
lock_module_path="${payload_root}/storage/scripts/locks/s3_operation_lock.py"
local_lock_module_path="${payload_root}/storage/scripts/locks/local_operation_lock.py"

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
if [[ "${IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD:-0}" != "1" ]]; then
    exec "${python_cmd}" -m storage.scripts.locks.local_operation_lock \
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
writer_group_file="${NIGHTLY_UPLOAD_WRITER_GROUP_FILE:-${HOME}/Library/Application Support/IHV/nightly-upload-writer-group}"
upload_attempts="${NIGHTLY_UPLOAD_ATTEMPTS:-3}"
upload_retry_waits="${NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS:-1200 3600}"
upload_pgid=""
signal_received=""
read -r -a retry_waits <<<"${upload_retry_waits}"
if [[ ! "${upload_attempts}" =~ ^[1-9][0-9]*$ || "${#retry_waits[@]}" -eq 0 ]]; then
    echo "NIGHTLY_UPLOAD_ATTEMPTS and NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS must be set." >&2
    exit 2
fi
for wait_seconds in "${retry_waits[@]}"; do
    if [[ ! "${wait_seconds}" =~ ^[0-9]+$ ]]; then
        echo "NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS must hold whole seconds." >&2
        exit 2
    fi
done

write_stage_state() {
    local status="$1"
    local stage="$2"
    local reason="$3"

    "${python_cmd}" -m storage.scripts.nightly_upload.nightly_upload_state \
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
    "${python_cmd}" -m storage.scripts.locks.s3_operation_lock release \
        --bucket "${coordination_bucket}" \
        --key "${coordination_key}" \
        --endpoint-url "${coordination_endpoint}" \
        --token "${coordination_token}"
    coordination_token=""
}

# The upload runs in its own process group. A member of that group that outlives the upload
# process is a writer that can still change S3.
upload_group_alive() {
    [[ -n "${upload_pgid}" ]] && kill -0 -- "-${upload_pgid}" 2>/dev/null
}

# Run one upload attempt in its own process group, so that a stop request reaches each of its
# writers and the wrapper can see whether any of them outlived it.
run_upload_attempt() {
    local status=0
    set -m
    UPLOAD_MODE=copy "${upload_script}" </dev/null &
    upload_pgid=$!
    set +m
    mkdir -p "$(dirname "${writer_group_file}")"
    printf '%s\n' "${upload_pgid}" >"${writer_group_file}"
    wait "${upload_pgid}" || status=$?
    if ! upload_group_alive; then
        rm -f "${writer_group_file}"
    fi
    return "${status}"
}

# A stop request goes to the upload too. The run then keeps its claim, because a writer may
# still stop later than this shell.
stop_on_signal() {
    signal_received="$1"
    if upload_group_alive; then
        kill -s "$1" -- "-${upload_pgid}" 2>/dev/null || true
    fi
    exit "$2"
}

# A claim of an earlier run on this host can outlive that run, for example after a power loss.
# Reclaim it only when no writer of that run can remain: the upload process group that it
# recorded is gone, and the lock module confirms that its owner process is gone too.
reclaim_abandoned_claims() {
    local group=""
    if [[ -f "${writer_group_file}" ]]; then
        group="$(cat "${writer_group_file}")"
    fi
    if [[ "${group}" =~ ^[0-9]+$ ]] && kill -0 -- "-${group}" 2>/dev/null; then
        echo "Upload process group ${group} of an earlier run still runs; no claim is reclaimed." >&2
        return 0
    fi
    rm -f "${writer_group_file}"
    "${python_cmd}" -m storage.scripts.locks.s3_operation_lock reclaim \
        --bucket "${coordination_bucket}" \
        --key "${coordination_key}" \
        --endpoint-url "${coordination_endpoint}" \
        --operation "nightly-upload" \
        --owner-host "$(hostname)" ||
        echo "Reclaim of abandoned claims failed; the queue wait decides." >&2
}

cleanup() {
    local exit_code=$?
    local token="${coordination_token}"
    local kept=""
    local reason=""

    # Release the claim after any ordinary end. Keep it when a writer may still run: a signal
    # stopped this run, or a member of the upload process group outlived the upload.
    if [[ -n "${token}" ]]; then
        if [[ -n "${signal_received}" ]]; then
            kept="a ${signal_received} signal stopped the run"
        elif upload_group_alive; then
            kept="process group ${upload_pgid} of the upload still runs"
        elif ! release_coordination_lock; then
            kept="its release failed"
        fi
        if [[ -n "${kept}" ]]; then
            echo "Retained inventory lock ${token}: ${kept}; verify all writers stopped before release." >&2
        fi
    fi
    if [[ "${exit_code}" -ne 0 && "${final_state_written}" -eq 0 ]]; then
        reason="nightly upload exited ${exit_code} during ${current_stage}"
        if [[ -n "${kept}" ]]; then
            reason="${reason}; kept inventory lock ${token} because ${kept}"
        fi
        write_stage_state "failing" "${current_stage}" "${reason}" || true
    fi
    if [[ -n "${caffeinate_pid}" ]]; then
        kill "${caffeinate_pid}" 2>/dev/null || true
        wait "${caffeinate_pid}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'stop_on_signal TERM 143' TERM
trap 'stop_on_signal INT 130' INT
trap 'stop_on_signal HUP 129' HUP

echo "=== IHV nightly upload: ${run_started_at} ===" >&2
if [[ "${NIGHTLY_UPLOAD_DISABLE_CAFFEINATE:-0}" != "1" && -x /usr/bin/caffeinate ]]; then
    /usr/bin/caffeinate -m -w "$$" &
    caffeinate_pid=$!
    echo "External-disk idle prevention active for nightly upload (pid ${caffeinate_pid})." >&2
fi
# Allow the 13-hour production report lease to expire, plus one hour of queue margin.
begin_stage "coordination-wait" "waiting for sorted and unsorted media reports"
reclaim_abandoned_claims
coordination_token="$(
    "${python_cmd}" -m storage.scripts.locks.s3_operation_lock acquire \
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
        "${python_cmd}" -m storage.scripts.preupload.reconcile_backup_before_upload
    finish_stage
fi
# Nightly backup is additive. Local absence is not deletion authority for S3 because files may
# have been written through another field machine or an operator-facing mount.
export DELETE_REMOVED=0
# A failed attempt that left no writer runs again after a wait, while this run keeps its claim.
# Only the last failure writes the failing state that the Mac watchdog reports. An attempt that
# a signal stopped, or that left a writer, ends the run at once.
attempt=1
while true; do
    begin_stage "upload" \
        "copying raw and sorted external-storage trees to S3, attempt ${attempt} of ${upload_attempts}"
    upload_status=0
    run_upload_attempt || upload_status=$?
    if [[ "${upload_status}" -eq 0 ]]; then
        break
    fi
    if upload_group_alive; then
        echo "Upload attempt ${attempt} exited ${upload_status} and left process group ${upload_pgid} running." >&2
        exit "${upload_status}"
    fi
    if [[ "${upload_status}" -ge 128 || "${attempt}" -ge "${upload_attempts}" ]]; then
        exit "${upload_status}"
    fi
    wait_index=$((attempt - 1))
    if [[ "${wait_index}" -ge "${#retry_waits[@]}" ]]; then
        wait_index=$((${#retry_waits[@]} - 1))
    fi
    wait_seconds="${retry_waits[${wait_index}]}"
    begin_stage "upload-retry-wait" \
        "upload attempt ${attempt} of ${upload_attempts} exited ${upload_status}; next attempt in ${wait_seconds} s"
    sleep "${wait_seconds}" &
    wait "$!"
    attempt=$((attempt + 1))
done
finish_stage
release_coordination_lock
current_stage="complete"
current_stage_started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
write_stage_state "ok" "${current_stage}" "nightly upload completed successfully"
final_state_written=1
