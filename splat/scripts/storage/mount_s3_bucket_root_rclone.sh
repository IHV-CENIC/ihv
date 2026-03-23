#!/usr/bin/env bash
set -euo pipefail

# Mount Nautilus Ceph S3 locally with rclone.
#
# This is useful when you want to traverse multiple prefixes (e.g. BLOCKS/, exports/, etc)
# rather than mounting a single import/export prefix. This script also implements the
# import/export dual-mount mode that the thinner wrapper scripts delegate to.
#
# Required env vars (loaded from configs/storage.yaml by default):
#   S3_BUCKET
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL   (default: https://s3-west.nrp-nautilus.io)
#   MOUNT_POINT       (default: ~/mnt/ihv-cenic)
#   MOUNT_VOLNAME     (macOS only; default: S3_BUCKET for root mode)
#   MOUNT_IMPORT_VOLNAME (macOS only; default: <S3_BUCKET>-import)
#   MOUNT_EXPORT_VOLNAME (macOS only; default: <S3_BUCKET>-export)
#   RCLONE_BIN        (default: rclone)
#   RCLONE_DAEMON     (default: 1)
#   RCLONE_LOG_LEVEL  (default: INFO)
#   RCLONE_DIR_CACHE_TIME (default: 15m)
#   RCLONE_ATTR_TIMEOUT   (default: 1m)
#
# macOS notes:
# - `rclone mount` may not work with the Homebrew rclone build.
# - Install the official binary from https://rclone.org/downloads/ and set:
#     export RCLONE_BIN=$HOME/bin/rclone-official
# - Requires macFUSE: `brew install --cask macfuse` (reboot may be required)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../common.sh
source "${here}/../common.sh"
load_storage_config

usage() {
	cat <<EOF
Usage: $0 [--mode root|import-export] [options]

Modes:
	root            Mount entire bucket (default)
	import-export   Mount import/export prefixes

Common options (or env vars):
	--bucket <name>             (S3_BUCKET)
	--endpoint <url>            (S3_ENDPOINT_URL)
	--rclone-bin <path>         (RCLONE_BIN)
	--daemon <0|1>              (RCLONE_DAEMON)
	--log-level <level>         (RCLONE_LOG_LEVEL)

Root mode options:
	--mount-point <path>        (MOUNT_POINT)
	--volname <name>            (MOUNT_VOLNAME; macOS only)

Import/export mode options:
	--import-prefix <prefix>    (S3_PREFIX_IN)
	--export-prefix <prefix>    (S3_PREFIX_OUT)
	--mount-root <path>         (MOUNT_ROOT)
	--mount-import <path>       (MOUNT_IMPORT)
	--mount-export <path>       (MOUNT_EXPORT)
	--import-volname <name>     (MOUNT_IMPORT_VOLNAME; macOS only)
	--export-volname <name>     (MOUNT_EXPORT_VOLNAME; macOS only)
	--readonly-import           (IMPORT_READONLY=1)
	--readwrite-import          (IMPORT_READONLY=0)
EOF
}


resolve_rclone_bin() {
	: "${RCLONE_BIN:=}"
	if [[ -z "${RCLONE_BIN}" ]]; then
		if [[ -x "${HOME}/bin/rclone-official" ]]; then
			RCLONE_BIN="${HOME}/bin/rclone-official"
		elif [[ -x "/usr/local/bin/rclone" ]]; then
			RCLONE_BIN="/usr/local/bin/rclone"
		elif [[ -x "/opt/homebrew/bin/rclone" ]]; then
			RCLONE_BIN="/opt/homebrew/bin/rclone"
		else
			RCLONE_BIN="rclone"
		fi
	fi
}

write_rclone_config() {
	local config_path="$1"
	cat >"${config_path}" <<EOF
[nautilus]
type = s3
provider = Ceph
env_auth = false
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
endpoint = ${S3_ENDPOINT_URL}
force_path_style = true
acl = private
EOF
	chmod 600 "${config_path}"
}

mode="root"
while [[ $# -gt 0 ]]; do
	case "$1" in
		--mode)
			mode="$2"
			shift 2
			;;
		--root)
			mode="root"
			shift
			;;
		--import-export|--prefixes)
			mode="import-export"
			shift
			;;
		--bucket)
			S3_BUCKET="$2"
			shift 2
			;;
		--endpoint)
			S3_ENDPOINT_URL="$2"
			shift 2
			;;
		--rclone-bin)
			RCLONE_BIN="$2"
			shift 2
			;;
		--daemon)
			RCLONE_DAEMON="$2"
			shift 2
			;;
		--log-level)
			RCLONE_LOG_LEVEL="$2"
			shift 2
			;;
		--mount-point)
			MOUNT_POINT="$2"
			shift 2
			;;
		--volname)
			MOUNT_VOLNAME="$2"
			shift 2
			;;
		--mount-root)
			MOUNT_ROOT="$2"
			shift 2
			;;
		--mount-import)
			MOUNT_IMPORT="$2"
			shift 2
			;;
		--mount-export)
			MOUNT_EXPORT="$2"
			shift 2
			;;
		--import-volname)
			MOUNT_IMPORT_VOLNAME="$2"
			shift 2
			;;
		--export-volname)
			MOUNT_EXPORT_VOLNAME="$2"
			shift 2
			;;
		--import-prefix)
			S3_PREFIX_IN="$2"
			shift 2
			;;
		--export-prefix)
			S3_PREFIX_OUT="$2"
			shift 2
			;;
		--readonly-import)
			IMPORT_READONLY=1
			shift
			;;
		--readwrite-import)
			IMPORT_READONLY=0
			shift
			;;
		-h|--help)
			usage
			exit 0
			;;
		*)
			echo "Unknown option: $1" >&2
			usage >&2
			exit 2
			;;
	esac
