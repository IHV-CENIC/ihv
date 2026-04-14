#!/usr/bin/env bash
set -euo pipefail

# Submit the splat pipeline jobs for one scene/run.
#
# Modes:
# - default: render/apply the PVC + stage jobs directly from the operator shell
# - `--server`: submit the in-cluster scene-runner job that performs the same work server-side
#
# Scene defaults are loaded from YAML via `splat/scripts/scene_env.sh`. The checked-in defaults
# now point at the image tags validated around the `20260318-ptest5` COLMAP success and its
# follow-up trainer replay.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./common.sh
source "${here}/common.sh"
load_scene_config
load_storage_config

MODE="local"
if [[ "${1:-}" == "--server" ]]; then
	MODE="server"
	shift
fi

require K8S_NAMESPACE
require PVC_NAME
require SCENE_ID
require RUN_ID
require S3_BUCKET
require S3_PREFIX_OUT
require S3_SECRET_NAME

: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

ensure_secret_in_namespace "${S3_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
if [[ -n "${IMAGE_PULL_SECRET_NAME:-}" ]]; then
	ensure_secret_in_namespace "${IMAGE_PULL_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
fi

assign_k8s_scene_run_tokens "$SCENE_ID" "$RUN_ID"
SCENE_ID_K8S="$K8S_SCENE_TOKEN"
RUN_ID_K8S="$K8S_RUN_TOKEN"

# Control which stages to run.
# - RUN_COLMAP=1 RUN_TRAIN=1 (default): full pipeline
# - RUN_COLMAP=1 RUN_TRAIN=0: run only COLMAP
# - RUN_COLMAP=0 RUN_TRAIN=1: run only TRAIN (expects COLMAP outputs already on the PVC)
RUN_COLMAP="${RUN_COLMAP:-1}"
RUN_TRAIN="${RUN_TRAIN:-1}"

# If you want to render manifests but not apply anything to the cluster, set:
#   RENDER_ONLY=1
# This is useful for quickly verifying templating (e.g., GPU requests, node selectors)
# without creating Jobs.
RENDER_ONLY="${RENDER_ONLY:-0}"

# If you want to submit Jobs but not block (e.g. to tail logs yourself), set:
#   WAIT_FOR_JOBS=0
WAIT_FOR_JOBS="${WAIT_FOR_JOBS:-1}"

require_colmap_submission_inputs() {
	require COLMAP_IMAGE
	# Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set.
	if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
		echo "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)" >&2
		exit 2
	fi
	require COLMAP_PRESET
}

require_buildctx_upload_inputs() {
	if [[ -z "${S3_CONTEXT_BUCKET:-}" || -z "${S3_CONTEXT_KEY:-}" ]]; then
		echo "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload." >&2
		exit 2
	fi
}

if [[ "$MODE" == "server" ]]; then
	require TRAIN_IMAGE
	require_colmap_submission_inputs
else
	if [[ "$RUN_COLMAP" == "1" ]]; then
		require_colmap_submission_inputs
	fi

	if [[ "$RUN_TRAIN" == "1" ]]; then
		require TRAIN_IMAGE
	fi
fi

image_pull_secrets_block=""
if [[ -n "${IMAGE_PULL_SECRET_NAME:-}" ]]; then
	image_pull_secrets_block=$'      imagePullSecrets:\n        - name: '"${IMAGE_PULL_SECRET_NAME}"$'\n'
fi

namespace="$K8S_NAMESPACE"

# Optional jobs:
# - SUBMIT_BUILDCTX_UPLOAD_JOB=1: upload build context tarball to S3
SUBMIT_BUILDCTX_UPLOAD_JOB="${SUBMIT_BUILDCTX_UPLOAD_JOB:-0}"

if [[ -z "${TRAIN_UPLOAD_S3:-}" ]]; then
	TRAIN_UPLOAD_S3="1"
fi

export TRAIN_UPLOAD_S3

# Build GPU resource block for COLMAP if requested.
#
# This affects scheduling only by injecting an `nvidia.com/gpu` request/limit into the rendered
# Job YAML. Whether COLMAP itself uses the GPU is still controlled by the preset flags in
# `splat/configs/colmap.yaml`.
COLMAP_GPU_COUNT="${COLMAP_GPU_COUNT:-1}"
colmap_gpu_resources=""
if [[ "${COLMAP_GPU_COUNT}" -gt 0 ]]; then
	colmap_gpu_resources="nvidia.com/gpu: \"${COLMAP_GPU_COUNT}\""
fi

# Build node affinity blocks if requested
build_node_selector_block() {
	local selector="${1:-}"

	if [[ -z "$selector" ]]; then
		return 0
	fi

	printf '      nodeSelector:\n        %s\n' "$selector"
}

