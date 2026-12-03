#!/bin/sh
set -eu

# Run one POSIX-shell-friendly command, mirror stdout/stderr to files, and on failure upload
# the bundle to S3 with rclone plus an optional SMTP alert.

usage() {
	echo "Usage: $0 <command> [args...]" >&2
}

script_dir="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"

# shellcheck source=./failure_logging_path_common.sh
. "${script_dir}/failure_logging_path_common.sh"

write_metadata() {
	metadata_path="$1"
	{
		printf 'namespace=%s\n' "${namespace}"
		printf 'resource_type=%s\n' "${resource_type}"
		printf 'resource_name=%s\n' "${resource_name}"
		printf 'exit_code=%s\n' "${exit_code}"
		printf 'timestamp=%s\n' "${timestamp}"
		printf 'bucket=%s\n' "${bucket}"
		printf 'prefix=%s\n' "${prefix}"
	} >"${metadata_path}"
}

write_command() {
	command_path="$1"
	shift
	: >"${command_path}"
	for arg in "$@"; do
		printf '%s\n' "${arg}" >>"${command_path}"
	done
}

upload_bundle() {
	if ! command -v rclone >/dev/null 2>&1; then
		echo "WARNING: rclone not found; skipping failure bundle upload" >&2
		return 0
	fi
	if [ -z "${AWS_ACCESS_KEY_ID:-}" ] || [ -z "${AWS_SECRET_ACCESS_KEY:-}" ]; then
		echo "WARNING: missing S3 credentials; skipping failure bundle upload" >&2
		return 0
	fi

    endpoint_url="${LOG_S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}"
    config_path="$(mktemp "${bundle_parent%/}/ihv-rclone-config.XXXXXX")"
	cat >"${config_path}" <<EOF
[failurelogs]
type = s3
provider = Other
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
endpoint = ${endpoint_url}
acl = private
no_check_bucket = true
EOF

    remote_path="failurelogs:${bucket}/${object_prefix}"
    # The limit keeps the upload inside the Pod grace. A stalled upload ends with KILL.
    upload_limit="$(seconds_or_default "${FAILURE_LOG_UPLOAD_LIMIT_SECONDS:-}" 30)"
    rclone copy "${bundle_dir}" "${remote_path}" --config "${config_path}" >/dev/null &
    wait_with_limit "${upload_limit}" "$!"
    upload_status="${wait_status}"
    rm -f "${config_path}"
    if [ "${upload_status}" -eq 137 ]; then
        echo "WARNING: stopped the failure bundle upload after ${upload_limit} seconds" >&2
    fi
    return "${upload_status}"
}

send_failure_alert() {
    failure_log_send_wrapped_command_alert_if_enabled \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}" \
        "${exit_code}" \
        "${bundle_dir}/stderr.log"
}

record_ok_alert() {
    failure_log_record_wrapped_command_ok_if_enabled \
        "${resource_type}" \
        "${resource_name}" \
        "${namespace}"
}

# seconds_or_default prints $1 if it has 1 to 5 digits, and otherwise prints $2.
seconds_or_default() {
    case "$1" in
        '' | *[!0-9]* | ??????*) printf '%s\n' "$2" ;;
        *) printf '%s\n' "$1" ;;
    esac
}

# wait_with_limit waits for the given processes and sends KILL to any that still run after
# $1 seconds. It sets wait_status to the last nonzero status, or 0. The watchdog writes
# nothing, so its leftover sleep holds no output open. The watchdog itself gets KILL, because
# on the signal path it starts with TERM ignored.
wait_with_limit() {
    limit="$1"
    shift
    (
        sleep "${limit}" && kill -KILL "$@" 2>/dev/null
    ) >/dev/null 2>&1 &
    limit_pid=$!
    wait_status=0
    # BusyBox ash prints "Killed" when wait returns for a process that the watchdog killed.
    for pid in "$@"; do
        wait "${pid}" 2>/dev/null || wait_status=$?
    done
    kill -KILL "${limit_pid}" 2>/dev/null || true
}

# stop_child forwards TERM to the running command and waits up to
# FAILURE_LOG_TERM_GRACE_SECONDS for it. The grace is 10 if the value is empty, is not digits,
# or has more than 5 digits. It then gives the tee readers output_reader_wait_seconds to write
# the last output, so the log files stop changing before the upload.
stop_child() {
    grace="$(seconds_or_default "${FAILURE_LOG_TERM_GRACE_SECONDS:-}" 10)"
    if [ -n "${child_pid}" ] && kill -TERM "${child_pid}" 2>/dev/null; then
        wait_with_limit "${grace}" "${child_pid}"
    fi
    child_pid=""
    if [ -n "${stdout_pid}" ]; then
        wait_with_limit "${output_reader_wait_seconds}" "${stdout_pid}" "${stderr_pid}"
    fi
}

