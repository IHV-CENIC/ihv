#!/usr/bin/env bash

# Shared helpers for in-cluster image build and rollout scripts.

k8s_image_require_cmd() {
	local name="$1"
	if ! command -v "${name}" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		exit 2
	fi
}

k8s_image_sanitize_k8s_name() {
	local raw="$1"
	raw="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-')"
	raw="${raw#-}"
	raw="${raw%-}"
	printf '%s\n' "${raw}"
}

k8s_image_sanitize_tag() {
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	printf '%s\n' "${raw}" | tr -cd 'A-Za-z0-9_.-'
}
