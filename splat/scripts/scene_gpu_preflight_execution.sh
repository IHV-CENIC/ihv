#!/usr/bin/env bash

# Purpose: Execute, diagnose, and retry Splat GPU-preflight Kubernetes Jobs.
# Usage: Source after scene_identity.sh, kubernetes_manifest_jobs.sh, and
#   scene_gpu_preflight_manifest.sh before calling run_gpu_driver_preflight.
# Environment: GPU_PREFLIGHT_ENABLED, GPU_PREFLIGHT_MAX_ATTEMPTS, GPU_PREFLIGHT_DEADLINE_SECONDS and
#   GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS control execution; the parent scene submitter supplies
#   scene/run identity, manifest staging, and image-pull settings.
# Inputs/outputs: Accepts stage, image, GPU, selector, and namespace inputs; writes manifests under
#   the parent tmpdir and emits progress or diagnostics to stderr.
# Side effects: Applies, polls, describes, reads logs for, and deletes Kubernetes Jobs; sleeps two
#   seconds between incomplete status polls.
# Exit behavior: Returns 2 for invalid settings, 1 after failed/timed-out retries, and 0 for skipped
#   or successful preflights; Kubernetes and rendering failures propagate.

# shellcheck source=./scene_node_policy.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scene_node_policy.sh"

# print_gpu_preflight_job_diagnostics emits the describe/log tail used by failure handling.
#
# The Pod events tell a Pod that waited for a GPU or an image pull from one whose checks failed.
#
# Args:
#   $1: Job name.
#   $2: Kubernetes namespace.
#   $3: Include-logs flag (`1` or `0`, default: `1`).
#
# Returns:
#   0: Best-effort diagnostics completed; individual kubectl failures are intentionally ignored.
print_gpu_preflight_job_diagnostics() {
	local job_name="$1"
	local namespace="$2"
	local include_logs="${3:-1}"

	kubectl -n "$namespace" describe job "$job_name" >&2 || true
	kubectl -n "$namespace" describe pods -l job-name="$job_name" >&2 || true
	if [[ "$include_logs" == "1" ]]; then
		kubectl -n "$namespace" logs -l job-name="$job_name" --all-containers --tail=80 --timestamps >&2 || true
	fi
}

# wait_for_gpu_preflight_job_completion polls one validation Job to success or a bounded failure.
#
# Args:
#   $1: Job name.
#   $2: Kubernetes namespace.
#   $3: Active deadline of the Job in seconds (default: 900).
#
# Returns:
#   0: The Job reported at least one succeeded pod.
#   1: The Job failed, or it neither failed nor passed 60 seconds after its deadline.
wait_for_gpu_preflight_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local deadline_seconds="${3:-900}"
	local stop_at=$((SECONDS + deadline_seconds + 60))
	local status succeeded failed

	while :; do
		status="$(
			kubectl -n "$namespace" get job "$job_name" \
				-o 'jsonpath={.status.succeeded}{"|"}{.status.failed}' \
				2>/dev/null || true
		)"
		IFS='|' read -r succeeded failed <<<"$status"
		succeeded="${succeeded:-0}"
		failed="${failed:-0}"

		if [[ "$succeeded" -ge 1 ]]; then
			return 0
		fi
		if [[ "$failed" -ge 1 ]]; then
			echo "GPU preflight failed: ${job_name}" >&2
			print_gpu_preflight_job_diagnostics "$job_name" "$namespace" 1
			return 1
		fi

		if [[ "$SECONDS" -ge "$stop_at" ]]; then
			echo "Timed out waiting for GPU preflight job: ${job_name}" >&2
			print_gpu_preflight_job_diagnostics "$job_name" "$namespace" 0
			return 1
		fi
		sleep 2
	done
}

