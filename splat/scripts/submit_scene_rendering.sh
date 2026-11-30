#!/usr/bin/env bash

# Purpose: Render common and mode-specific scene Job manifests from checked-in templates.
# Usage: Source before the local/server execution owners; the parent submitter owns root, tmpdir,
#   scene/storage values, and the rendered affinity/resource blocks.
# Environment: Scene, run, image, S3, COLMAP, trainer, GPU, selector, and export settings populate
#   template placeholders for local or server mode.
# Inputs/outputs: Reads checked-in Kubernetes/PVC templates and writes rendered manifests under
#   the parent submitter's temporary directory or to stdout for direct rendering calls.
# Side effects: Populates SCENE_RENDER_PLACEHOLDER_PAIRS for each render and writes staged YAML.
# Exit behavior: Returns 2 for unsupported modes or malformed template/output pairs and propagates
#   Perl and placeholder-rendering failures.
# shellcheck source=./scene_node_policy.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scene_node_policy.sh"

build_scene_render_placeholder_pairs_common() {
	# Centralize placeholder expansion so both local and server modes render from the same base set
	# of scene/storage values before mode-specific substitutions are layered in.
	SCENE_RENDER_PLACEHOLDER_PAIRS=(
        SCENE_ID "${SCENE_ID:-}"
        SCENE_WORK_DIR "${SCENE_WORK_DIR:-}"
        SCENE_SCRATCH_DIR "${SCENE_SCRATCH_DIR:-}"
        PVC_STORAGE_CLASS "${PVC_STORAGE_CLASS:-}"
        PVC_ACCESS_MODE "${PVC_ACCESS_MODE:-}"
        PVC_STORAGE_SIZE "${PVC_STORAGE_SIZE:-}"
        COLMAP_CONFIGMAP_NAME "${COLMAP_CONFIGMAP_NAME:-}"
        COLMAP_CONFIG_KEY "${COLMAP_CONFIG_KEY:-}"
        COLMAP_CONFIG_SOURCE "${COLMAP_CONFIG_SOURCE:-}"
        SCENE_RUNNER_SERVICE_ACCOUNT "${SCENE_RUNNER_SERVICE_ACCOUNT:-}"
        SCENE_JOB_BACKOFF_LIMIT "${SCENE_JOB_BACKOFF_LIMIT:-}"
        SCENE_IMAGE_PULL_POLICY "${SCENE_IMAGE_PULL_POLICY:-}"
        SCENE_WAIT_ATTEMPTS "${SCENE_WAIT_ATTEMPTS:-}"
        SCENE_WAIT_INTERVAL "${SCENE_WAIT_INTERVAL:-}"
        ARTIFACT_UPLOAD_IMAGE "${ARTIFACT_UPLOAD_IMAGE:-}"
        NS_METHOD "${NS_METHOD:-}"
        SKIP_PROCESS_DATA "${SKIP_PROCESS_DATA:-}"
        CLEANUP_INPUTS "${CLEANUP_INPUTS:-}"
        LOCAL_SCRATCH "${LOCAL_SCRATCH:-}"
        RUN_UNDISTORT "${RUN_UNDISTORT:-}"
        EXPORT_POINT_CLOUD_ARGS "${EXPORT_POINT_CLOUD_ARGS:-}"
        EXPORT_GAUSSIAN_SPLAT_ARGS "${EXPORT_GAUSSIAN_SPLAT_ARGS:-}"
        EXPORT_VIDEO_ARGS "${EXPORT_VIDEO_ARGS:-}"

		PVC_NAME "${PVC_NAME}"
		COLMAP_IMAGE "${COLMAP_IMAGE}"
		TRAIN_IMAGE "${TRAIN_IMAGE}"
		COLMAP_CPU_REQUEST "${COLMAP_CPU_REQUEST}"
		COLMAP_CPU_LIMIT "${COLMAP_CPU_LIMIT}"
		COLMAP_MEMORY_REQUEST "${COLMAP_MEMORY_REQUEST}"
		COLMAP_MEMORY_LIMIT "${COLMAP_MEMORY_LIMIT}"
		TRAIN_CPU_REQUEST "${TRAIN_CPU_REQUEST}"
		TRAIN_CPU_LIMIT "${TRAIN_CPU_LIMIT}"
		TRAIN_MEMORY_REQUEST "${TRAIN_MEMORY_REQUEST}"
		TRAIN_MEMORY_LIMIT "${TRAIN_MEMORY_LIMIT}"
		SCENE_RUNNER_CPU "${SCENE_RUNNER_CPU}"
		SCENE_RUNNER_MEMORY "${SCENE_RUNNER_MEMORY}"
		LOCAL_COLMAP_EPHEMERAL_STORAGE "${LOCAL_COLMAP_EPHEMERAL_STORAGE}"
		LOCAL_TRAIN_EPHEMERAL_STORAGE "${LOCAL_TRAIN_EPHEMERAL_STORAGE}"
		ARTIFACT_UPLOAD_CPU_REQUEST "${ARTIFACT_UPLOAD_CPU_REQUEST}"
		ARTIFACT_UPLOAD_CPU_LIMIT "${ARTIFACT_UPLOAD_CPU_LIMIT}"
		ARTIFACT_UPLOAD_MEMORY "${ARTIFACT_UPLOAD_MEMORY}"
		SCENE_ID "${SCENE_ID}"
		SCENE_ID_K8S "${SCENE_ID_K8S}"
		RUN_ID "${RUN_ID}"
		RUN_ID_K8S "${RUN_ID_K8S}"
		S3_BUCKET "${S3_BUCKET}"
		S3_PREFIX_IN "${S3_PREFIX_IN:-}"
		S3_PREFIX_IN_SOURCES "${S3_PREFIX_IN_SOURCES:-}"
		S3_PREFIX_OUT "${S3_PREFIX_OUT}"
		S3_SYNC_INCLUDE "${S3_SYNC_INCLUDE:-}"
		S3_SYNC_EXCLUDE "${S3_SYNC_EXCLUDE:-}"
		S3_SECRET_NAME "${S3_SECRET_NAME}"
		IMAGE_PULL_SECRET_NAME "${IMAGE_PULL_SECRET_NAME:-}"
		COLMAP_PRESET "${COLMAP_PRESET}"
		COLMAP_MATCHING "${COLMAP_MATCHING:-}"
		COLMAP_CAMERA_PARAMS "${COLMAP_CAMERA_PARAMS:-}"
		COLMAP_MASK_PATH "${COLMAP_MASK_PATH:-}"
		COLMAP_RIG_CONFIG "${COLMAP_RIG_CONFIG:-}"
		COLMAP_EXTRA_PAIRS "${COLMAP_EXTRA_PAIRS:-}"
		COLMAP_MAPPER_USE_GPU "${COLMAP_MAPPER_USE_GPU:-0}"
		COLMAP_MAPPER_INPUT_PATH "${COLMAP_MAPPER_INPUT_PATH:-}"
		COLMAP_MAPPER_IMAGE_LIST "${COLMAP_MAPPER_IMAGE_LIST:-}"
		COLMAP_MAPPER_NUM_THREADS "${COLMAP_MAPPER_NUM_THREADS:-}"
		COLMAP_SNAPSHOT_FRAMES_FREQ "${COLMAP_SNAPSHOT_FRAMES_FREQ:-0}"
		COLMAP_SNAPSHOT_PATH "${COLMAP_SNAPSHOT_PATH:-}"
		COLMAP_GPU_COUNT "${COLMAP_GPU_COUNT:-1}"
		COLMAP_SFM_MODE "${COLMAP_SFM_MODE:-incremental}"
		SKIP_SFM_IF_PRESENT "${SKIP_SFM_IF_PRESENT:-0}"
		FORCE_SFM "${FORCE_SFM:-0}"
		COLMAP_S3_CHECKPOINT_AFTER_PHASES "${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}"
		COLMAP_S3_CHECKPOINT_EVERY_SECONDS "${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}"
		COLMAP_DOWNSCALE_MAX_DIM "${COLMAP_DOWNSCALE_MAX_DIM:-}"
		COLMAP_DOWNSCALE_KEEP_ORIGINALS "${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}"
		COLMAP_DOWNSCALE_JPEG_QUALITY "${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}"
		TRAIN_GPU_COUNT "${TRAIN_GPU_COUNT:-1}"
		EXTRACT_VIDEO_FRAMES "${EXTRACT_VIDEO_FRAMES:-0}"
		VIDEO_FPS "${VIDEO_FPS:-}"
		VIDEO_FRAME_INTERVAL "${VIDEO_FRAME_INTERVAL:-}"
		VIDEO_FRAME_QUALITY "${VIDEO_FRAME_QUALITY:-95}"
		SAVE_CHECKPOINT_INTERVAL "${SAVE_CHECKPOINT_INTERVAL:-5000}"
		MAX_NUM_CHECKPOINTS "${MAX_NUM_CHECKPOINTS:-3}"
		TRAIN_S3_CHECKPOINT_EVERY_SECONDS "${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}"
		EXPORT_ARTIFACTS "${EXPORT_ARTIFACTS:-1}"
		EXPORT_POINT_CLOUD "${EXPORT_POINT_CLOUD:-1}"
		EXPORT_GAUSSIAN_SPLAT "${EXPORT_GAUSSIAN_SPLAT:-1}"
		EXPORT_VIDEO "${EXPORT_VIDEO:-0}"
		BUILD_CONTEXT_JOB_NAME "${BUILD_CONTEXT_JOB_NAME}"
		BUILD_CONTEXT_CONFIGMAP_NAME "${BUILD_CONTEXT_CONFIGMAP_NAME}"
		BUILD_CONTEXT_UPLOAD_IMAGE "${BUILD_CONTEXT_UPLOAD_IMAGE}"
		BUILD_CONTEXT_UPLOAD_CPU "${BUILD_CONTEXT_UPLOAD_CPU}"
		BUILD_CONTEXT_UPLOAD_MEMORY "${BUILD_CONTEXT_UPLOAD_MEMORY}"
		BUILD_CONTEXT_ARCHIVE_KEY "${BUILD_CONTEXT_ARCHIVE_KEY}"
		BUILD_CONTEXT_MOUNT_PATH "${BUILD_CONTEXT_MOUNT_PATH}"
		S3_CONTEXT_BUCKET "${S3_CONTEXT_BUCKET:-}"
		S3_CONTEXT_KEY "${S3_CONTEXT_KEY:-}"
	)
}