done

: "${S3_ENDPOINT_URL:=https://s3-west.nrp-nautilus.io}"
: "${RCLONE_DAEMON:=1}"
: "${RCLONE_LOG_LEVEL:=INFO}"
: "${RCLONE_DIR_CACHE_TIME:=15m}"
: "${RCLONE_ATTR_TIMEOUT:=1m}"
resolve_rclone_bin

if ! command -v "${RCLONE_BIN}" >/dev/null 2>&1; then
	echo "ERROR: rclone not found: ${RCLONE_BIN}" >&2
	exit 2
fi

require S3_BUCKET
require AWS_ACCESS_KEY_ID
require AWS_SECRET_ACCESS_KEY

daemon_flags=()
if [[ "${RCLONE_DAEMON}" == "1" ]]; then
	daemon_flags=(--daemon)
fi

if [[ "${mode}" == "import-export" ]]; then
	: "${MOUNT_ROOT:=${HOME}/mnt/ihv-cenic}"
	: "${MOUNT_IMPORT:=${MOUNT_ROOT}/import}"
	: "${MOUNT_EXPORT:=${MOUNT_ROOT}/export}"
	: "${IMPORT_READONLY:=1}"

	mkdir -p "${MOUNT_IMPORT}" "${MOUNT_EXPORT}"

	# Normalize prefixes (strip leading slash)
	_prefix_in="${S3_PREFIX_IN:-}"
	_prefix_out="${S3_PREFIX_OUT:-}"
	_prefix_in="${_prefix_in#/}"
	_prefix_out="${_prefix_out#/}"

	if [[ -z "${_prefix_in}" ]]; then
		echo "ERROR: S3_PREFIX_IN is empty. For multi-source input, mount the bucket root instead," >&2
		echo "or set S3_PREFIX_IN to a single prefix. Example:" >&2
		echo "  export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/mini/images/" >&2
		exit 2
	fi

	require S3_PREFIX_OUT

	# Reuse the same config location as the prefix-mount helper.
	rclone_config="${MOUNT_ROOT}/.rclone.conf"
	write_rclone_config "${rclone_config}"

	common_mount_flags=(
		--dir-cache-time "${RCLONE_DIR_CACHE_TIME}"
		--attr-timeout "${RCLONE_ATTR_TIMEOUT}"
		--poll-interval 0
		--log-level "${RCLONE_LOG_LEVEL}"
	)

	import_volname_flags=()
	export_volname_flags=()
	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_IMPORT_VOLNAME:=${S3_BUCKET}-import}"
		: "${MOUNT_EXPORT_VOLNAME:=${S3_BUCKET}-export}"
		import_volname_flags=(--volname "${MOUNT_IMPORT_VOLNAME}")
		export_volname_flags=(--volname "${MOUNT_EXPORT_VOLNAME}")
	fi

	import_cache_flags=(--vfs-cache-mode full)
	export_cache_flags=(--vfs-cache-mode writes)

	if [[ "${IMPORT_READONLY}" == "1" ]]; then
		import_ro_flags=(--read-only)
	else
		import_ro_flags=()
	fi

	src_import="nautilus:${S3_BUCKET%/}/${_prefix_in%/}"
	src_export="nautilus:${S3_BUCKET%/}/${_prefix_out%/}"

	echo "Mounting import prefix:" >&2
	echo "  ${src_import}" >&2
	echo "  -> ${MOUNT_IMPORT}" >&2

	# shellcheck disable=SC2206
	mount_import_cmd=(
		"${RCLONE_BIN}" mount "${src_import}" "${MOUNT_IMPORT}"
		--config "${rclone_config}"
		"${common_mount_flags[@]}"
		"${import_cache_flags[@]}"
		"${import_ro_flags[@]}"
		"${import_volname_flags[@]}"
	)

	if [[ -n "${RCLONE_IMPORT_OPTS:-}" ]]; then
		# shellcheck disable=SC2206
		mount_import_cmd+=(${RCLONE_IMPORT_OPTS})
	fi

	mount_import_cmd+=("${daemon_flags[@]}")

	tmp_err_import="$(mktemp)"
	if ! "${mount_import_cmd[@]}" 2>"${tmp_err_import}"; then
		if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err_import}"; then
			echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
			echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
			echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
		fi
		cat "${tmp_err_import}" >&2
		rm -f "${tmp_err_import}"
		exit 1
	fi
	rm -f "${tmp_err_import}"

	echo "Mounting export prefix:" >&2
	echo "  ${src_export}" >&2
	echo "  -> ${MOUNT_EXPORT}" >&2

	# shellcheck disable=SC2206
	mount_export_cmd=(
		"${RCLONE_BIN}" mount "${src_export}" "${MOUNT_EXPORT}"
		--config "${rclone_config}"
		"${common_mount_flags[@]}"
		"${export_cache_flags[@]}"
		"${export_volname_flags[@]}"
	)

	if [[ -n "${RCLONE_EXPORT_OPTS:-}" ]]; then
		# shellcheck disable=SC2206
		mount_export_cmd+=(${RCLONE_EXPORT_OPTS})
	fi

	mount_export_cmd+=("${daemon_flags[@]}")

	tmp_err_export="$(mktemp)"
	if ! "${mount_export_cmd[@]}" 2>"${tmp_err_export}"; then
		if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err_export}"; then
			echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
			echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
			echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
		fi
		cat "${tmp_err_export}" >&2
		rm -f "${tmp_err_export}"
		exit 1
	fi
	rm -f "${tmp_err_export}"

	echo "" >&2
	echo "✓ Mounted." >&2
	echo "Import mounted at: ${MOUNT_IMPORT}" >&2
	echo "Export mounted at: ${MOUNT_EXPORT}" >&2
