#!/usr/bin/env bash

# Purpose: Validate image-build inputs, normalize names, and resolve published digests.
# Usage: Source from an in-cluster image build or rollout script after enabling its shell mode.
# Environment: Callers pass required variable names; sanitizers accept values as arguments.
# Notes: Validation failures exit with code 2 so callers share one operator-facing contract.

# k8s_image_require_cmd exits when one local command required by an image build is unavailable.
# Args:
#   $1: command name that must resolve on PATH
# Exits:
#   2: the command is not available.
k8s_image_require_cmd() {
	local name="$1"
	if ! command -v "${name}" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		exit 2
	fi
}

# k8s_image_require_env exits when one required image-build environment variable is empty.
# Args:
#   $1: environment variable name that must be non-empty
# Exits:
#   2: the requested variable is unset or empty.
k8s_image_require_env() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

# k8s_image_sanitize_k8s_name converts a raw value into a Kubernetes DNS-label resource name.
# Args:
#   $1: raw value to lowercase and normalize
# Outputs:
#   The normalized name on stdout.
k8s_image_sanitize_k8s_name() {
	local raw="$1"
	local checksum prefix_length suffix
	raw="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-')"
	raw="${raw#-}"
	raw="${raw%-}"
	if (( ${#raw} > 63 )); then
		checksum="$(printf '%s' "${raw}" | cksum | awk '{print $1}')"
		suffix="${raw: -6}"
		prefix_length=$((63 - ${#checksum} - ${#suffix} - 2))
		raw="${raw:0:${prefix_length}}"
		raw="${raw%-}"
		raw="${raw}-${checksum}-${suffix}"
	fi
	printf '%s\n' "${raw}"
}

# Return an explicit build identity or retain the caller's existing default name.
k8s_image_build_job_name() {
	local name="${IHV_IMAGE_BUILD_JOB_NAME:-$1}"
	if [[ ${#name} -gt 63 || ! "${name}" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]]; then
		echo "Invalid image build Job name." >&2
		return 2
	fi
	printf '%s\n' "${name}"
}

# k8s_image_sanitize_tag converts a raw value into a Docker tag-safe value.
# Args:
#   $1: raw tag value
# Outputs:
#   The normalized tag on stdout.
k8s_image_sanitize_tag() {
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	printf '%s\n' "${raw}" | tr -cd 'A-Za-z0-9_.-'
}

# k8s_image_registry_digest resolves the first valid digest from the registry probe.
# Args:
#   $1: repository checkout root containing the Python probe package
#   $2: tagged destination image, including registry host and repository path
#   $3: namespace containing the registry credential Secret
#   $4: registry credential Secret name
#   $5: optional missing-result label (default: manifest digest)
# Outputs:
#   The digest on stdout; probe diagnostics on stderr when resolution fails.
# Returns:
#   The probe or parser failure status, or 1 when no valid digest was reported.
k8s_image_registry_digest() {
	local root="$1" destination_image="$2" namespace="$3" secret_name="$4"
	local digest_label="${5:-manifest digest}"
	local image_repository="${destination_image%:*}"
	local tag="${destination_image##*:}" probe_output image_digest
	probe_output="$(
		PYTHONPATH="${root}:${root}/mcp/src${PYTHONPATH:+:${PYTHONPATH}}" python3 -m k8s.dev.gitlab_registry_v2_probe \
			--registry-host "${image_repository%%/*}" \
			--registry-repo "${image_repository#*/}" \
			--tag "${tag}" \
			--secret-namespace "${namespace}" \
			--secret-name "${secret_name}" \
			--layer-limit 0
	)" || return $?
	image_digest="$(awk '$1 == "MANIFEST_GET" && $3 ~ /^sha256:[0-9a-f]+$/ && length($3) == 71 { print $3; exit }' <<<"${probe_output}")" || return $?
	if [[ -z "${image_digest}" ]]; then
		echo "Registry probe did not return a ${digest_label} for ${destination_image}." >&2
		echo "${probe_output}" >&2
		return 1
	fi
	printf '%s\n' "${image_digest}"
}

# Copy a prepared archive to a new local destination without replacing existing data.
# Args: $1 is the prepared archive; $2 is the requested output path.
k8s_image_export_build_context() {
    local archive="$1" output="$2"
    (set -o noclobber; cat "${archive}" >"${output}") || return $?
    printf 'Build context: %s\n' "${output}"
}
