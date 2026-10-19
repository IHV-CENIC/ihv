#!/usr/bin/env bash
set -euo pipefail

# Purpose: Configure and dispatch the splat pipeline jobs for one scene/run.
# Usage: ./splat/scripts/submit_scene.sh [--server]
# Environment: SCENE_CONFIG_PATH, STORAGE_CONFIG_PATH, RUN_COLMAP, RUN_TRAIN, RENDER_ONLY,
#   WAIT_FOR_JOBS, image/GPU settings, and S3/Kubernetes settings select the submission.
# Inputs/outputs: Loads scene/storage YAML, renders run-scoped manifests, and prints Job status or
#   render-only YAML through direct lifecycle owners.
# Side effects: Synchronizes required Secrets and, unless render-only, applies Kubernetes storage,
#   RBAC, and Job resources for the selected mode.
# Exit behavior: Exits 2 for invalid configuration/mode and propagates rendering, preflight,
#   Kubernetes apply, wait, and log failures.
#
# Modes:
# - default: render/apply the PVC + stage jobs directly from the operator shell
# - `--server`: submit the in-cluster scene-runner job that performs the same work server-side
#
# This script is the main operator entrypoint for scene processing. It resolves scene/storage
# defaults, renders the staged manifests for the requested mode, and optionally waits on the Jobs
# so callers can use one command for local submission, render-only inspection, or delegated
# server-side execution.
#
# Scene defaults are loaded from YAML via `splat/scripts/scene_env.sh`. The checked-in defaults
# now point at the image tags validated around the `20260318-ptest5` COLMAP success and its
# follow-up trainer replay. This script forces scene YAML values to override stale exported
# shell defaults unless the caller explicitly sets `SCENE_CONFIG_OVERRIDE=0`.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./scene_identity.sh
source "${here}/scene_identity.sh"
# shellcheck source=./kubectl_runtime.sh
source "${here}/kubectl_runtime.sh"
# shellcheck source=./kubernetes_secret_sync.sh
source "${here}/kubernetes_secret_sync.sh"
# shellcheck source=./manifest_rendering.sh
source "${here}/manifest_rendering.sh"
# shellcheck source=./kubernetes_manifest_jobs.sh
source "${here}/kubernetes_manifest_jobs.sh"
ensure_kubectl_binary
# shellcheck source=./scene_gpu_preflight_manifest.sh
source "${here}/scene_gpu_preflight_manifest.sh"
# shellcheck source=./scene_gpu_preflight_execution.sh
source "${here}/scene_gpu_preflight_execution.sh"
# shellcheck source=./submit_scene_rendering.sh
source "${here}/submit_scene_rendering.sh"
# shellcheck source=./submit_scene_build_context.sh
source "${here}/submit_scene_build_context.sh"
# shellcheck source=./submit_scene_local_execution.sh
source "${here}/submit_scene_local_execution.sh"
# shellcheck source=./submit_scene_server_execution.sh
source "${here}/submit_scene_server_execution.sh"
if [[ -n "${SCENE_CONFIG_PATH:-}" ]]; then
	SCENE_CONFIG_OVERRIDE="${SCENE_CONFIG_OVERRIDE:-1}"
else
	SCENE_CONFIG_OVERRIDE="${SCENE_CONFIG_OVERRIDE:-0}"
fi
load_scene_config
load_storage_config
if [[ -n "${BUILD_CONTEXT_CONFIG_PATH:-}" ]]; then
	load_yaml_env "$BUILD_CONTEXT_CONFIG_PATH"
fi
load_yaml_env "${root}/configs/build_context.yaml"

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


assign_k8s_scene_run_tokens "$SCENE_ID" "$RUN_ID"
# Keep human-readable scene/run IDs for storage paths while deriving bounded Kubernetes-safe
# tokens for resource names that must fit the cluster length and character restrictions.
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

if [[ "$RUN_COLMAP" == "1" ]]; then
		require_colmap_submission_inputs
	fi

	if [[ "$RUN_TRAIN" == "1" ]]; then
		require TRAIN_IMAGE
	fi

image_pull_secrets_block=""
if [[ -n "${IMAGE_PULL_SECRET_NAME:-}" ]]; then
	image_pull_secrets_block=$'      imagePullSecrets:\n        - name: '"${IMAGE_PULL_SECRET_NAME}"$'\n'
fi

# Optional jobs:
# - SUBMIT_BUILDCTX_UPLOAD_JOB=1: upload build context tarball to S3
SUBMIT_BUILDCTX_UPLOAD_JOB="${SUBMIT_BUILDCTX_UPLOAD_JOB:-0}"
if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" == "1" ]]; then
    require_buildctx_upload_inputs
fi
if [[ -n "${COLMAP_CONFIG_SOURCE:-}" && ! -f "$COLMAP_CONFIG_SOURCE" ]]; then
    echo "COLMAP config source not found: $COLMAP_CONFIG_SOURCE" >&2
    exit 2
fi
if [[ "${RENDER_ONLY:-0}" != "1" ]]; then
: "${SECRET_SOURCE_NAMESPACE:=$(current_kubectl_namespace)}"

ensure_secret_in_namespace "${S3_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
if [[ -n "${IMAGE_PULL_SECRET_NAME:-}" ]]; then
	ensure_secret_in_namespace "${IMAGE_PULL_SECRET_NAME}" "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
fi

fi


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

colmap_node_affinity="$(build_node_selector_block "${COLMAP_NODE_SELECTOR:-}")"
train_node_affinity="$(build_node_selector_block "${TRAIN_NODE_SELECTOR:-}")"

if [[ -n "$colmap_node_affinity" ]]; then
	colmap_node_affinity+=$'\n'
fi

if [[ -n "$train_node_affinity" ]]; then
	train_node_affinity+=$'\n'
fi

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

case "$MODE" in
	server)
		submit_server_scene_runner "${K8S_NAMESPACE}"
		;;
	local)
		submit_local_scene_runner "${K8S_NAMESPACE}"
		;;
	*)
		echo "submit_scene.sh: unsupported mode '${MODE}'" >&2
		exit 2
		;;
esac
