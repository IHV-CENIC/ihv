#!/usr/bin/env bash
set -euo pipefail

# Submit the splat pipeline jobs for one scene/run.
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
# shellcheck source=./kubernetes_environment.sh
source "${here}/kubernetes_environment.sh"
# shellcheck source=./common_manifest_jobs.sh
source "${here}/common_manifest_jobs.sh"
ensure_kubectl_binary
# shellcheck source=./scene_gpu_preflight.sh
source "${here}/scene_gpu_preflight.sh"
# shellcheck source=./submit_scene_rendering.sh
source "${here}/submit_scene_rendering.sh"
if [[ -n "${SCENE_CONFIG_PATH:-}" ]]; then
	SCENE_CONFIG_OVERRIDE="${SCENE_CONFIG_OVERRIDE:-1}"
else
	SCENE_CONFIG_OVERRIDE="${SCENE_CONFIG_OVERRIDE:-0}"
fi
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

colmap_node_affinity="$(build_node_selector_block "${COLMAP_NODE_SELECTOR:-}")"
train_node_affinity="$(build_node_selector_block "${TRAIN_NODE_SELECTOR:-}")"

if [[ -n "$colmap_node_affinity" ]]; then
	colmap_node_affinity+=$'\n'
fi

if [[ -n "$train_node_affinity" ]]; then
	train_node_affinity+=$'\n'
fi

submit_staged_buildctx_upload_job() {
	local mode="$1"
	local manifest_path="$2"
	local namespace="$3"
	local job_name="${4:-upload-buildctx}"
	local wait_mode="${5:-required}"

	require_buildctx_upload_inputs

	case "$mode" in
		local)
			# Local mode submits and optionally waits on the upload Job directly from the operator
			# shell because there is no delegated scene-runner wrapper to take over afterwards.
			run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"
			;;
		server)
			# Server mode only applies the upload Job manifest here; the in-cluster scene-runner owns
			# the downstream wait/logging behavior once it starts submitting child jobs.
			apply_staged_k8s_manifest "$manifest_path" "$namespace"
			;;
		*)
			echo "submit_staged_buildctx_upload_job: unsupported mode '${mode}'" >&2
			return 2
			;;
	esac
}

submit_optional_buildctx_upload_job() {
	local mode="$1"
	local namespace="$2"
	local job_name="${3:-upload-buildctx}"
	local wait_mode="${4:-required}"

	if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" != "1" ]]; then
		return 0
	fi

	# Keep the build-context upload opt-in because most scene submissions reuse an existing context
	# bundle and do not need the extra staging job on every run.
	submit_staged_buildctx_upload_job \
		"$mode" \
		"${tmpdir}/upload-buildctx.job.yaml" \
		"$namespace" \
		"$job_name" \
		"$wait_mode"
}

submit_optional_staged_scene_job() {
	local enabled="$1"
	local manifest_path="$2"
	local namespace="$3"
	local job_name="$4"
	local wait_mode="${5:-required}"

	if [[ "$enabled" != "1" ]]; then
		return 0
	fi

	run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"
}

print_scene_runner_tracking_instructions() {
	local namespace="$1"
	local job_name="$2"

	echo "Track it with:" >&2
	echo "  kubectl -n ${namespace} get job ${job_name}" >&2
	echo "  kubectl -n ${namespace} logs -l job-name=${job_name} --all-containers --tail=200" >&2
	echo "  ./scripts/check_job.sh ${job_name} ${namespace}" >&2
}

print_render_only_scene_output() {
	local manifest_path="$1"

	echo "Rendered manifests in: ${tmpdir}" >&2
	# Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
	cat "$manifest_path"
}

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
	SCENE_LOCAL_BUILDCTX_JOB="upload-buildctx"
}

submit_local_scene_pipeline_jobs() {
	local namespace="$1"

	# Apply storage prerequisites before any Job submission so COLMAP/TRAIN pods can bind the PVC
	# immediately instead of racing the volume object creation.
	apply_staged_k8s_manifest "${tmpdir}/pvc.yaml" "$namespace"

	echo "Jobs: colmap=${SCENE_LOCAL_COLMAP_JOB} train=${SCENE_LOCAL_TRAIN_JOB} upload=${SCENE_LOCAL_UPLOAD_JOB} (WAIT_FOR_JOBS=${WAIT_FOR_JOBS})" >&2

	submit_optional_staged_scene_job \
		"$RUN_COLMAP" \
		"${tmpdir}/colmap-sfm.job.yaml" \
		"$namespace" \
		"$SCENE_LOCAL_COLMAP_JOB" \
		"$SCENE_LOCAL_JOB_WAIT_MODE"

	submit_optional_staged_scene_job \
		"$RUN_TRAIN" \
		"${tmpdir}/train-3dgs.job.yaml" \
		"$namespace" \
		"$SCENE_LOCAL_TRAIN_JOB" \
		"$SCENE_LOCAL_JOB_WAIT_MODE"

	submit_optional_buildctx_upload_job \
		"local" \
		"$namespace" \
		"$SCENE_LOCAL_BUILDCTX_JOB" \
		"$SCENE_LOCAL_JOB_WAIT_MODE"
}

apply_server_scene_manifests() {
	local namespace="$1"

	# Keep the delegated server-side path two-step so RBAC lands before the runner Job tries to
	# create child Jobs and read synced Secrets in the target namespace.
	apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "$namespace"
	apply_staged_k8s_manifest "${tmpdir}/runner.yaml" "$namespace"
}

submit_server_scene_runner() {
	local namespace="$1"
	local job_name="scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}"

	# Server mode renders only the runner-side manifests, then validates GPU scheduling inputs
	# before handing off the downstream scene submission flow to the in-cluster runner Job.
	stage_submit_scene_manifests_for_mode "server"
	run_gpu_driver_preflight "colmap" "$COLMAP_IMAGE" "${COLMAP_GPU_COUNT:-1}" "${COLMAP_NODE_SELECTOR:-}" "$namespace"
	if [[ "${RUN_TRAIN:-1}" == "1" ]]; then
		run_gpu_driver_preflight "train" "$TRAIN_IMAGE" "${TRAIN_GPU_COUNT:-1}" "${TRAIN_NODE_SELECTOR:-}" "$namespace"
	fi
	apply_server_scene_manifests "$namespace"

	submit_optional_buildctx_upload_job "server" "$namespace"

	echo "Submitted scene runner job (server-side)." >&2
	print_scene_runner_tracking_instructions "$namespace" "$job_name"
}

submit_local_scene_runner() {
	local namespace="$1"

	# Local mode renders the concrete stage Jobs directly so operators can either inspect them,
	# apply them immediately, or hand off follow-up log watching themselves.
	stage_submit_scene_manifests_for_mode "local"

	if [[ "$RENDER_ONLY" == "1" ]]; then
		print_render_only_scene_output "${tmpdir}/colmap-sfm.job.yaml"
		return 0
	fi

	run_gpu_driver_preflight "colmap" "$COLMAP_IMAGE" "${COLMAP_GPU_COUNT:-1}" "${COLMAP_NODE_SELECTOR:-}" "$namespace"
	if [[ "${RUN_TRAIN:-1}" == "1" ]]; then
		run_gpu_driver_preflight "train" "$TRAIN_IMAGE" "${TRAIN_GPU_COUNT:-1}" "${TRAIN_NODE_SELECTOR:-}" "$namespace"
	fi

	prepare_local_scene_job_state
	submit_local_scene_pipeline_jobs "$namespace"

	echo "OK: completed scene=${SCENE_ID} run=${RUN_ID}" >&2
}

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