colmap_node_affinity="$(build_node_selector_block "${COLMAP_NODE_SELECTOR:-}")"
train_node_affinity="$(build_node_selector_block "${TRAIN_NODE_SELECTOR:-}")"

build_scene_render_sed_args_common() {
	SCENE_RENDER_SED_ARGS=(
		-e "s|__PVC_NAME__|${PVC_NAME}|g"
		-e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g"
		-e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g"
		-e "s|__SCENE_ID__|${SCENE_ID}|g"
		-e "s|__SCENE_ID_K8S__|${SCENE_ID_K8S}|g"
		-e "s|__RUN_ID__|${RUN_ID}|g"
		-e "s|__RUN_ID_K8S__|${RUN_ID_K8S}|g"
		-e "s|__S3_BUCKET__|${S3_BUCKET}|g"
		-e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN:-}|g"
		-e "s|__S3_PREFIX_IN_SOURCES__|${S3_PREFIX_IN_SOURCES:-}|g"
		-e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g"
		-e "s|__S3_SYNC_INCLUDE__|$(escape_sed_replacement "${S3_SYNC_INCLUDE:-}")|g"
		-e "s|__S3_SYNC_EXCLUDE__|$(escape_sed_replacement "${S3_SYNC_EXCLUDE:-}")|g"
		-e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g"
		-e "s|__IMAGE_PULL_SECRET_NAME__|${IMAGE_PULL_SECRET_NAME:-}|g"
		-e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g"
		-e "s|__COLMAP_MATCHING__|${COLMAP_MATCHING:-}|g"
		-e "s|__COLMAP_SFM_MODE__|${COLMAP_SFM_MODE:-incremental}|g"
		-e "s|__SKIP_SFM_IF_PRESENT__|${SKIP_SFM_IF_PRESENT:-0}|g"
		-e "s|__FORCE_SFM__|${FORCE_SFM:-0}|g"
		-e "s|__COLMAP_S3_CHECKPOINT_AFTER_PHASES__|${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}|g"
		-e "s|__COLMAP_S3_CHECKPOINT_EVERY_SECONDS__|${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}|g"
		-e "s|__COLMAP_DOWNSCALE_MAX_DIM__|${COLMAP_DOWNSCALE_MAX_DIM:-}|g"
		-e "s|__COLMAP_DOWNSCALE_KEEP_ORIGINALS__|${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}|g"
		-e "s|__COLMAP_DOWNSCALE_JPEG_QUALITY__|${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}|g"
		-e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT:-1}|g"
		-e "s|__EXTRACT_VIDEO_FRAMES__|${EXTRACT_VIDEO_FRAMES:-0}|g"
		-e "s|__VIDEO_FPS__|${VIDEO_FPS:-}|g"
		-e "s|__VIDEO_FRAME_INTERVAL__|${VIDEO_FRAME_INTERVAL:-}|g"
		-e "s|__VIDEO_FRAME_QUALITY__|${VIDEO_FRAME_QUALITY:-95}|g"
		-e "s|__SAVE_CHECKPOINT_INTERVAL__|${SAVE_CHECKPOINT_INTERVAL:-5000}|g"
		-e "s|__MAX_NUM_CHECKPOINTS__|${MAX_NUM_CHECKPOINTS:-3}|g"
		-e "s|__TRAIN_S3_CHECKPOINT_EVERY_SECONDS__|${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}|g"
		-e "s|__EXPORT_ARTIFACTS__|${EXPORT_ARTIFACTS:-1}|g"
		-e "s|__EXPORT_POINT_CLOUD__|${EXPORT_POINT_CLOUD:-1}|g"
		-e "s|__EXPORT_GAUSSIAN_SPLAT__|${EXPORT_GAUSSIAN_SPLAT:-1}|g"
		-e "s|__EXPORT_VIDEO__|${EXPORT_VIDEO:-0}|g"
		-e "s|__S3_CONTEXT_BUCKET__|${S3_CONTEXT_BUCKET:-}|g"
		-e "s|__S3_CONTEXT_KEY__|${S3_CONTEXT_KEY:-}|g"
	)
}

render_scene_manifest_with_perl() {
	local src="$1"
	local perl_script="$2"

	# Replace placeholders. Use perl for the multi-line imagePullSecrets block because
	# BSD/macOS sed can't safely handle embedded newlines in the replacement string.
	IMAGE_PULL_SECRETS_BLOCK="$image_pull_secrets_block" \
		COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
		COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
		TRAIN_NODE_AFFINITY="$train_node_affinity" \
		perl -0777 -pe "$perl_script" "$src" |
		sed "${SCENE_RENDER_SED_ARGS[@]}"
}

