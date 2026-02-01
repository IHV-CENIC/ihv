#!/usr/bin/env bash

# Common helpers for splat/scripts.

SPLAT_SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPLAT_ROOT="$(cd "${SPLAT_SCRIPTS_DIR}/.." && pwd)"

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

# load_scene_config loads YAML defaults via scene_env.sh once.
load_scene_config() {
	if [[ -z "${SCENE_CONFIG_LOADED:-}" ]]; then
		# shellcheck source=./scene_env.sh
		source "${SPLAT_SCRIPTS_DIR}/scene_env.sh"
	fi
}

# load_storage_config loads YAML defaults via storage_env.sh once.
load_storage_config() {
	if [[ -z "${STORAGE_CONFIG_LOADED:-}" ]]; then
		# shellcheck source=./storage_env.sh
		source "${SPLAT_SCRIPTS_DIR}/storage_env.sh"
	fi
}
