#!/usr/bin/env bash

# Purpose: Render, preflight, and submit the delegated in-cluster scene-runner lifecycle.
# Usage: Source after rendering, GPU-preflight, common Job, and build-context owners; the parent
#   submitter initializes scene/run settings and tmpdir before calling submit_server_scene_runner.
# Environment: SCENE_ID_K8S, RUN_ID_K8S, RUN_TRAIN, image, GPU-count, node-selector, namespace,
#   and build-context settings select the delegated server lifecycle.
# Inputs/outputs: Consumes staged RBAC, scene-runner, and optional build-context manifests and
#   prints concrete tracking commands for the deterministic scene-runner Job.
# Side effects: Runs GPU preflights and applies Kubernetes RBAC and Job resources.
# Exit behavior: Propagates rendering, preflight, manifest, and optional build-context failures.

# print_scene_runner_tracking_instructions prints commands for one delegated runner Job.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Scene-runner Job name.
#
# Returns:
#   0: Tracking instructions were printed.
print_scene_runner_tracking_instructions() {
	local namespace="$1"
	local job_name="$2"

	echo "Track it with:" >&2
	echo "  kubectl -n ${namespace} get job ${job_name}" >&2
	echo "  kubectl -n ${namespace} logs -l job-name=${job_name} --all-containers --tail=200" >&2
	echo "  ./k8s/jobs/check_job.sh ${job_name} ${namespace}" >&2
}

# apply_server_scene_manifests applies delegated-runner RBAC before its Job manifest.
#
# Args:
#   $1: Kubernetes namespace.
#
# Returns:
#   0: Both manifests applied successfully.
# The parent submitter owns the temporary manifest directory.
# shellcheck disable=SC2154
apply_server_scene_manifests() {
	local namespace="$1"

	# Keep the delegated server-side path two-step so RBAC lands before the runner Job tries to
	# create child Jobs and read synced Secrets in the target namespace.
	apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "$namespace"
	apply_staged_k8s_manifest "${tmpdir}/runner.yaml" "$namespace"
}

# submit_server_scene_runner owns the complete delegated scene submission lifecycle.
#
# Args:
#   $1: Kubernetes namespace.
#
# Returns:
#   0: Rendering, preflight, manifests, and optional build-context submission succeeded.
# The parent submitter owns bounded identifiers, image/GPU settings, stage toggles, and tmpdir.
# shellcheck disable=SC2154
submit_server_scene_runner() {
	local namespace="$1"
	local job_name="scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}"

	# Server mode renders only the runner-side manifests, then validates GPU scheduling inputs
	# before handing off the downstream scene submission flow to the in-cluster runner Job.
	stage_submit_scene_manifests_for_mode "server"
    if [[ "${RENDER_ONLY:-0}" == "1" ]]; then
        cat "${tmpdir}/runner.yaml"
        return 0
    fi
	if [[ "${RUN_COLMAP:-1}" == "1" ]]; then
        run_gpu_driver_preflight "colmap" "$COLMAP_IMAGE" "${COLMAP_GPU_COUNT:-1}" "${COLMAP_NODE_SELECTOR:-}" "$namespace"
    fi
	if [[ "${RUN_TRAIN:-1}" == "1" ]]; then
		run_gpu_driver_preflight "train" "$TRAIN_IMAGE" "${TRAIN_GPU_COUNT:-1}" "${TRAIN_NODE_SELECTOR:-}" "$namespace"
	fi
	# Re-render after preflight so failed hosts are also excluded from worker Jobs.
	stage_submit_scene_manifests_for_mode "server"
	if [[ -n "${COLMAP_CONFIG_SOURCE:-}" && "${RUN_COLMAP:-1}" == "1" ]]; then
        apply_file_configmap "$namespace" "$COLMAP_CONFIGMAP_NAME" --from-file="${COLMAP_CONFIG_KEY}=${COLMAP_CONFIG_SOURCE}"
    fi
    apply_server_scene_manifests "$namespace"

	submit_optional_buildctx_upload_job "server" "$namespace"

	echo "Submitted scene runner job (server-side)." >&2
	print_scene_runner_tracking_instructions "$namespace" "$job_name"
}
