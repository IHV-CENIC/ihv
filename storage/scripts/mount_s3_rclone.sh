#!/usr/bin/env bash

# rclone-backed S3 mount helpers sourced by mount_s3_local.sh.
#
# This file is a helper library, not an operator-facing CLI. The public entrypoint remains
# mount_s3_local.sh, which owns argument parsing, mode selection, default handling, and backend
# dispatch before delegating the actual rclone mount calls here.
#
# The helpers here are responsible for three things: resolving the preferred rclone binary,
# writing an ephemeral per-bucket config file from the current AWS/S3 environment variables, and
# assembling the rclone mount commands for either import/export or full-bucket mode.

# resolve_rclone_bin sets RCLONE_BIN to the best available rclone binary.
#
# The helper prefers the official standalone macOS binary before falling back to Homebrew or a
# PATH-resolved executable because the Homebrew build has a known macOS mount limitation.
#
# Returns:
#   0: Always succeeds after exporting a best-effort RCLONE_BIN value.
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

# default_bucket_mount_root returns the default root mount directory for the active bucket.
#
# macOS defaults to /Volumes/<bucket> so Finder treats the mount as a normal volume. Other
# platforms keep the historical user-writable mount root under ~/mnt/<bucket>.
#
# Returns:
#   stdout: The default root mount path for the current S3_BUCKET.
default_bucket_mount_root() {
	# macFUSE mounts appear most naturally under /Volumes on macOS; other platforms fall back to
	# a user-writable directory under $HOME.
	if [[ "$OSTYPE" == "darwin"* ]]; then
		printf '/Volumes/%s' "${S3_BUCKET}"
	else
		printf '%s/mnt/%s' "${HOME}" "${S3_BUCKET}"
	fi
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
			echo "Tip: set RCLONE_BIN=/path/to/official/rclone to use a non-default binary." >&2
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

# mount_import_export_with_rclone mounts S3_PREFIX_IN at MOUNT_IMPORT (read-only by default)
# and S3_PREFIX_OUT at MOUNT_EXPORT using separate rclone FUSE mount processes.
#
# The caller is expected to validate core bucket credentials before reaching this helper. This
# function owns only mount-path defaults, per-mode rclone flag assembly, and backend-specific
# input/output prefix checks.
#
# Returns:
#   0: Both import and export prefixes were mounted successfully.
#   1: A mount path could not be created or an rclone mount command failed.
#   2: Required prefix inputs were missing or invalid for import/export mode.
mount_import_export_with_rclone() {
	local prefix_in prefix_out rclone_config src_import src_export
	local -a common_mount_flags import_volname_flags export_volname_flags
	local -a import_cache_flags export_cache_flags import_ro_flags macos_metadata_flags
	local -a mount_import_cmd mount_export_cmd daemon_flags

	: "${MOUNT_ROOT:=$(default_bucket_mount_root)}"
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

	rclone_config="$(resolve_rclone_config_path)"
	# Each mount mode writes a minimal backend config for the current credential set immediately
	# before invoking rclone so rotations are picked up on the next run.
	write_rclone_config "${rclone_config}"

	common_mount_flags=(
		--dir-cache-time "${RCLONE_DIR_CACHE_TIME}"
		--attr-timeout "${RCLONE_ATTR_TIMEOUT}"
		--poll-interval 0
		--log-level "${RCLONE_LOG_LEVEL}"
	)

	macos_metadata_flags=()
	if [[ "$OSTYPE" == "darwin"* ]]; then
		# Let Finder/cp preserve macOS metadata through AppleDouble sidecars so copy operations
		# report success. S3 sync and ingestion paths filter those `._*` sidecars out later.
		macos_metadata_flags=(--noapplexattr=false --noappledouble=false)
	fi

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

	src_import="nautilus:${S3_BUCKET%/}/${prefix_in%/}"
	src_export="nautilus:${S3_BUCKET%/}/${prefix_out%/}"

	echo "Mounting import prefix:" >&2
	echo "  ${src_import}" >&2
	echo "  -> ${MOUNT_IMPORT}" >&2

	mount_import_cmd=(
		"${RCLONE_BIN}" mount "${src_import}" "${MOUNT_IMPORT}"
		--config "${rclone_config}"
		"${common_mount_flags[@]}"
		"${import_cache_flags[@]}"
		"${import_ro_flags[@]}"
		"${macos_metadata_flags[@]}"
		"${import_volname_flags[@]}"
	)

	daemon_flags=()
	if [[ "${RCLONE_DAEMON}" == "1" ]]; then
		daemon_flags=(--daemon)
		mount_import_cmd+=("${daemon_flags[@]}")
	fi

	run_rclone_mount_command "${mount_import_cmd[@]}"

	echo "Mounting export prefix:" >&2
	echo "  ${src_export}" >&2
	echo "  -> ${MOUNT_EXPORT}" >&2

	mount_export_cmd=(
		"${RCLONE_BIN}" mount "${src_export}" "${MOUNT_EXPORT}"
		--config "${rclone_config}"
		"${common_mount_flags[@]}"
		"${export_cache_flags[@]}"
		"${macos_metadata_flags[@]}"
		"${export_volname_flags[@]}"
	)

	if [[ "${RCLONE_DAEMON}" == "1" ]]; then
		mount_export_cmd+=(--daemon)
	fi

	run_rclone_mount_command "${mount_export_cmd[@]}"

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
	local -a root_volname_flags root_mount_cmd macos_metadata_flags

	: "${MOUNT_POINT:=$(default_bucket_mount_root)}"

	ensure_mount_point_exists "${MOUNT_POINT}"

	rclone_config="$(resolve_rclone_config_path)"
	write_rclone_config "${rclone_config}"

	src="nautilus:${S3_BUCKET%/}"

	root_volname_flags=()
	macos_metadata_flags=()
	if [[ "$OSTYPE" == "darwin"* ]]; then
		: "${MOUNT_VOLNAME:=${S3_BUCKET}}"
		root_volname_flags=(--volname "${MOUNT_VOLNAME}")
		# Let Finder/cp preserve macOS metadata through AppleDouble sidecars so copy operations
		# report success. S3 sync and ingestion paths filter those `._*` sidecars out later.
		macos_metadata_flags=(--noapplexattr=false --noappledouble=false)
	fi

	echo "Mounting bucket:" >&2
	echo "  ${src}" >&2
	echo "  -> ${MOUNT_POINT}" >&2

	root_mount_cmd=(
		"${RCLONE_BIN}" mount "${src}" "${MOUNT_POINT}"
		--config "${rclone_config}"
		--vfs-cache-mode full
		--dir-cache-time "${RCLONE_DIR_CACHE_TIME}"
		--attr-timeout "${RCLONE_ATTR_TIMEOUT}"
		--poll-interval 0
		--log-level "${RCLONE_LOG_LEVEL}"
		"${macos_metadata_flags[@]}"
		"${root_volname_flags[@]}"
	)

	if [[ "${RCLONE_DAEMON}" == "1" ]]; then
		root_mount_cmd+=(--daemon)
	fi

	run_rclone_mount_command "${root_mount_cmd[@]}"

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

	resolve_rclone_bin
	# `command -v` works for both absolute paths and PATH-based names, so this catches an invalid
	# RCLONE_BIN override before the mount helper builds any backend-specific commands.
	if ! command -v "${RCLONE_BIN}" >/dev/null 2>&1; then
		echo "ERROR: rclone not found: ${RCLONE_BIN}" >&2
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