# run_gpu_driver_preflight renders and runs the GPU validation Job with failed-node avoidance.
#
# Args:
#   $1: Stage name.
#   $2: Container image.
#   $3: GPU count.
#   $4: Node selector.
#   $5: Kubernetes namespace.
#
# The colmap stage also runs the GPU solver probe when COLMAP_MAPPER_USE_GPU is 1. Each attempt
# has GPU_PREFLIGHT_DEADLINE_SECONDS (default: 900) for the image pull and the checks after its Pod
# starts on a node. A cold pull of the 9.8 GB trainer image took 445 seconds, longer than the
# earlier fixed 300. The attempt has GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS (default: 1800) more
# to wait for a GPU, so a busy queue does not cut the pull short.
# Each attempt prints its node. A passing attempt also prints its check output, so the submit log
# names the GPU that a later stage failure ran beside.
#
# Returns:
#   0: Preflight is disabled, no GPU is requested, or one attempt succeeded.
#   1: Every configured attempt failed.
#   2: GPU count, maximum attempts, deadline or scheduling wait is invalid.
#
# Side effects:
#   Uses the parent submitter's SCENE_ID, RUN_ID, tmpdir, and optional
#   image_pull_secrets_block to create, apply, poll, and clean up attempt-specific Jobs.
# shellcheck disable=SC2154
run_gpu_driver_preflight() {
	local stage_name="$1"
	local image="$2"
	local gpu_count="$3"
	local selector="$4"
	local namespace="$5"
	local max_attempts="${GPU_PREFLIGHT_MAX_ATTEMPTS:-3}"
	local deadline_seconds="${GPU_PREFLIGHT_DEADLINE_SECONDS:-900}"
	local scheduling_wait_seconds="${GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS:-1800}"
	local avoid_node=""
	local attempt=1
	local require_gpu_solver=0

	if [[ "$stage_name" == "colmap" && "${COLMAP_MAPPER_USE_GPU:-0}" == "1" ]]; then
		require_gpu_solver=1
	fi

	if [[ "${GPU_PREFLIGHT_ENABLED:-1}" != "1" ]]; then
		echo "Skipping ${stage_name} GPU preflight (GPU_PREFLIGHT_ENABLED=0)" >&2
		return 0
	fi

	if ! [[ "$max_attempts" =~ ^[0-9]+$ ]] || [[ "$max_attempts" -lt 1 ]]; then
		echo "GPU_PREFLIGHT_MAX_ATTEMPTS must be a positive integer (got: ${max_attempts})" >&2
		return 2
	fi

	if ! [[ "$deadline_seconds" =~ ^[0-9]+$ ]] || [[ "$deadline_seconds" -lt 1 ]]; then
		echo "GPU_PREFLIGHT_DEADLINE_SECONDS must be a positive integer (got: ${deadline_seconds})" >&2
		return 2
	fi

	if ! [[ "$scheduling_wait_seconds" =~ ^[0-9]+$ ]]; then
		echo "GPU_PREFLIGHT_SCHEDULING_WAIT_SECONDS must be a nonnegative integer (got: ${scheduling_wait_seconds})" >&2
		return 2
	fi

	if ! [[ "$gpu_count" =~ ^[0-9]+$ ]]; then
		echo "GPU count must be an integer (got: ${gpu_count})" >&2
		return 2
	fi

	if [[ "$gpu_count" -le 0 ]]; then
		echo "Skipping ${stage_name} GPU preflight (gpu_count=${gpu_count})" >&2
		return 0
	fi

	while [[ "$attempt" -le "$max_attempts" ]]; do
		local job_name manifest_path node_selector_block avoid_node_block node passed
		job_name="$(make_k8s_job_name "gpu-preflight" "${SCENE_ID}-${stage_name}" "${RUN_ID}-${stage_name}-${attempt}")"
		manifest_path="${tmpdir}/gpu-preflight-${stage_name}-${attempt}.yaml"
		node_selector_block="$(build_node_selector_block "$selector")"
		avoid_node_block=""

		# Expand tabs before apply so heredoc YAML remains valid while shell control flow uses tabs.
		build_gpu_preflight_manifest \
			"$job_name" \
			"$image" \
			"$gpu_count" \
			"$node_selector_block" \
			"$avoid_node_block" \
			"$stage_name" \
			"${image_pull_secrets_block:-}" \
			"$require_gpu_solver" \
			"$deadline_seconds" \
			"$scheduling_wait_seconds" |
			expand -t 2 | constrain_scene_job_nodes "$stage_name" "$avoid_node" >"$manifest_path"
		apply_staged_k8s_manifest "$manifest_path" "$namespace"

		passed=0
		wait_for_gpu_preflight_job_completion "$job_name" "$namespace" \
			"$((deadline_seconds + scheduling_wait_seconds))" && passed=1
		node="$(kubectl -n "$namespace" get pods -l job-name="$job_name" -o jsonpath='{.items[0].spec.nodeName}' 2>/dev/null || true)"
		if [[ "$passed" == "1" ]]; then
			case "$stage_name" in
			colmap) COLMAP_AVOID_NODES="${COLMAP_AVOID_NODES:-},${avoid_node}" ;;
			train) TRAIN_AVOID_NODES="${TRAIN_AVOID_NODES:-},${avoid_node}" ;;
			esac
			echo "GPU preflight passed for ${stage_name} on attempt ${attempt} on ${node:-an unknown node}" >&2
			kubectl -n "$namespace" logs -l job-name="$job_name" --tail=40 >&2 || true
			return 0
		fi

		kubectl -n "$namespace" delete job "$job_name" --ignore-not-found=true --wait=false >/dev/null 2>&1 || true
		if [[ -n "$node" ]]; then
			# Avoid immediately rescheduling onto the same node after a worker-local driver failure.
			echo "Retrying ${stage_name} GPU preflight on a different node after failure on ${node}" >&2
			avoid_node="${avoid_node:+${avoid_node},}${node}"
		else
			echo "Retrying ${stage_name} GPU preflight" >&2
		fi
		attempt=$((attempt + 1))
	done

	echo "GPU preflight failed after ${max_attempts} attempts for ${stage_name}" >&2
	return 1
}