append_scene_render_placeholder_pairs_for_mode() {
	local mode="${1:-}"
	local mode_pairs=()

	case "$mode" in
	local)
		# Local mode renders the direct COLMAP/TRAIN/upload Jobs that the operator shell applies.
		mode_pairs=(
			TRAIN_UPLOAD_S3 "${TRAIN_UPLOAD_S3}"
			NS_PROCESS_ARGS "${NS_PROCESS_ARGS:-}"
			NS_TRAIN_ARGS "${NS_TRAIN_ARGS:-}"
		)
		;;
	server)
		# Server mode renders only the scene-runner wrapper so the in-cluster job performs the
		# downstream submission steps on behalf of the operator workstation.
		mode_pairs=(
			K8S_NAMESPACE "${K8S_NAMESPACE}"
            RUN_COLMAP "${RUN_COLMAP}"
            RUN_TRAIN "${RUN_TRAIN}"
            COLMAP_JOB_MANIFEST "${COLMAP_JOB_MANIFEST:-}"
            TRAIN_JOB_MANIFEST "${TRAIN_JOB_MANIFEST:-}"
			KUBECTL_IMAGE "${KUBECTL_IMAGE:-alpine/k8s:1.34.9}"
		)
		;;
	*)
		echo "append_scene_render_placeholder_pairs_for_mode: unsupported mode '${mode}'" >&2
		return 2
		;;
	esac

	SCENE_RENDER_PLACEHOLDER_PAIRS+=("${mode_pairs[@]}")
}

