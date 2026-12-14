#!/usr/bin/env bash
# Independent read-only audit. It never takes the media inventory or media-tree writer lock.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"
if [[ -f "${HOME}/.config/ihv/upload.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "${HOME}/.config/ihv/upload.env"
    set +a
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}"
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
    echo "Python 3.11+ is required for checksum audit state." >&2
    exit 1
fi
# Serialize only audits. This distinct file cannot block nightly uploads or ODM publication.
if [[ "${CHECKSUM_AUDIT_LOCK_HELD:-0}" != "1" ]]; then
    export CHECKSUM_AUDIT_LOCK_HELD=1
    exec "${python_cmd}" -m storage.scripts.locks.local_operation_lock \
        --lock-file "${HOME}/Library/Application Support/IHV/checksum-audit.lock" \
        --operation "checksum-audit" --wait-seconds 1 -- "$0" "$@"
fi
state_file="${CHECKSUM_AUDIT_STATE_FILE:-${HOME}/Library/Application Support/IHV/checksum-audit-state.json}"
started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
caffeinate_pid=""
write_state() {
    "${python_cmd}" -m storage.scripts.nightly_upload.nightly_upload_state \
        --state-file "${state_file}" --status "$1" --stage checksum-audit \
        --run-started-at "${started_at}" --stage-started-at "${started_at}" \
        --pid "$$" --reason "$2"
}
cleanup() {
    local result=$?
    if [[ "${result}" -eq 0 ]]; then
        write_state ok "Read-only checksum audit completed."
    else
        write_state failing "Checksum audit exited ${result}; inspect its separate report."
    fi
    if [[ -n "${caffeinate_pid}" ]]; then
        kill "${caffeinate_pid}" 2>/dev/null || true
        wait "${caffeinate_pid}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [[ "${CHECKSUM_AUDIT_DISABLE_CAFFEINATE:-0}" != "1" && -x /usr/bin/caffeinate ]]; then
    /usr/bin/caffeinate -m -w "$$" &
    caffeinate_pid=$!
fi
write_state running "Comparing local and S3 contents without repairs or writer locks."
UPLOAD_MODE=audit DELETE_REMOVED=0 "${here}/upload_ihv_data.sh"
