#!/usr/bin/env bash

# Purpose: Render, preflight, submit, and optionally wait for local scene stage Jobs.
# Usage: Source after rendering, GPU-preflight, common Job, and build-context owners; the parent
#   submitter initializes scene/run settings and tmpdir before calling submit_local_scene_runner.
# Environment: RUN_COLMAP, RUN_TRAIN, RENDER_ONLY, WAIT_FOR_JOBS, SCENE_ID*, RUN_ID*, image,
#   GPU-count, node-selector, namespace, and build-context settings select the local lifecycle.
# Inputs/outputs: Consumes staged PVC, COLMAP, trainer, and optional build-context manifests;
#   render-only mode prints the rendered COLMAP manifest to stdout.
# Side effects: Creates a missing PVC, applies enabled Kubernetes Jobs, optionally waits, and emits
#   deterministic Job names and completion status to stderr.
# Exit behavior: Propagates rendering, preflight, manifest, Job wait, and optional build-context
#   failures; render-only returns after successful rendering without cluster mutation.

# submit_optional_staged_scene_job runs one staged scene Job when its stage is enabled.
#
# Args:
#   $1: `1` to submit the Job, otherwise skip it.
#   $2: Staged manifest path.
#   $3: Kubernetes namespace.
#   $4: Job name.
#   $5: Optional wait mode (default: required).
#
# Returns:
#   0: Stage is disabled or its Job completed according to the selected wait mode.
submit_optional_staged_scene_job() {
	local enabled="$1"
	local manifest_path="$2"
	local namespace="$3"
	local job_name="$4"
	local wait_mode="${5:-required}"
	local apply_mode=plain

	if [[ "$enabled" != "1" ]]; then
		return 0
	fi

	# A rejected apply creates no Job, so neither the failure-log collector nor the ihv-cenic
	# rules in k8s/monitoring/batch-job-alerts.yaml can see it. Archive its output instead.
	if [[ "$namespace" == "ihv-cenic" ]]; then
		apply_mode=archive-rejection
	fi
	run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode" "$apply_mode"
}

# print_render_only_scene_output reports the staging directory and prints one rendered manifest.
#
# Args:
#   $1: Rendered manifest path to print to stdout.
#
# Returns:
#   0: Manifest was printed successfully.
# The parent submitter owns the temporary manifest directory.
# shellcheck disable=SC2154
print_render_only_scene_output() {
	local manifest_path="$1"

	echo "Rendered manifests in: ${tmpdir}" >&2
	# Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
	cat "$manifest_path"
}

# prepare_local_scene_job_state derives one wait mode and deterministic name per local stage.
#
# Returns:
#   0: Global local-stage state was populated from the parent submitter's scene/run settings.
# The parent submitter owns the local wait toggle and bounded scene/run tokens.
# shellcheck disable=SC2154
prepare_local_scene_job_state() {
	# Translate the operator-facing WAIT_FOR_JOBS toggle into the wait mode expected by the shared
	# staged-job helper so every local stage submission follows the same wait/skip contract.
	SCENE_LOCAL_JOB_WAIT_MODE="skip"
	if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
		SCENE_LOCAL_JOB_WAIT_MODE="required"
	fi

	# Precompute the deterministic Job names once so status output, stage submission, and later
	# verification helpers all refer to the same bounded scene/run-derived identifiers.
	SCENE_LOCAL_COLMAP_JOB="colmap-sfm-${SCENE_ID_K8S}-${RUN_ID_K8S}"
	SCENE_LOCAL_TRAIN_JOB="train-3dgs-${SCENE_ID_K8S}-${RUN_ID_K8S}"
	SCENE_LOCAL_UPLOAD_JOB="upload-${SCENE_ID_K8S}-${RUN_ID_K8S}"
}

