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

# escape_sed_repl escapes a string for safe insertion into a sed replacement.
# This keeps optional argument blobs such as `NS_PROCESS_ARGS` or `NS_TRAIN_ARGS` from being
# reinterpreted as replacement metacharacters.
# Args:
#   $1: raw string
escape_sed_repl() {
	# Escape replacement strings for sed when using a '|' delimiter.
	# Escapes: backslash, ampersand, delimiter.
	local s="$1"
	s="${s//\\/\\\\}"
	s="${s//&/\\&}"
	s="${s//|/\\|}"
	printf '%s' "$s"
}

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

if [[ "$MODE" == "server" ]]; then
	require COLMAP_IMAGE
	require TRAIN_IMAGE
	# Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
	if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
		echo "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)" >&2
		exit 2
	fi
	require COLMAP_PRESET
else
	if [[ "$RUN_COLMAP" == "1" ]]; then
		require COLMAP_IMAGE
		# Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
		if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
			echo "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)" >&2
			exit 2
		fi
		require COLMAP_PRESET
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
colmap_node_affinity=""
if [[ -n "${COLMAP_NODE_SELECTOR:-}" ]]; then
	# Simple nodeSelector (for exact matches)
	colmap_node_affinity="      nodeSelector:
        ${COLMAP_NODE_SELECTOR}
"
fi

train_node_affinity=""
if [[ -n "${TRAIN_NODE_SELECTOR:-}" ]]; then
	train_node_affinity="      nodeSelector:
        ${TRAIN_NODE_SELECTOR}
"
fi

render_local() {
	local src="$1"
	# Replace placeholders. Use perl for the multi-line imagePullSecrets block because
	# BSD/macOS sed can't safely handle embedded newlines in the replacement string.
	IMAGE_PULL_SECRETS_BLOCK="$image_pull_secrets_block" \
		COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
		COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
		TRAIN_NODE_AFFINITY="$train_node_affinity" \
		perl -0777 -pe 's/^[ \t]*# __IMAGE_PULL_SECRETS_BLOCK__\n/$ENV{IMAGE_PULL_SECRETS_BLOCK}/m; s/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m' "$src" |
		sed \
			-e "s|__PVC_NAME__|${PVC_NAME}|g" \
			-e "s|__SCENE_ID__|${SCENE_ID}|g" \
			-e "s|__SCENE_ID_K8S__|${SCENE_ID_K8S}|g" \
			-e "s|__RUN_ID__|${RUN_ID}|g" \
			-e "s|__RUN_ID_K8S__|${RUN_ID_K8S}|g" \
			-e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
			-e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN:-}|g" \
			-e "s|__S3_PREFIX_IN_SOURCES__|${S3_PREFIX_IN_SOURCES:-}|g" \
			-e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g" \
			-e "s|__S3_SYNC_INCLUDE__|$(escape_sed_repl "${S3_SYNC_INCLUDE:-}")|g" \
			-e "s|__S3_SYNC_EXCLUDE__|$(escape_sed_repl "${S3_SYNC_EXCLUDE:-}")|g" \
			-e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
			-e "s|__IMAGE_PULL_SECRET_NAME__|${IMAGE_PULL_SECRET_NAME:-}|g" \
			-e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g" \
			-e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
			-e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g" \
			-e "s|__COLMAP_MATCHING__|${COLMAP_MATCHING:-}|g" \
			-e "s|__COLMAP_SFM_MODE__|${COLMAP_SFM_MODE:-incremental}|g" \
			-e "s|__SKIP_SFM_IF_PRESENT__|${SKIP_SFM_IF_PRESENT:-0}|g" \
			-e "s|__FORCE_SFM__|${FORCE_SFM:-0}|g" \
			-e "s|__COLMAP_S3_CHECKPOINT_AFTER_PHASES__|${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}|g" \
			-e "s|__COLMAP_S3_CHECKPOINT_EVERY_SECONDS__|${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
			-e "s|__COLMAP_DOWNSCALE_MAX_DIM__|${COLMAP_DOWNSCALE_MAX_DIM:-}|g" \
			-e "s|__COLMAP_DOWNSCALE_KEEP_ORIGINALS__|${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}|g" \
			-e "s|__COLMAP_DOWNSCALE_JPEG_QUALITY__|${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}|g" \
			-e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT:-1}|g" \
			-e "s|__TRAIN_UPLOAD_S3__|${TRAIN_UPLOAD_S3}|g" \
			-e "s|__NS_PROCESS_ARGS__|$(escape_sed_repl "${NS_PROCESS_ARGS:-}")|g" \
			-e "s|__NS_TRAIN_ARGS__|$(escape_sed_repl "${NS_TRAIN_ARGS:-}")|g" \
			-e "s|__EXTRACT_VIDEO_FRAMES__|${EXTRACT_VIDEO_FRAMES:-0}|g" \
			-e "s|__VIDEO_FPS__|${VIDEO_FPS:-}|g" \
			-e "s|__VIDEO_FRAME_INTERVAL__|${VIDEO_FRAME_INTERVAL:-}|g" \
			-e "s|__VIDEO_FRAME_QUALITY__|${VIDEO_FRAME_QUALITY:-95}|g" \
			-e "s|__SAVE_CHECKPOINT_INTERVAL__|${SAVE_CHECKPOINT_INTERVAL:-5000}|g" \
			-e "s|__MAX_NUM_CHECKPOINTS__|${MAX_NUM_CHECKPOINTS:-3}|g" \
			-e "s|__TRAIN_S3_CHECKPOINT_EVERY_SECONDS__|${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
			-e "s|__EXPORT_ARTIFACTS__|${EXPORT_ARTIFACTS:-1}|g" \
			-e "s|__EXPORT_POINT_CLOUD__|${EXPORT_POINT_CLOUD:-1}|g" \
			-e "s|__EXPORT_GAUSSIAN_SPLAT__|${EXPORT_GAUSSIAN_SPLAT:-1}|g" \
			-e "s|__EXPORT_VIDEO__|${EXPORT_VIDEO:-0}|g" \
			-e "s|__S3_CONTEXT_BUCKET__|${S3_CONTEXT_BUCKET:-}|g" \
			-e "s|__S3_CONTEXT_KEY__|${S3_CONTEXT_KEY:-}|g"
}