else
	: "${MOUNT_POINT:=${HOME}/mnt/ihv-cenic}"

	mkdir -p "${MOUNT_POINT}"

	# Reuse the same config location as the prefix-mount helper.
	rclone_config_dir="$(cd "$(dirname "${MOUNT_POINT}")" && pwd)"
	rclone_config="${rclone_config_dir}/.rclone.conf"
	write_rclone_config "${rclone_config}"

	src="nautilus:${S3_BUCKET%/}"

	root_volname_flags=()
	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_VOLNAME:=${S3_BUCKET}}"
		root_volname_flags=(--volname "${MOUNT_VOLNAME}")
	fi

	echo "Mounting bucket:" >&2
	echo "  ${src}" >&2
	echo "  -> ${MOUNT_POINT}" >&2

	tmp_err_root="$(mktemp)"
	if ! "${RCLONE_BIN}" mount "${src}" "${MOUNT_POINT}" \
		--config "${rclone_config}" \
		--vfs-cache-mode full \
		--dir-cache-time "${RCLONE_DIR_CACHE_TIME}" \
		--attr-timeout "${RCLONE_ATTR_TIMEOUT}" \
		--poll-interval 0 \
		--log-level "${RCLONE_LOG_LEVEL}" \
		"${root_volname_flags[@]}" \
		"${daemon_flags[@]}" 2>"${tmp_err_root}"; then
		if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err_root}"; then
			echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
			echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
			echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
		fi
		cat "${tmp_err_root}" >&2
		rm -f "${tmp_err_root}"
		exit 1
	fi
	rm -f "${tmp_err_root}"

	echo "✓ Mounted bucket at: ${MOUNT_POINT}" >&2
fi