build_scene_render_perl_script() {
	local mode="${1:-}"
	local common_script='s/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ 	]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ 	]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m'
	local prefix=""

	case "$mode" in
	local)
		prefix='s/^[ 	]*# __IMAGE_PULL_SECRETS_BLOCK__\n/$ENV{IMAGE_PULL_SECRETS_BLOCK}/m; '
		;;
	server)
		if [[ "${K8S_NAMESPACE:-}" == "ihv-cenic" && "${PERSIST_FAILURE_LOGS:-0}" == "1" &&
			( "${RUN_COLMAP:-0}" == "1" || "${RUN_TRAIN:-0}" == "1" ) ]]; then
			prefix='s/^[ \t]*# __SUBMISSION_ARCHIVE_(?:BEGIN|END)__\n//mg; '
		else
			prefix='s/^[ \t]*# __SUBMISSION_ARCHIVE_BEGIN__\n.*?^[ \t]*# __SUBMISSION_ARCHIVE_END__\n//msg; '
		fi
		;;
	*)
		echo "build_scene_render_perl_script: unsupported mode '${mode}'" >&2
		return 2
		;;
	esac

	printf '%s%s' "$prefix" "$common_script"
}

render_scene_manifest_with_perl() {
	local src="$1"
	local perl_script="$2"

	# Replace placeholders. Use perl for the multi-line imagePullSecrets block because
	# BSD/macOS sed can't safely handle embedded newlines in the replacement string.
	# The parent submitter prepares all four rendering blocks before invoking this sourced helper.
	# shellcheck disable=SC2154
	IMAGE_PULL_SECRETS_BLOCK="$image_pull_secrets_block" \
		COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
		COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
		TRAIN_NODE_AFFINITY="$train_node_affinity" \
		perl -0777 -pe "$perl_script" "$src" |
		render_placeholder_template /dev/stdin "${SCENE_RENDER_PLACEHOLDER_PAIRS[@]}"
}

