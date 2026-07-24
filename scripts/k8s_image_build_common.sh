#!/usr/bin/env bash

# Purpose: Validate shared image-build inputs and normalize Kubernetes names and registry tags.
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

# k8s_image_sanitize_k8s_name converts a raw value into a Kubernetes-safe-ish resource name.
# Args:
#   $1: raw value to lowercase and normalize
# Outputs:
#   The normalized name on stdout.
k8s_image_sanitize_k8s_name() {
	local raw="$1"
	raw="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-')"
	raw="${raw#-}"
	raw="${raw%-}"
	printf '%s\n' "${raw}"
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
