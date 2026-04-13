#!/usr/bin/env bash

# Shared shell helpers used across the splat operator scripts.
#
# These functions centralize the behaviors that need to stay consistent across submit, verify,
# cleanup, and storage helpers, especially the bounded Kubernetes naming scheme introduced once
# real scene/run identifiers grew too long for Job names.

SPLAT_SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SPLAT_ROOT="$(cd "${SPLAT_SCRIPTS_DIR}/.." && pwd)"

# sanitize_k8s_name converts an arbitrary string into a Kubernetes-compatible-ish token.
# It lowercases and replaces invalid characters with '-'.
# Args:
#   $1: raw name
sanitize_k8s_name() {
	printf '%s' "$1" |
		tr '[:upper:]' '[:lower:]' |
		tr -c 'a-z0-9-' '-' |
		sed -e 's/^[-]\+//' -e 's/[-]\+$//'
}

# compact_k8s_token truncates a token to a max length and appends a checksum suffix if needed.
# Args:
#   $1: raw token
#   $2: max length
compact_k8s_token() {
	local raw="${1:-}"
	local max_len="${2:-0}"
	local token hash keep_len

	token="$(sanitize_k8s_name "$raw")"
	if [[ -z "$token" ]]; then
		echo "x"
		return 0
	fi
	if [[ "$max_len" -le 0 ]]; then
		echo "$token"
		return 0
	fi
	if [[ "${#token}" -le "$max_len" ]]; then
		echo "$token"
		return 0
	fi

	hash="$(printf '%s' "$token" | cksum | awk '{print $1}')"
	hash="${hash:0:8}"
	# Preserve a short checksum suffix when truncating so distinct long identifiers do not
	# collapse to the same Kubernetes token after sanitization.
	keep_len=$((max_len - ${#hash} - 1))
	if [[ "$keep_len" -lt 1 ]]; then
		keep_len=1
	fi
	token="${token:0:${keep_len}}"
	token="${token%-}"
	echo "${token}-${hash}"
}

# assign_k8s_scene_run_tokens creates bounded scene/run tokens that fit all job-name prefixes.
# It exports K8S_SCENE_TOKEN and K8S_RUN_TOKEN for reuse by submit/verify/cleanup helpers.
# Args:
#   $1: scene id
#   $2: run id
assign_k8s_scene_run_tokens() {
	local scene_id="$1"
	local run_id="$2"
	local pair_budget=49
	local min_scene_len=12
	local run_limit=20
	local max_run_len

	max_run_len=$((pair_budget - min_scene_len))
	if [[ "$run_limit" -gt "$max_run_len" ]]; then
		run_limit="$max_run_len"
	fi

	K8S_RUN_TOKEN="$(compact_k8s_token "$run_id" "$run_limit")"
	K8S_SCENE_TOKEN="$(compact_k8s_token "$scene_id" "$((pair_budget - ${#K8S_RUN_TOKEN}))")"
	export K8S_SCENE_TOKEN K8S_RUN_TOKEN
}

# make_k8s_job_name composes a Kubernetes-safe Job name for a scene/run pair.
# Args:
#   $1: job prefix without trailing dash
#   $2: scene id
#   $3: run id
make_k8s_job_name() {
	local prefix="$1"
	local scene_id="$2"
	local run_id="$3"

	assign_k8s_scene_run_tokens "$scene_id" "$run_id"
	echo "${prefix}-${K8S_SCENE_TOKEN}-${K8S_RUN_TOKEN}"
}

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

# load_scene_config loads scene defaults exactly once.
# It is safe for callers to invoke this unconditionally near the top of a script.
load_scene_config() {
	if [[ -z "${SCENE_CONFIG_LOADED:-}" ]]; then
		# shellcheck source=./scene_env.sh
		source "${SPLAT_SCRIPTS_DIR}/scene_env.sh"
	fi
}

# load_storage_config loads storage defaults exactly once.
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