render_scene_manifest_for_mode() {
	local mode="$1"
	local src="$2"
	local perl_script=""

	build_scene_render_placeholder_pairs_common
	append_scene_render_placeholder_pairs_for_mode "$mode"
	perl_script="$(build_scene_render_perl_script "$mode")"
	local stage="worker"
	case "${src##*/}" in
	colmap-sfm.job.yaml) stage="colmap" ;;
	train-3dgs.job.yaml) stage="train" ;;
	esac
	render_scene_manifest_with_perl "$src" "$perl_script" | constrain_scene_job_nodes "$stage"
}

stage_submit_scene_manifests() {
	local mode="$1"
	shift

	if (($# % 2 != 0)); then
		echo "stage_submit_scene_manifests: expected template/output pairs" >&2
		return 2
	fi

	local src=""
	local staged_name=""
	while (($# > 0)); do
		src="$1"
		staged_name="$2"
		shift 2
		# The parent submitter owns the temporary manifest directory for the complete run.
		# shellcheck disable=SC2154
		render_scene_manifest_for_mode "$mode" "$src" >"${tmpdir}/${staged_name}"
	done
}

stage_submit_scene_manifests_for_mode() {
	local mode="$1"
	local manifest_pairs=()

	case "$mode" in
	local)
		# The parent submitter resolves the repository root before sourcing this helper.
		# shellcheck disable=SC2154
		manifest_pairs=(
			"${root}/configs/pvc.yaml" "pvc.yaml"
			"${root}/k8s/jobs/colmap-sfm.job.yaml" "colmap-sfm.job.yaml"
			"${root}/k8s/jobs/train-3dgs.job.yaml" "train-3dgs.job.yaml"
			"${root}/k8s/jobs/upload.job.yaml" "upload.job.yaml"
			"${root}/k8s/jobs/upload-buildctx.job.yaml" "upload-buildctx.job.yaml"
		)
		;;
	server)
		# The parent submitter resolves the repository root before sourcing this helper.
		# shellcheck disable=SC2154
		manifest_pairs=(
			"${root}/k8s/rbac/scene-runner.rbac.yaml" "rbac.yaml"
			"${root}/k8s/jobs/scene-runner.job.yaml" "runner.yaml"
			"${root}/k8s/jobs/upload-buildctx.job.yaml" "upload-buildctx.job.yaml"
		)
		;;
	*)
		echo "stage_submit_scene_manifests_for_mode: unsupported mode '${mode}'" >&2
		return 2
		;;
	esac

	if [[ "$mode" == "server" ]]; then
        render_scene_manifest_for_mode local "${root}/k8s/jobs/colmap-sfm.job.yaml" >"${tmpdir}/colmap-sfm.job.yaml"
        render_scene_manifest_for_mode local "${root}/k8s/jobs/train-3dgs.job.yaml" >"${tmpdir}/train-3dgs.job.yaml"
        COLMAP_JOB_MANIFEST="$(base64 <"${tmpdir}/colmap-sfm.job.yaml" | tr -d '\n')"
        TRAIN_JOB_MANIFEST="$(base64 <"${tmpdir}/train-3dgs.job.yaml" | tr -d '\n')"
    fi
    stage_submit_scene_manifests "$mode" "${manifest_pairs[@]}"
}
