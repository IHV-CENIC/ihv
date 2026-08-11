#!/usr/bin/env bash

# Purpose: Provide root and import/export S3 mount policy plus rclone mode dispatch.
# Usage: Source after scene_identity.sh (for require); this library loads the direct rclone
#   runtime and shared mount-path owners used by mount_s3_local.sh.
# Environment: S3_BUCKET, S3_PREFIX_IN, S3_PREFIX_OUT, MOUNT_*, IMPORT_READONLY, and OSTYPE
#   select remote prefixes, local paths, read-only policy, and macOS volume labels.
# Inputs/outputs: Resolves canonical bucket/prefix remotes and prints mount destinations and
#   completion guidance while delegating config and command execution to the runtime owner.
# Side effects: Creates mount points, writes the current rclone config, and starts one root mount
#   or separate import/export mount processes.
# Exit behavior: Returns 2 for missing prefix configuration or unsupported modes and propagates
#   mount-point, config, and rclone failures from the runtime owner.

mount_s3_rclone_modes_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=./mount_s3_rclone_runtime.sh
source "${mount_s3_rclone_modes_dir}/mount_s3_rclone_runtime.sh"
# shellcheck source=./s3_mount_paths.sh
source "${mount_s3_rclone_modes_dir}/s3_mount_paths.sh"

# mount_import_export_with_rclone mounts S3_PREFIX_IN at MOUNT_IMPORT (read-only by default)
# and S3_PREFIX_OUT at MOUNT_EXPORT using separate rclone FUSE mount processes.
#
# The caller is expected to validate core bucket credentials before reaching this helper. This
# function owns only mount-path defaults, backend-specific input/output prefix checks, and the
# import/export cache and read-only policy. The shared runtime assembles the rclone command.
#
# Returns:
#   0: Both import and export prefixes were mounted successfully.
#   1: A mount path could not be created or an rclone mount command failed.
#   2: Required prefix inputs were missing or invalid for import/export mode.
mount_import_export_with_rclone() {
	local prefix_in prefix_out rclone_config src_import src_export

	: "${MOUNT_ROOT:=$(default_s3_mount_point "${S3_BUCKET:-ihv-s3}")}"
	: "${MOUNT_IMPORT:=${MOUNT_ROOT}/import}"
	: "${MOUNT_EXPORT:=${MOUNT_ROOT}/export}"
	: "${IMPORT_READONLY:=1}"

	ensure_mount_point_exists "${MOUNT_IMPORT}"
	ensure_mount_point_exists "${MOUNT_EXPORT}"

	prefix_in="${S3_PREFIX_IN:-}"
	prefix_out="${S3_PREFIX_OUT:-}"
	prefix_in="${prefix_in#/}"
	prefix_out="${prefix_out#/}"

	if [[ -z "${prefix_in}" ]]; then
		echo "ERROR: S3_PREFIX_IN is empty. For multi-source input, mount the bucket root instead," >&2
		echo "or set S3_PREFIX_IN to a single prefix. Example:" >&2
		echo "  export S3_PREFIX_IN=BLOCKS/H4/2026-1-7/mini/images/" >&2
		return 2
	fi

	require S3_PREFIX_OUT

	rclone_config="$(prepare_rclone_config)"
	# Each mount mode writes a minimal backend config for the current credential set immediately
	# before invoking rclone so rotations are picked up on the next run.

	src_import="nautilus:${S3_BUCKET%/}/${prefix_in%/}"
	src_export="nautilus:${S3_BUCKET%/}/${prefix_out%/}"

	echo "Mounting import prefix:" >&2
	echo "  ${src_import}" >&2
	echo "  -> ${MOUNT_IMPORT}" >&2

	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_IMPORT_VOLNAME:=${S3_BUCKET}-import}"
	fi

	run_rclone_s3_mount \
		"${src_import}" "${MOUNT_IMPORT}" "${rclone_config}" full "${IMPORT_READONLY}" \
		"${MOUNT_IMPORT_VOLNAME:-}"

	echo "Mounting export prefix:" >&2
	echo "  ${src_export}" >&2
	echo "  -> ${MOUNT_EXPORT}" >&2

	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_EXPORT_VOLNAME:=${S3_BUCKET}-export}"
	fi

	run_rclone_s3_mount \
		"${src_export}" "${MOUNT_EXPORT}" "${rclone_config}" writes 0 \
		"${MOUNT_EXPORT_VOLNAME:-}"

	echo "" >&2
	echo "[OK] Mounted." >&2
	echo "Import mounted at: ${MOUNT_IMPORT}" >&2
	echo "Export mounted at: ${MOUNT_EXPORT}" >&2
	print_macos_mount_note "${MOUNT_ROOT}"
}

# mount_root_with_rclone mounts the full S3_BUCKET at MOUNT_POINT using a single rclone
# FUSE mount process with full VFS caching enabled.
#
# Returns:
#   0: Bucket root was mounted successfully.
#   1: Mount path creation or the underlying rclone mount failed.
mount_root_with_rclone() {
	local rclone_config src

	: "${MOUNT_POINT:=$(default_s3_mount_point "${S3_BUCKET:-ihv-s3}")}"

	ensure_mount_point_exists "${MOUNT_POINT}"

	rclone_config="$(prepare_rclone_config)"

	src="nautilus:${S3_BUCKET%/}"

	echo "Mounting bucket:" >&2
	echo "  ${src}" >&2
	echo "  -> ${MOUNT_POINT}" >&2

	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_VOLNAME:=${S3_BUCKET}}"
	fi

	run_rclone_s3_mount "${src}" "${MOUNT_POINT}" "${rclone_config}" full 0 "${MOUNT_VOLNAME:-}"

	echo "[OK] Mounted bucket at: ${MOUNT_POINT}" >&2
	print_macos_mount_note "${MOUNT_POINT}"
}

# mount_with_rclone dispatches to the appropriate rclone mount helper based on mode:
#   import-export — separate read-only import and read-write export mounts
#   root          — full bucket mount at MOUNT_POINT
# Args:
#   $1: Supported mount mode string.
#
# Returns:
#   0: Requested mode mounted successfully.
#   1: The selected helper reported a mount failure.
#   2: rclone was unavailable or the mode was unsupported.
mount_with_rclone() {
	local mode="$1"

	require_rclone_command

	case "${mode}" in
		import-export)
			mount_import_export_with_rclone
			;;
		root)
			mount_root_with_rclone
			;;
		*)
			echo "ERROR: Unsupported rclone mount mode: ${mode}" >&2
			return 2
			;;
	esac
}
