#!/usr/bin/env bash
set -euo pipefail

# Mount Nautilus Ceph S3 locally with one operator-facing entrypoint.
# Backend-specific mount execution lives in sourced helpers so the CLI, defaults, and backend
# selection stay centralized here.
# - macOS: uses rclone + macFUSE
# - Linux: defaults to s3fs for root mounts (rclone for import/export)
#
# This script owns only the user-facing CLI and backend-selection policy. The heavy lifting stays
# in the sourced rclone/s3fs helpers so platform-specific mount behavior can evolve without
# duplicating the argument parsing and default logic.
#
# Required env vars (loaded from configs/storage.yaml by default):
#   S3_BUCKET
#   AWS_ACCESS_KEY_ID
#   AWS_SECRET_ACCESS_KEY
#
# Optional env vars:
#   S3_ENDPOINT_URL   (default: https://s3-west.nrp-nautilus.io)
#   RCLONE_BIN        (default: rclone)
#   RCLONE_DAEMON     (default: 1)
#   RCLONE_LOG_LEVEL  (default: INFO)
#   RCLONE_DIR_CACHE_TIME (default: 15m)
#   RCLONE_ATTR_TIMEOUT   (default: 1m)
#
# Root mode options:
#   MOUNT_POINT       (default: /Volumes/<S3_BUCKET> on macOS; ~/mnt/<S3_BUCKET> on Linux)
#   MOUNT_VOLNAME     (macOS only; default: S3_BUCKET for root mode)
#   MOUNT_IMPORT_VOLNAME (macOS only; default: <S3_BUCKET>-import)
#   MOUNT_EXPORT_VOLNAME (macOS only; default: <S3_BUCKET>-export)
#   S3FS_OPTS         (s3fs only; default includes aggressive stat/object caching)
#
# Import/export mode options:
#   S3_PREFIX_IN
#   S3_PREFIX_OUT
#   MOUNT_ROOT        (default: /Volumes/<S3_BUCKET> on macOS; ~/mnt/<S3_BUCKET> on Linux)
#   MOUNT_IMPORT      (default: $MOUNT_ROOT/import)
#   MOUNT_EXPORT      (default: $MOUNT_ROOT/export)
#   IMPORT_READONLY   (default: 1)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/common.sh
source "${root}/splat/scripts/common.sh"
# shellcheck source=./mount_s3_rclone.sh
source "${here}/mount_s3_rclone.sh"
# shellcheck source=./mount_s3_s3fs.sh
source "${here}/mount_s3_s3fs.sh"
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
	--use-rclone                Force rclone even for root mounts
	--use-s3fs                  Force s3fs (root mode, Linux only)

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

parse_args() {
	# Parse CLI flags into environment-style variables so the backend helpers can stay shell-library
	# friendly and use the same variables regardless of whether values came from YAML, env, or CLI.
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
			--use-rclone)
				use_rclone=1
				shift
				;;
			--use-s3fs)
				use_s3fs=1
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
}

apply_mount_defaults() {
	: "${S3_ENDPOINT_URL:=https://s3-west.nrp-nautilus.io}"
	: "${RCLONE_DAEMON:=1}"
	: "${RCLONE_LOG_LEVEL:=INFO}"
	: "${RCLONE_DIR_CACHE_TIME:=15m}"
	: "${RCLONE_ATTR_TIMEOUT:=1m}"
}

validate_mount_mode() {
	case "${mode}" in
		root|import-export)
			;;
		*)
			echo "ERROR: Unsupported mount mode: ${mode}" >&2
			usage >&2
			exit 2
			;;
	esac
}

validate_backend_request() {
	if [[ -n "${use_s3fs}" && "${mode}" != "root" ]]; then
		echo "ERROR: --use-s3fs is supported only for --mode root." >&2
		exit 2
	fi

	if [[ -n "${use_s3fs}" && "$OSTYPE" == "darwin"* ]]; then
		echo "ERROR: --use-s3fs is supported only on Linux." >&2
		exit 2
	fi

	if [[ -n "${use_s3fs}" && -n "${use_rclone}" ]]; then
		echo "ERROR: --use-s3fs and --use-rclone are mutually exclusive." >&2
		exit 2
	fi
}

select_mount_backend() {
	# macOS mounts are standardized on the maintained rclone + macFUSE path in this repo.
	if [[ "$OSTYPE" == "darwin"* ]]; then
		use_rclone=1
	fi

	# Prefix-scoped import/export mounts are only implemented via rclone; s3fs is reserved for
	# whole-bucket Linux root mounts.
	if [[ "${mode}" == "import-export" ]]; then
		use_rclone=1
	fi

	if [[ -z "${use_rclone}" && -z "${use_s3fs}" ]]; then
		# On Linux root mounts, prefer s3fs when available for the whole-bucket workflow and fall
		# back to rclone otherwise so both platforms still share one entrypoint.
		if [[ "${mode}" == "root" && "$OSTYPE" != "darwin"* ]] && command -v s3fs >/dev/null 2>&1; then
			use_s3fs=1
		else
			use_rclone=1
		fi
	fi
}

main() {
	parse_args "$@"
	apply_mount_defaults
	validate_mount_mode

	require S3_BUCKET
	require AWS_ACCESS_KEY_ID
	require AWS_SECRET_ACCESS_KEY

	validate_backend_request
	select_mount_backend

	if [[ -n "${use_rclone}" ]]; then
		# rclone handles both the whole-bucket and import/export workflows, and is the only supported
		# backend on macOS in this repo.
		mount_with_rclone "${mode}"
		return 0
	fi

	# Reaching this branch means Linux root-mount mode chose the s3fs path explicitly or by default.
	mount_root_with_s3fs
}

mode="root"
use_rclone=""
use_s3fs=""

main "$@"