render_local() {
	local src="$1"
	build_scene_render_sed_args_common
	SCENE_RENDER_SED_ARGS+=(
		-e "s|__TRAIN_UPLOAD_S3__|${TRAIN_UPLOAD_S3}|g"
		-e "s|__NS_PROCESS_ARGS__|$(escape_sed_replacement "${NS_PROCESS_ARGS:-}")|g"
		-e "s|__NS_TRAIN_ARGS__|$(escape_sed_replacement "${NS_TRAIN_ARGS:-}")|g"
	)
	render_scene_manifest_with_perl "$src" 's/^[ \t]*# __IMAGE_PULL_SECRETS_BLOCK__\n/$ENV{IMAGE_PULL_SECRETS_BLOCK}/m; s/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m'
}

render_server() {
	local src="$1"
	build_scene_render_sed_args_common
	SCENE_RENDER_SED_ARGS+=(
		-e "s|__K8S_NAMESPACE__|${K8S_NAMESPACE}|g"
		-e "s|__KUBECTL_IMAGE__|${KUBECTL_IMAGE:-bitnami/kubectl:latest}|g"
	)
	render_scene_manifest_with_perl "$src" 's/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m'
}

stage_submit_scene_manifests() {
	local render_fn="$1"
	shift

	if (( $# % 2 != 0 )); then
		echo "stage_submit_scene_manifests: expected template/output pairs" >&2
		return 2
	fi

	local src=""
	local staged_name=""
	while (( $# > 0 )); do
		src="$1"
		staged_name="$2"
		shift 2
		"${render_fn}" "$src" >"${tmpdir}/${staged_name}"
	done
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

if [[ "$MODE" == "server" ]]; then
	stage_submit_scene_manifests render_server \
		"${root}/k8s/rbac/scene-runner.rbac.yaml" "rbac.yaml" \
		"${root}/k8s/jobs/scene-runner.job.yaml" "runner.yaml" \
		"${root}/k8s/jobs/upload-buildctx.job.yaml" "upload-buildctx.job.yaml"

	apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "${K8S_NAMESPACE}"
	apply_staged_k8s_manifest "${tmpdir}/runner.yaml" "${K8S_NAMESPACE}"

	if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" == "1" ]]; then
		require_buildctx_upload_inputs
		apply_staged_k8s_manifest "${tmpdir}/upload-buildctx.job.yaml" "${K8S_NAMESPACE}"
	fi

	echo "Submitted scene runner job (server-side)." >&2
	echo "Track it with:" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} get job scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} logs -l job-name=scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} --all-containers --tail=200" >&2
	echo "  ./splat/scripts/check_job.sh scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} ${K8S_NAMESPACE}" >&2
	exit 0
fi

stage_submit_scene_manifests render_local \
	"${root}/configs/pvc.yaml" "pvc.yaml" \
	"${root}/k8s/jobs/colmap-sfm.job.yaml" "colmap-sfm.job.yaml" \
	"${root}/k8s/jobs/train-3dgs.job.yaml" "train-3dgs.job.yaml" \
	"${root}/k8s/jobs/upload.job.yaml" "upload.job.yaml" \
	"${root}/k8s/jobs/upload-buildctx.job.yaml" "upload-buildctx.job.yaml"

if [[ "$RENDER_ONLY" == "1" ]]; then
	echo "Rendered manifests in: ${tmpdir}" >&2
	# Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
	cat "${tmpdir}/colmap-sfm.job.yaml"
	exit 0
fi

job_wait_mode="skip"
if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
	job_wait_mode="required"
fi

apply_staged_k8s_manifest "${tmpdir}/pvc.yaml" "$namespace"

colmap_job="colmap-sfm-${SCENE_ID_K8S}-${RUN_ID_K8S}"
train_job="train-3dgs-${SCENE_ID_K8S}-${RUN_ID_K8S}"
upload_job="upload-${SCENE_ID_K8S}-${RUN_ID_K8S}"
buildctx_job="upload-buildctx"

echo "Jobs: colmap=${colmap_job} train=${train_job} upload=${upload_job} (WAIT_FOR_JOBS=${WAIT_FOR_JOBS})" >&2

if [[ "$RUN_COLMAP" == "1" ]]; then
	run_staged_k8s_job "${tmpdir}/colmap-sfm.job.yaml" "$namespace" "$colmap_job" "$job_wait_mode"
fi

if [[ "$RUN_TRAIN" == "1" ]]; then
	run_staged_k8s_job "${tmpdir}/train-3dgs.job.yaml" "$namespace" "$train_job" "$job_wait_mode"

fi

if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" == "1" ]]; then
	require_buildctx_upload_inputs
	run_staged_k8s_job "${tmpdir}/upload-buildctx.job.yaml" "$namespace" "$buildctx_job" "$job_wait_mode"
fi

echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2
