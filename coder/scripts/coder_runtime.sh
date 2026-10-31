#!/usr/bin/env bash

# Purpose: Provide shared local command and ignored-environment-file mechanics for Coder tools.
# Usage: Source from Coder operator entrypoints before validating commands or reading credentials.
# Environment: None; callers pass the selected environment-file path explicitly.
# Inputs/outputs: Reads and atomically updates simple KEY=value files without emitting secrets.
# Side effects: May replace the selected environment file and enforce mode 0600 on that file.
# Exit behavior: Returns nonzero for missing commands/files or failed filesystem operations.
# Notes: Kubernetes and public-endpoint readiness policy lives in coder_deploy_readiness.sh.

# coder_require_command verifies that one CLI dependency is available on PATH.
# Args:
#   $1: Command name.
coder_require_command() {
	local command_name="$1"

	if ! command -v "$command_name" >/dev/null 2>&1; then
		echo "Missing required command: ${command_name}" >&2
		return 1
	fi
}

# coder_require_env_file verifies that one ignored environment file exists.
# Args:
#   $1: Environment-file path.
coder_require_env_file() {
	local env_file="$1"

	if [[ ! -f "$env_file" ]]; then
		echo "Missing environment file: ${env_file}" >&2
		return 1
	fi
}

# coder_read_env_value reads the first exact KEY=value entry from an environment file.
# Args:
#   $1: Environment-file path.
#   $2: Key to read.
# Outputs:
#   The value without a trailing carriage return, or nothing when the key is absent.
coder_read_env_value() {
	local env_file="$1"
	local key="$2"

	awk -v key="${key}" '
		index($0, key "=") == 1 {
			value = substr($0, length(key) + 2)
			gsub(/\r$/, "", value)
			print value
			exit
		}
	' "${env_file}"
}

# coder_write_env_value atomically replaces or appends one KEY=value entry.
# Args:
#   $1: Environment-file path.
#   $2: Key to write.
#   $3: Value to write.
coder_write_env_value() {
	local env_file="$1"
	local key="$2"
	local value="$3"
	local env_tmp

	env_tmp="$(mktemp "${env_file}.XXXXXX")"
	chmod 600 "${env_tmp}"
	local line found=false
	while IFS= read -r line || [[ -n "${line}" ]]; do
		if [[ "${line}" == "${key}="* ]]; then
			printf '%s=%s\n' "${key}" "${value}"
			found=true
		else
			printf '%s\n' "${line}"
		fi
	done <"${env_file}" >"${env_tmp}"
	if [[ "${found}" == false ]]; then
		printf '%s=%s\n' "${key}" "${value}" >>"${env_tmp}"
	fi
	mv "${env_tmp}" "${env_file}"
}

# coder_write_credentials_json writes an owner or login request without credential arguments.
# Args: Output path, email, password, and optional initial-owner username.
# Side effects: Creates a mode-0600 payload and removes its temporary password input.
coder_write_credentials_json() (
	umask 077
	local output="$1" email="$2" password="$3" username="${4:-}" password_file
	password_file="$(mktemp "${output}.password.XXXXXX")"
	trap 'rm -f "${password_file}"' EXIT
	printf '%s' "${password}" >"${password_file}"
	jq -n --arg email "${email}" --arg username "${username}" \
		--rawfile password "${password_file}" \
		'{email: $email, password: $password} + (if $username == "" then {} else {username: $username} end)' \
		>"${output}"
)
