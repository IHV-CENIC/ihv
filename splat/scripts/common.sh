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

# current_kubectl_namespace returns the namespace from the active kubectl context.
# Falls back to "default" if the context has no namespace configured.
current_kubectl_namespace() {
	if ! command -v kubectl >/dev/null 2>&1; then
		echo "default"
		return 0
	fi

	local ns
	ns="$(kubectl config view --minify --output 'jsonpath={..namespace}' 2>/dev/null || true)"
	if [[ -z "${ns}" ]]; then
		ns="default"
	fi
	echo "${ns}"
}

# ensure_secret_in_namespace copies a Secret from source namespace to target namespace when needed.
# Args:
#   $1: secret name
#   $2: target namespace
#   $3: source namespace (optional; defaults to current kubectl namespace)
ensure_secret_in_namespace() {
	local secret_name="$1"
	local target_namespace="$2"
	local source_namespace="${3:-}"

	if [[ -z "${secret_name}" || -z "${target_namespace}" ]]; then
		echo "ensure_secret_in_namespace: missing secret name or target namespace" >&2
		return 2
	fi

	if [[ -z "${source_namespace}" ]]; then
		source_namespace="$(current_kubectl_namespace)"
	fi

	if [[ "${source_namespace}" == "${target_namespace}" ]]; then
		return 0
	fi

	if ! command -v kubectl >/dev/null 2>&1; then
		echo "kubectl not found; cannot copy secret ${secret_name} from ${source_namespace} to ${target_namespace}." >&2
		return 2
	fi

	if ! kubectl -n "${source_namespace}" get secret "${secret_name}" >/dev/null 2>&1; then
		echo "Missing secret '${secret_name}' in source namespace '${source_namespace}'." >&2
		return 2
	fi

	echo "Syncing secret '${secret_name}' from namespace '${source_namespace}' to '${target_namespace}'..." >&2
	kubectl -n "${source_namespace}" get secret "${secret_name}" -o yaml |
		sed -E \
			-e "s/^  namespace: .*/  namespace: ${target_namespace}/" \
			-e '/^  creationTimestamp: /d' \
			-e '/^  resourceVersion: /d' \
			-e '/^  uid: /d' \
			-e '/^  selfLink: /d' \
			-e '/^  managedFields:/,/^  [^ ]/d' |
		kubectl -n "${target_namespace}" apply -f - >/dev/null
}
