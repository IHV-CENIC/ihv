#!/usr/bin/env bash

# rclone-backed S3 mount helpers sourced by mount_s3_local.sh.
#
# This file is a helper library, not an operator-facing CLI. The public entrypoint remains
# mount_s3_local.sh, which owns argument parsing, mode selection, default handling, and backend
# dispatch before delegating the actual rclone mount calls here.
#
# The helpers here are responsible for two things: writing an ephemeral per-bucket config file
# from the current AWS/S3 environment variables, and assembling the canonical PATH-resolved
# rclone mount commands for either import/export or full-bucket mode.

mount_s3_rclone_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=./s3_mount_paths.sh
source "${mount_s3_rclone_dir}/s3_mount_paths.sh"

# write_rclone_config writes a minimal rclone S3/Ceph backend config to the given path.
#
# Args:
#   $1: Absolute path for the generated config file.
#
# Returns:
#   0: Config written and restricted to mode 600.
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

# ensure_mount_point_exists creates a mount directory when it is missing.
#
# Args:
#   $1: Mount path that should exist before invoking rclone.
#
# Returns:
#   0: Mount path already existed or was created successfully.
#   1: Mount path could not be created.
ensure_mount_point_exists() {
	local mount_path="$1"
	local group_name

	if [[ -d "${mount_path}" ]]; then
		return 0
	fi

	if mkdir -p "${mount_path}" 2>/dev/null; then
		return 0
	fi

	# /Volumes is root-owned on macOS, so a one-time sudo path is required when callers want a
	# Finder-visible mount point there.
	if [[ "$OSTYPE" == "darwin"* && "${mount_path}" == /Volumes/* ]] && command -v sudo >/dev/null 2>&1; then
		group_name="$(id -gn)"
		echo "Creating mount point with sudo: ${mount_path}" >&2
		sudo mkdir -p "${mount_path}"
		sudo chown "${USER}:${group_name}" "${mount_path}"
		return 0
	fi

	echo "ERROR: Failed to create mount point: ${mount_path}" >&2
	if [[ "$OSTYPE" == "darwin"* && "${mount_path}" == /Volumes/* ]]; then
		echo "Create it once with:" >&2
		echo "  sudo mkdir -p \"${mount_path}\" && sudo chown \"${USER}:$(id -gn)\" \"${mount_path}\"" >&2
	fi
	return 1
}

# resolve_rclone_config_path returns the stable per-user config path for the current bucket.
#
# Returns:
#   stdout: Path under ~/.config/ihv where the helper should write the rclone config.
resolve_rclone_config_path() {
	local config_dir

	# Keep generated configs in a stable per-user IHV config directory instead of a temporary
	# mount path so repeated invocations reuse a predictable location.
	config_dir="${HOME}/.config/ihv"
	mkdir -p "${config_dir}"
	printf '%s/rclone-s3-%s.conf' "${config_dir}" "${S3_BUCKET}"
}

# prepare_rclone_config writes the current credential-derived backend config and prints its path.
#
# Returns:
#   stdout: Restricted rclone config path for the current S3 bucket and credentials.
prepare_rclone_config() {
	local config_path
	config_path="$(resolve_rclone_config_path)"
	write_rclone_config "${config_path}"
	printf '%s' "${config_path}"
}

# run_rclone_mount_command runs an rclone mount command and surfaces a human-readable error
# for the common macOS Homebrew build limitation before printing raw rclone stderr.
#
# Args:
#   $@: Fully assembled rclone command and arguments.
#
# Returns:
#   0: rclone exited successfully.
#   1: rclone failed; stderr was replayed after any helper-specific remediation text.
run_rclone_mount_command() {
	local tmp_err
	tmp_err="$(mktemp)"
	if ! "$@" 2>"${tmp_err}"; then
		# Surface the common macOS Homebrew mount limitation with a concrete remediation before
		# printing the raw rclone stderr for any other failure details.
		if grep -q "not supported on MacOS when rclone is installed via Homebrew" "${tmp_err}"; then
			echo "ERROR: This rclone build cannot mount on macOS (Homebrew build limitation)." >&2
			echo "Install the official rclone binary from https://rclone.org/downloads/ and rerun." >&2
		fi
		cat "${tmp_err}" >&2
		rm -f "${tmp_err}"
		return 1
	fi
	rm -f "${tmp_err}"
}

# print_macos_mount_note explains how the chosen mount path appears on macOS.
#
# Args:
#   $1: Root mount path or bucket mount path just activated.
#
# Returns:
#   0: Always succeeds after optionally printing guidance for macOS operators.
print_macos_mount_note() {
	local mount_path="$1"

	if [[ "$OSTYPE" == "darwin"* ]]; then
		if [[ "${mount_path}" == /Volumes/* ]]; then
			echo "macOS note: this macFUSE mount uses the standard /Volumes path and should appear in Finder." >&2
		else
			echo "macOS note: this macFUSE mount lives at ${mount_path}; Finder may not show it as a separate volume because it is not mounted under /Volumes." >&2
		fi
		echo "Open it with: open ${mount_path}" >&2
	fi
}

# run_rclone_s3_mount assembles and runs the one canonical rclone mount command used by every
# mount mode. Callers retain source/destination selection, prefix validation, and cache,
# read-only, and volume-label policy.
#
# Args:
#   $1: Fully qualified rclone remote path.
#   $2: Local mount path.
#   $3: Generated rclone backend config path.
#   $4: rclone VFS cache mode.
#   $5: `1` to add the read-only flag, otherwise `0`.
#   $6: macOS volume name when the current platform is Darwin.
#
# Returns:
#   0: rclone exited successfully.
#   1: The underlying rclone command failed.
run_rclone_s3_mount() {
	local remote_path="$1"
	local mount_path="$2"
	local config_path="$3"
	local cache_mode="$4"
	local read_only="$5"
	local volume_name="$6"
	local -a mount_command

	mount_command=(
		rclone mount "${remote_path}" "${mount_path}"
		--config "${config_path}"
		--vfs-cache-mode "${cache_mode}"
		--dir-cache-time "${RCLONE_DIR_CACHE_TIME}"
		--attr-timeout "${RCLONE_ATTR_TIMEOUT}"
		--poll-interval 0
		--log-level "${RCLONE_LOG_LEVEL}"
	)
	if [[ "${read_only}" == "1" ]]; then
		mount_command+=(--read-only)
	fi
	if [[ "$OSTYPE" == "darwin"* ]]; then
		# Let Finder/cp preserve macOS metadata through AppleDouble sidecars so copy operations
		# report success. S3 sync and ingestion paths filter those `._*` sidecars out later.
		mount_command+=(
			--noapplexattr=false
			--noappledouble=false
			--volname "${volume_name}"
		)
	fi
	if [[ "${RCLONE_DAEMON}" == "1" ]]; then
		mount_command+=(--daemon)
	fi

	run_rclone_mount_command "${mount_command[@]}"
}

# mount_import_export_with_rclone mounts S3_PREFIX_IN at MOUNT_IMPORT (read-only by default)
# and S3_PREFIX_OUT at MOUNT_EXPORT using separate rclone FUSE mount processes.
#
# The caller is expected to validate core bucket credentials before reaching this helper. This
# function owns only mount-path defaults, backend-specific input/output prefix checks, and the
# import/export cache and read-only policy. The shared helper assembles the rclone command.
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

	if ! command -v rclone >/dev/null 2>&1; then
		echo "ERROR: rclone not found on PATH. Install rclone, then rerun this command." >&2
		return 2
	fi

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
