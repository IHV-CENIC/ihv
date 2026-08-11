#!/usr/bin/env bash

# Purpose: Provide rclone credential/config generation and canonical S3 mount command execution.
# Usage: Source this library before invoking its config, mount-point, or command helpers; the
#   operator-facing entrypoint remains mount_s3_local.sh.
# Environment: S3_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_ENDPOINT_URL, RCLONE_*,
#   HOME, USER, and OSTYPE configure credentials, caching, daemon mode, and macOS behavior.
# Inputs/outputs: Writes a mode-600 config under ~/.config/ihv, creates requested mount points,
#   and launches the PATH-resolved rclone command with the supplied remote and mode policy.
# Side effects: May use sudo once to create a /Volumes mount point on macOS; captures and removes
#   a temporary stderr file around each rclone invocation.
# Exit behavior: Returns nonzero when rclone is unavailable, mount-point creation fails, or the
#   underlying mount command fails, including focused Homebrew remediation on macOS.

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

# require_rclone_command verifies that the canonical rclone executable is available on PATH.
#
# Returns:
#   0: rclone is available.
#   2: rclone is unavailable and installation guidance was printed.
require_rclone_command() {
	if command -v rclone >/dev/null 2>&1; then
		return 0
	fi

	echo "ERROR: rclone not found on PATH. Install rclone, then rerun this command." >&2
	return 2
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