# shellcheck disable=SC2329 # Called indirectly by the TERM/INT traps below.
persist_signal_bundle() {
    # Ignore later signals. Otherwise dash and BusyBox ash run this trap again after the
    # current command, which can upload the bundle or send the alert a second time.
    trap '' TERM INT
    exit_code="$1"
    stop_child
    finish
}

# finish writes the metadata. After a failure it uploads the bundle and sends the alert, and
# after a success it records the ok state. It then exits with the command's status.
finish() {
    # rclone cannot copy a FIFO, so remove the output pipes before the upload.
    rm -f "${stdout_pipe}" "${stderr_pipe}"
    write_metadata "${bundle_dir}/metadata.env"
    if [ "${exit_code}" -ne 0 ] && [ "${PERSIST_FAILURE_LOGS:-1}" != "0" ]; then
        upload_bundle || true
    fi
    if [ "${exit_code}" -ne 0 ]; then
        send_failure_alert
    else
        record_ok_alert
    fi
    exit "${exit_code}"
}

# run_child starts the command in the background, so a TERM trap runs at once instead of
# after the command, and waits for it. With FAILURE_LOG_HIDE_S3_KEYS=1 the command runs without
# the S3 keys, which only the upload needs. The exec keeps the command's PID for the TERM
# forwarding. Args: stdout target, stderr target, command.
run_child() {
	child_stdout="$1"
	child_stderr="$2"
	shift 2
	(
		if [ "${FAILURE_LOG_HIDE_S3_KEYS:-0}" = "1" ]; then
			unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
		fi
		exec "$@"
	) <&3 3<&- >"${child_stdout}" 2>"${child_stderr}" &
	child_pid=$!
	set +e
	wait "${child_pid}"
	exit_code=$?
	set -e
	child_pid=""
}

run_with_capture() {
	stdout_log="${bundle_dir}/stdout.log"
	stderr_log="${bundle_dir}/stderr.log"

	if command -v mkfifo >/dev/null 2>&1 && command -v tee >/dev/null 2>&1; then
		mkfifo "${stdout_pipe}" "${stderr_pipe}"
		tee "${stdout_log}" <"${stdout_pipe}" &
		stdout_pid=$!
		tee "${stderr_log}" <"${stderr_pipe}" >&2 &
		stderr_pid=$!
		run_child "${stdout_pipe}" "${stderr_pipe}" "$@"
		wait "${stdout_pid}" || true
		wait "${stderr_pid}" || true
		stdout_pid=""
		stderr_pid=""
		return 0
	fi

	run_child "${stdout_log}" "${stderr_log}" "$@"
	cat "${stdout_log}"
	cat "${stderr_log}" >&2
}

if [ "$#" -eq 0 ]; then
	usage
	exit 2
fi

namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}"
resource_type="${RESOURCE_TYPE:-job}"
resource_name="${RESOURCE_NAME:-${POD_NAME:-unknown}}"
bucket="${LOG_S3_BUCKET:-ihv-cenic}"
prefix="$(failure_log_normalize_prefix "${LOG_S3_PREFIX:-_logs}")"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
object_prefix="$(failure_log_object_prefix "${prefix}" "${resource_type}" "${namespace}" "${resource_name}" "${timestamp}")"
bundle_parent="${LOG_CAPTURE_DIR:-${TMPDIR:-/tmp}}"
bundle_dir="$(mktemp -d "${bundle_parent%/}/ihv-rclone-failure.XXXXXX")"
stdout_pipe="${bundle_dir}/stdout.pipe"
stderr_pipe="${bundle_dir}/stderr.pipe"
exit_code=0
child_pid=""
stdout_pid=""
stderr_pid=""
output_reader_wait_seconds=2
# Keep the wrapper's stdin for the command, which a background command would otherwise lose.
# A closed stdin becomes /dev/null, because a failed exec redirection would end the wrapper.
if { true 3<&0; } 2>/dev/null; then
	exec 3<&0
else
	exec 3</dev/null
fi

trap 'persist_signal_bundle 143' TERM
trap 'persist_signal_bundle 130' INT

write_command "${bundle_dir}/command.txt" "$@"
run_with_capture "$@"
finish