# submit_local_scene_pipeline_jobs applies storage and submits every enabled local stage.
#
# Args:
#   $1: Kubernetes namespace.
#
# Returns:
#   0: The claim exists and enabled stage submissions completed.
#   1: The claim lookup failed for a reason other than NotFound.
# The parent submitter owns staged paths, stage toggles, wait policy, and deterministic names.
# shellcheck disable=SC2154
submit_local_scene_pipeline_jobs() {
	local namespace="$1"
	local claim_lookup

	# Create a missing claim before any Job so the Pods do not race its creation. Never apply the
	# template to an existing claim: that could request a resize or rewrite another owner's claim.
	# Any lookup failure other than NotFound stops the submission.
	if claim_lookup="$(kubectl -n "$namespace" get pvc "$PVC_NAME" -o name 2>&1)"; then
		echo "Using existing claim ${PVC_NAME}; the claim template is not applied" >&2
	elif [[ "$claim_lookup" == *NotFound* ]]; then
		apply_staged_k8s_manifest "${tmpdir}/pvc.yaml" "$namespace"
	else
		echo "Cannot read claim ${PVC_NAME}: ${claim_lookup}" >&2
		return 1
	fi

	echo "Jobs: colmap=${SCENE_LOCAL_COLMAP_JOB} train=${SCENE_LOCAL_TRAIN_JOB} upload=${SCENE_LOCAL_UPLOAD_JOB} (WAIT_FOR_JOBS=${WAIT_FOR_JOBS})" >&2

	submit_optional_staged_scene_job \
		"$RUN_COLMAP" \
		"${tmpdir}/colmap-sfm.job.yaml" \
		"$namespace" \
		"$SCENE_LOCAL_COLMAP_JOB" \
        "$([[ "$RUN_TRAIN" == "1" ]] && printf required || printf %s "$SCENE_LOCAL_JOB_WAIT_MODE")"

	submit_optional_staged_scene_job \
		"$RUN_TRAIN" \
		"${tmpdir}/train-3dgs.job.yaml" \
		"$namespace" \
		"$SCENE_LOCAL_TRAIN_JOB" \
		"$SCENE_LOCAL_JOB_WAIT_MODE"
}

# submit_local_scene_runner owns the complete operator-shell scene submission lifecycle.
#
# Args:
#   $1: Kubernetes namespace.
#
# Returns:
#   0: Render-only output or all enabled local stages completed successfully.
# The parent submitter owns scene configuration, render flags, image/GPU settings, and tmpdir.
# shellcheck disable=SC2154
submit_local_scene_runner() {
	local namespace="$1"

	# Local mode renders the concrete stage Jobs directly so operators can either inspect them,
	# apply them immediately, or hand off follow-up log watching themselves.
	stage_submit_scene_manifests_for_mode "local"

	if [[ "$RENDER_ONLY" == "1" ]]; then
		print_render_only_scene_output "${tmpdir}/colmap-sfm.job.yaml"
		return 0
	fi

	if [[ "${RUN_COLMAP:-1}" == "1" ]]; then
        run_gpu_driver_preflight "colmap" "$COLMAP_IMAGE" "${COLMAP_GPU_COUNT:-1}" "${COLMAP_NODE_SELECTOR:-}" "$namespace"
    fi
	if [[ "${RUN_TRAIN:-1}" == "1" ]]; then
		run_gpu_driver_preflight "train" "$TRAIN_IMAGE" "${TRAIN_GPU_COUNT:-1}" "${TRAIN_NODE_SELECTOR:-}" "$namespace"
	fi

	# Re-render after preflight so failed hosts are also excluded from worker Jobs.
	stage_submit_scene_manifests_for_mode "local"
	if [[ -n "${COLMAP_CONFIG_SOURCE:-}" && "${RUN_COLMAP:-1}" == "1" ]]; then
        apply_file_configmap "$namespace" "$COLMAP_CONFIGMAP_NAME" --from-file="${COLMAP_CONFIG_KEY}=${COLMAP_CONFIG_SOURCE}"
    fi
    prepare_local_scene_job_state
	submit_local_scene_pipeline_jobs "$namespace"

	echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2
}