render_server() {
	local src="$1"
	COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
		COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
		TRAIN_NODE_AFFINITY="$train_node_affinity" \
		perl -0777 -pe 's/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g; s/^[ \t]*# __NODE_AFFINITY_BLOCK__\n/$ENV{COLMAP_NODE_AFFINITY}/m; s/^[ \t]*# __TRAIN_NODE_AFFINITY_BLOCK__\n/$ENV{TRAIN_NODE_AFFINITY}/m' "$src" |
		sed \
			-e "s|__K8S_NAMESPACE__|${K8S_NAMESPACE}|g" \
			-e "s|__PVC_NAME__|${PVC_NAME}|g" \
			-e "s|__KUBECTL_IMAGE__|${KUBECTL_IMAGE:-bitnami/kubectl:latest}|g" \
			-e "s|__COLMAP_IMAGE__|${COLMAP_IMAGE}|g" \
			-e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
			-e "s|__SCENE_ID__|${SCENE_ID}|g" \
			-e "s|__SCENE_ID_K8S__|${SCENE_ID_K8S}|g" \
			-e "s|__RUN_ID__|${RUN_ID}|g" \
			-e "s|__RUN_ID_K8S__|${RUN_ID_K8S}|g" \
			-e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
			-e "s|__S3_PREFIX_IN__|${S3_PREFIX_IN:-}|g" \
			-e "s|__S3_PREFIX_IN_SOURCES__|${S3_PREFIX_IN_SOURCES:-}|g" \
			-e "s|__S3_PREFIX_OUT__|${S3_PREFIX_OUT}|g" \
			-e "s|__S3_SYNC_INCLUDE__|$(escape_sed_repl "${S3_SYNC_INCLUDE:-}")|g" \
			-e "s|__S3_SYNC_EXCLUDE__|$(escape_sed_repl "${S3_SYNC_EXCLUDE:-}")|g" \
			-e "s|__S3_SECRET_NAME__|${S3_SECRET_NAME}|g" \
			-e "s|__IMAGE_PULL_SECRET_NAME__|${IMAGE_PULL_SECRET_NAME:-}|g" \
			-e "s|__COLMAP_PRESET__|${COLMAP_PRESET}|g" \
			-e "s|__COLMAP_MATCHING__|${COLMAP_MATCHING:-}|g" \
			-e "s|__COLMAP_SFM_MODE__|${COLMAP_SFM_MODE:-incremental}|g" \
			-e "s|__SKIP_SFM_IF_PRESENT__|${SKIP_SFM_IF_PRESENT:-0}|g" \
			-e "s|__FORCE_SFM__|${FORCE_SFM:-0}|g" \
			-e "s|__COLMAP_S3_CHECKPOINT_AFTER_PHASES__|${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}|g" \
			-e "s|__COLMAP_S3_CHECKPOINT_EVERY_SECONDS__|${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
			-e "s|__COLMAP_DOWNSCALE_MAX_DIM__|${COLMAP_DOWNSCALE_MAX_DIM:-}|g" \
			-e "s|__COLMAP_DOWNSCALE_KEEP_ORIGINALS__|${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}|g" \
			-e "s|__COLMAP_DOWNSCALE_JPEG_QUALITY__|${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}|g" \
			-e "s|__TRAIN_GPU_COUNT__|${TRAIN_GPU_COUNT:-1}|g" \
			-e "s|__EXTRACT_VIDEO_FRAMES__|${EXTRACT_VIDEO_FRAMES:-0}|g" \
			-e "s|__VIDEO_FPS__|${VIDEO_FPS:-}|g" \
			-e "s|__VIDEO_FRAME_INTERVAL__|${VIDEO_FRAME_INTERVAL:-}|g" \
			-e "s|__VIDEO_FRAME_QUALITY__|${VIDEO_FRAME_QUALITY:-95}|g" \
			-e "s|__SAVE_CHECKPOINT_INTERVAL__|${SAVE_CHECKPOINT_INTERVAL:-5000}|g" \
			-e "s|__MAX_NUM_CHECKPOINTS__|${MAX_NUM_CHECKPOINTS:-3}|g" \
			-e "s|__TRAIN_S3_CHECKPOINT_EVERY_SECONDS__|${TRAIN_S3_CHECKPOINT_EVERY_SECONDS:-0}|g" \
			-e "s|__EXPORT_ARTIFACTS__|${EXPORT_ARTIFACTS:-1}|g" \
			-e "s|__EXPORT_POINT_CLOUD__|${EXPORT_POINT_CLOUD:-1}|g" \
			-e "s|__EXPORT_GAUSSIAN_SPLAT__|${EXPORT_GAUSSIAN_SPLAT:-1}|g" \
			-e "s|__EXPORT_VIDEO__|${EXPORT_VIDEO:-0}|g" \
			-e "s|__S3_CONTEXT_BUCKET__|${S3_CONTEXT_BUCKET:-}|g" \
			-e "s|__S3_CONTEXT_KEY__|${S3_CONTEXT_KEY:-}|g"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

if [[ "$MODE" == "server" ]]; then
	render_server "${root}/k8s/rbac/scene-runner.rbac.yaml" >"${tmpdir}/rbac.yaml"
	render_server "${root}/k8s/jobs/scene-runner.job.yaml" >"${tmpdir}/runner.yaml"
	render_server "${root}/k8s/jobs/upload-buildctx.job.yaml" >"${tmpdir}/upload-buildctx.job.yaml"

	kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/rbac.yaml"
	kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/runner.yaml"

	if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" == "1" ]]; then
		if [[ -z "${S3_CONTEXT_BUCKET:-}" || -z "${S3_CONTEXT_KEY:-}" ]]; then
			echo "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload." >&2
			exit 2
		fi
		kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/upload-buildctx.job.yaml"
	fi

	echo "Submitted scene runner job (server-side)." >&2
	echo "Track it with:" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} get job scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}" >&2
	echo "  kubectl -n ${K8S_NAMESPACE} logs -l job-name=scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} --all-containers --tail=200" >&2
	echo "  ./splat/scripts/check_job.sh scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S} ${K8S_NAMESPACE}" >&2
	exit 0
