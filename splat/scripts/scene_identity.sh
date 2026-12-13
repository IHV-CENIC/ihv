#!/usr/bin/env bash

# Purpose: Provide scene identity, configuration, and storage-prefix helpers for splat entrypoints.
# Usage: Source after resolving the caller's splat/scripts directory.
# Environment: SCENE_CONFIG_PATH and STORAGE_CONFIG_PATH select optional configuration files.
# Notes: Kubernetes bootstrap lives in k8s/runtime/ and manifest Job helpers in k8s/jobs/.

SPLAT_SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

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

# normalize_s3_prefix strips accidental leading slashes and enforces one trailing slash.
# Args:
#   $1: raw S3 prefix
normalize_s3_prefix() {
	local prefix="${1:-}"

	while [[ "${prefix}" == /* ]]; do
		prefix="${prefix#/}"
	done
	while [[ "${prefix}" == */ ]]; do
		prefix="${prefix%/}"
	done

	if [[ -n "${prefix}" ]]; then
		printf '%s/\n' "${prefix}"
	fi
}

# assign_k8s_scene_run_tokens creates bounded scene/run tokens that fit all job-name prefixes.
# It exports K8S_SCENE_TOKEN and K8S_RUN_TOKEN for reuse by submit/verify/cleanup helpers.
# Args:
#   $1: scene id
#   $2: run id
#   $3: optional scene and run budget (default 49, for prefixes of up to 12 characters)
assign_k8s_scene_run_tokens() {
	local scene_id="$1"
	local run_id="$2"
	local pair_budget="${3:-49}"
	local min_scene_len=12
	local run_limit=20
	local max_run_len

	max_run_len=$((pair_budget - min_scene_len))
	if [[ "$run_limit" -gt "$max_run_len" ]]; then
		run_limit="$max_run_len"
	fi

	# Reserve a minimum scene budget first so extremely long run IDs do not consume the full name
	# budget and make every scene collapse to the same short prefix.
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
	local budget=$((63 - ${#prefix} - 2))

	# Job names become the 63-character job-name label. Prefixes of up to 12 characters keep the
	# shared 49-character budget, so their names stay stable. A longer prefix takes from it.
	if [[ "$budget" -gt 49 ]]; then
		budget=49
	fi
	assign_k8s_scene_run_tokens "$scene_id" "$run_id" "$budget"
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
