#!/bin/sh
set -eu

# Run one POSIX-shell-friendly command, mirror stdout/stderr to files, and on failure upload
# the bundle to S3 with rclone.

usage() {
	echo "Usage: $0 <command> [args...]" >&2
}

slugify_path_component() {
	value="$(printf '%s' "${1:-}" | tr -c 'A-Za-z0-9._-' '-' | sed 's/^-*//; s/-*$//')"
	if [ -z "${value}" ]; then
		printf 'unknown'
		return 0
	fi
	printf '%s' "${value}"
}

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

	endpoint_url="${LOG_S3_ENDPOINT_URL:-${S3_ENDPOINT_URL:-https://s3-west.nrp-nautilus.io}}"
	config_path="${bundle_dir}/rclone.conf"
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

	remote_path="failurelogs:${bucket}/${prefix}/${resource_type_slug}/${namespace_slug}/${resource_name_slug}/${timestamp}"
	rclone copy "${bundle_dir}" "${remote_path}" --config "${config_path}" >/dev/null
}

# shellcheck disable=SC2329 # Called indirectly by the TERM/INT traps below.
persist_signal_bundle() {
    exit_code="$1"
    write_metadata "${bundle_dir}/metadata.env"
    if [ "${PERSIST_FAILURE_LOGS:-1}" != "0" ]; then
        upload_bundle || true
    fi
    exit "${exit_code}"
}

run_with_capture() {
	stdout_pipe="${bundle_dir}/stdout.pipe"
	stderr_pipe="${bundle_dir}/stderr.pipe"
	stdout_log="${bundle_dir}/stdout.log"
	stderr_log="${bundle_dir}/stderr.log"

	if command -v mkfifo >/dev/null 2>&1 && command -v tee >/dev/null 2>&1; then
		mkfifo "${stdout_pipe}" "${stderr_pipe}"
		tee "${stdout_log}" <"${stdout_pipe}" &
		stdout_pid=$!
		tee "${stderr_log}" <"${stderr_pipe}" >&2 &
		stderr_pid=$!
		set +e
		"$@" >"${stdout_pipe}" 2>"${stderr_pipe}"
		exit_code=$?
		set -e
		wait "${stdout_pid}" || true
		wait "${stderr_pid}" || true
		rm -f "${stdout_pipe}" "${stderr_pipe}"
		return 0
	fi

	set +e
	"$@" >"${stdout_log}" 2>"${stderr_log}"
	exit_code=$?
	set -e
	cat "${stdout_log}"
	cat "${stderr_log}" >&2
}

if [ "$#" -eq 0 ]; then
	usage
	exit 2
fi

namespace="${POD_NAMESPACE:-${NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}}"
resource_type="${RESOURCE_TYPE:-job}"
resource_name="${RESOURCE_NAME:-${JOB_NAME:-${POD_NAME:-unknown}}}"
bucket="${LOG_S3_BUCKET:-ihv-cenic}"
prefix="$(printf '%s' "${LOG_S3_PREFIX:-_logs}" | sed 's#^/*##; s#/*$##')"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
resource_type_slug="$(slugify_path_component "${resource_type}")"
namespace_slug="$(slugify_path_component "${namespace}")"
resource_name_slug="$(slugify_path_component "${resource_name}")"
bundle_parent="${LOG_CAPTURE_DIR:-${TMPDIR:-/tmp}}"
bundle_dir="$(mktemp -d "${bundle_parent%/}/ihv-rclone-failure.XXXXXX")"
exit_code=0

trap 'persist_signal_bundle 143' TERM
trap 'persist_signal_bundle 130' INT

write_command "${bundle_dir}/command.txt" "$@"
run_with_capture "$@"
write_metadata "${bundle_dir}/metadata.env"

if [ "${exit_code}" -ne 0 ] && [ "${PERSIST_FAILURE_LOGS:-1}" != "0" ]; then
	upload_bundle || true
fi

exit "${exit_code}"