fi

# PVC
render_local "${root}/configs/pvc.yaml" >"${tmpdir}/pvc.yaml"

# Jobs
render_local "${root}/k8s/jobs/colmap-sfm.job.yaml" >"${tmpdir}/colmap-sfm.job.yaml"
render_local "${root}/k8s/jobs/train-3dgs.job.yaml" >"${tmpdir}/train-3dgs.job.yaml"
render_local "${root}/k8s/jobs/upload.job.yaml" >"${tmpdir}/upload.job.yaml"
render_local "${root}/k8s/jobs/upload-buildctx.job.yaml" >"${tmpdir}/upload-buildctx.job.yaml"

if [[ "$RENDER_ONLY" == "1" ]]; then
	echo "Rendered manifests in: ${tmpdir}" >&2
	# Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
	cat "${tmpdir}/colmap-sfm.job.yaml"
	exit 0
fi

kubectl -n "$namespace" apply -f "${tmpdir}/pvc.yaml"

colmap_job="colmap-sfm-${SCENE_ID_K8S}-${RUN_ID_K8S}"
train_job="train-3dgs-${SCENE_ID_K8S}-${RUN_ID_K8S}"
upload_job="upload-${SCENE_ID_K8S}-${RUN_ID_K8S}"
buildctx_job="upload-buildctx"

echo "Jobs: colmap=${colmap_job} train=${train_job} upload=${upload_job} (WAIT_FOR_JOBS=${WAIT_FOR_JOBS})" >&2

if [[ "$RUN_COLMAP" == "1" ]]; then
	kubectl -n "$namespace" apply -f "${tmpdir}/colmap-sfm.job.yaml"
	if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
		"${here}/wait_job.sh" "$colmap_job" "$namespace"
	fi
fi

if [[ "$RUN_TRAIN" == "1" ]]; then
	kubectl -n "$namespace" apply -f "${tmpdir}/train-3dgs.job.yaml"
	if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
		"${here}/wait_job.sh" "$train_job" "$namespace"
	fi

fi

if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" == "1" ]]; then
	if [[ -z "${S3_CONTEXT_BUCKET:-}" || -z "${S3_CONTEXT_KEY:-}" ]]; then
		echo "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload." >&2
		exit 2
	fi
	kubectl -n "$namespace" apply -f "${tmpdir}/upload-buildctx.job.yaml"
	if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
		"${here}/wait_job.sh" "$buildctx_job" "$namespace"
	fi
fi

echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2
