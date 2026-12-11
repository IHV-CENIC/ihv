#!/usr/bin/env bash
set -euo pipefail

# Purpose: Configure and summarize read-only verification of one bounded Splat scene run.
# Usage: ./splat/scripts/verify_run.sh <scene-id> <run-id> [namespace]
# Environment: K8S_NAMESPACE or SCENE_CONFIG_PATH selects the namespace; VERIFY_STAGES,
#   VERIFY_LOGS, and VERIFY_COLMAP_*/VERIFY_TRAIN_* configure direct stage-policy checks.
# Inputs/outputs: Reads Kubernetes Job status and logs, emits all diagnostics to stderr, and does
#   not write an artifact.
# Side effects: May bootstrap a cached kubectl binary/configuration; cluster access is read-only.
# Exit behavior: Returns 0 when every selected check passes, 1 for verification/bootstrap
#   failures, and 2 when scene-id or run-id is missing.

# usage prints the public CLI contract.
#
# Outputs:
#   Usage, environment, and exit-code guidance on stderr.
#
# Returns:
#   0: Guidance was emitted successfully.
usage() {
	echo "Usage: $0 <scene-id> <run-id> [namespace]" >&2
	echo "" >&2
	echo "Verifies an end-to-end splat run by checking K8s Job success and log markers." >&2
	echo "" >&2
	echo "Environment (optional):" >&2
	echo "  K8S_NAMESPACE   default namespace if [namespace] omitted" >&2
	echo "  SCENE_CONFIG_PATH  load K8S_NAMESPACE from a scene YAML" >&2
	echo "  VERIFY_STAGES=all|colmap|train|upload|colmap,train  stages to require (default: all)" >&2
	echo "  VERIFY_LOGS=0   skip log marker checks (default: 1)" >&2
	echo "  VERIFY_COLMAP_MATCHING=sequential|exhaustive  check matching mode log" >&2
	echo "  VERIFY_COLMAP_GPU=1  require NVIDIA detection log in COLMAP" >&2
	echo "  VERIFY_COLMAP_IMAGE=<substring>  check COLMAP image marker log" >&2
	echo "  VERIFY_COLMAP_S3_DOWNLOAD=1  require COLMAP S3 download log marker" >&2
	echo "  VERIFY_COLMAP_LOCAL_SCRATCH=1  require COLMAP local scratch copy marker" >&2
	echo "  VERIFY_COLMAP_S3_UPLOAD=1  require COLMAP S3 upload marker" >&2
	echo "  VERIFY_TRAIN_LOCAL_SCRATCH=1  require trainer local scratch copy marker" >&2
	echo "  VERIFY_TRAIN_S3_UPLOAD=1  require trainer S3 upload marker" >&2
	echo "" >&2
	echo "Exit codes: 0=verified, 1=verification failed, 2=usage" >&2
}

# main resolves the public inputs and composes the direct identity, transport, and stage owners.
#
# Args:
#   $@: Scene ID, run ID, and optional Kubernetes namespace.
#
# Outputs:
#   Per-Job status, failed marker diagnostics, and the aggregate result on stderr.
#
# Returns:
#   0: Every selected check passed.
#   1: Bootstrap or verification failed.
#   2: Scene ID or run ID was omitted.
main() {
	local here scene_id run_id namespace
	local runner_job colmap_job train_job upload_job
	local stage_failures failures=0

	here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
	# shellcheck source=./scene_identity.sh
	source "${here}/scene_identity.sh"
	# shellcheck source=../../k8s/runtime/kubectl_runtime.sh
	source "${here}/../../k8s/runtime/kubectl_runtime.sh"
	# shellcheck source=./verify_run_stages.sh
	source "${here}/verify_run_stages.sh"

	load_scene_config
	ensure_kubectl_binary

	scene_id="${1:-}"
	run_id="${2:-}"
	namespace="${3:-${K8S_NAMESPACE:?set K8S_NAMESPACE}}"
	if [[ -z "$scene_id" || -z "$run_id" ]]; then
		usage
		return 2
	fi
	if ! command -v kubectl >/dev/null 2>&1; then
		echo "ERROR: kubectl not found in PATH" >&2
		return 1
	fi

	configure_run_verification
	runner_job="$(make_k8s_job_name "scene-runner" "$scene_id" "$run_id")"
	stage_failures="$(verify_optional_scene_runner_job "$namespace" "$runner_job")"
	failures=$((failures + stage_failures))

	if verification_stage_enabled "colmap"; then
		colmap_job="$(make_k8s_job_name "colmap-sfm" "$scene_id" "$run_id")"
		stage_failures="$(verify_colmap_job "$namespace" "$colmap_job" "$scene_id" "$run_id")"
		failures=$((failures + stage_failures))
	else
		echo "INFO: skipping COLMAP verification (VERIFY_STAGES=${verify_run_stages_raw})" >&2
	fi

	if verification_stage_enabled "train"; then
		train_job="$(make_k8s_job_name "train-3dgs" "$scene_id" "$run_id")"
		stage_failures="$(verify_training_job "$namespace" "$train_job" "$scene_id" "$run_id")"
		failures=$((failures + stage_failures))
	else
		echo "INFO: skipping training verification (VERIFY_STAGES=${verify_run_stages_raw})" >&2
	fi

	if verification_stage_enabled "upload"; then
		# Upload remains status-only until its helper emits a stable completion marker.
		upload_job="$(make_k8s_job_name "upload" "$scene_id" "$run_id")"
		stage_failures="$(verify_upload_job "$namespace" "$upload_job" "$scene_id" "$run_id")"
		failures=$((failures + stage_failures))
	fi

	if [[ "$failures" -eq 0 ]]; then
		echo "OK: verified splat e2e run scene=${scene_id} run=${run_id} (ns=${namespace})" >&2
		return 0
	fi

	echo "NOT OK: ${failures} verification failure(s)" >&2
	return 1
}

main "$@"
