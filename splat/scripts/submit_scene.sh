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
# follow-up trainer replay. This script forces scene YAML values to override stale exported
# shell defaults unless the caller explicitly sets `SCENE_CONFIG_OVERRIDE=0`.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./common.sh
source "${here}/common.sh"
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

# Build node selector blocks if requested.
build_node_selector_block() {
	local selector="${1:-}"
	local -a entries=()
	local entry key value rendered=""

	if [[ -z "$selector" ]]; then
		return 0
	fi

	IFS=',' read -r -a entries <<<"$selector"
	for entry in "${entries[@]}"; do
		entry="$(printf '%s' "$entry" | xargs)"
		if [[ -z "$entry" ]]; then
			continue
		fi

		if [[ "$entry" == *"="* ]]; then
			key="${entry%%=*}"
			value="${entry#*=}"
		elif [[ "$entry" == *":"* ]]; then
			key="${entry%%:*}"
			value="${entry#*:}"
		else
			echo "Invalid node selector entry '${entry}' (expected key=value)" >&2
			return 2
		fi

		key="$(printf '%s' "$key" | xargs)"
		value="$(printf '%s' "$value" | xargs)"
		if [[ -z "$key" || -z "$value" ]]; then
			echo "Invalid node selector entry '${entry}' (expected key=value)" >&2
			return 2
		fi

		if [[ -z "$rendered" ]]; then
			rendered+=$'      nodeSelector:\n'
		fi
		rendered+="$(printf '        %s: %s\n' "$key" "$value")"
	done

	printf '%s' "$rendered"
}

colmap_node_affinity="$(build_node_selector_block "${COLMAP_NODE_SELECTOR:-}")"
train_node_affinity="$(build_node_selector_block "${TRAIN_NODE_SELECTOR:-}")"

if [[ -n "$colmap_node_affinity" ]]; then
	colmap_node_affinity+=$'\n'
fi

if [[ -n "$train_node_affinity" ]]; then
	train_node_affinity+=$'\n'
fi

build_node_avoidance_affinity_block() {
	local hostname="${1:-}"

	if [[ -z "$hostname" ]]; then
		return 0
	fi

	cat <<EOF
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - key: kubernetes.io/hostname
                    operator: NotIn
                    values:
                      - ${hostname}
EOF
}

build_gpu_preflight_manifest() {
	local job_name="$1"
	local image="$2"
	local gpu_count="$3"
	local node_selector_block="$4"
	local avoid_node_block="$5"
	local stage_name="$6"

	cat <<EOF
apiVersion: batch/v1
kind: Job
metadata:
  name: ${job_name}
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 300
  ttlSecondsAfterFinished: 300
  template:
    spec:
      restartPolicy: Never
${image_pull_secrets_block}${node_selector_block}${avoid_node_block}
			containers:
        - name: preflight
          image: ${image}
          imagePullPolicy: IfNotPresent
          command: ["bash", "-lc"]
          args:
            - |
              set -euo pipefail

              echo "== ${stage_name} nvidia-smi =="
              nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader

              echo "== ${stage_name} CUDA runtime init =="
								python3 -c $'import ctypes,ctypes.util,sys\ncandidates=[]\nfound=ctypes.util.find_library("cudart")\nif found:\n    candidates.append(found)\ncandidates.extend(["libcudart.so.12","libcudart.so","/usr/local/cuda/lib64/libcudart.so.12","/usr/local/cuda/lib64/libcudart.so"])\nlast_error=None\nlib=None\nfor candidate in candidates:\n    try:\n        lib=ctypes.CDLL(candidate)\n        print(f"loaded cudart: {candidate}")\n        break\n    except OSError as exc:\n        last_error=exc\nif lib is None:\n    print(f"failed to load libcudart: {last_error}", file=sys.stderr)\n    sys.exit(2)\ndevice_count=ctypes.c_int(-1)\ncuda_get_device_count=lib.cudaGetDeviceCount\ncuda_get_device_count.argtypes=[ctypes.POINTER(ctypes.c_int)]\ncuda_get_device_count.restype=ctypes.c_int\nrc=cuda_get_device_count(ctypes.byref(device_count))\nprint(f"cudaGetDeviceCount rc={rc} device_count={device_count.value}")\nsys.exit(0 if rc == 0 else 1)'

              echo "OK"
          resources:
            requests:
              cpu: "250m"
              memory: "512Mi"
              nvidia.com/gpu: "${gpu_count}"
            limits:
              cpu: "250m"
              memory: "512Mi"
              nvidia.com/gpu: "${gpu_count}"
EOF
}

wait_for_gpu_preflight_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local i=0

	while :; do
		local succeeded failed
		succeeded="$(kubectl -n "$namespace" get job "$job_name" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
		failed="$(kubectl -n "$namespace" get job "$job_name" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
		succeeded="${succeeded:-0}"
		failed="${failed:-0}"

		if [[ "$succeeded" -ge 1 ]]; then
			return 0
		fi
		if [[ "$failed" -ge 1 ]]; then
			echo "GPU preflight failed: ${job_name}" >&2
			kubectl -n "$namespace" describe job "$job_name" >&2 || true
			kubectl -n "$namespace" logs -l job-name="$job_name" --all-containers --tail=80 --timestamps >&2 || true
			return 1
		fi

		i=$((i + 1))
		if [[ "$i" -ge 120 ]]; then
			echo "Timed out waiting for GPU preflight job: ${job_name}" >&2
			kubectl -n "$namespace" describe job "$job_name" >&2 || true
			return 1
		fi
		sleep 2
	done
}

run_gpu_driver_preflight() {
	local stage_name="$1"
	local image="$2"
	local gpu_count="$3"
	local selector="$4"
	local namespace="$5"
	local max_attempts="${GPU_PREFLIGHT_MAX_ATTEMPTS:-3}"
	local avoid_node=""
	local attempt=1

	if [[ "${GPU_PREFLIGHT_ENABLED:-1}" != "1" ]]; then
		echo "Skipping ${stage_name} GPU preflight (GPU_PREFLIGHT_ENABLED=0)" >&2
		return 0
	fi

	if ! [[ "$max_attempts" =~ ^[0-9]+$ ]] || [[ "$max_attempts" -lt 1 ]]; then
		echo "GPU_PREFLIGHT_MAX_ATTEMPTS must be a positive integer (got: ${max_attempts})" >&2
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
		local job_name manifest_path node_selector_block avoid_node_block failed_node
		job_name="$(make_k8s_job_name "gpu-preflight" "${SCENE_ID}-${stage_name}" "${RUN_ID}-${stage_name}-${attempt}")"
		manifest_path="${tmpdir}/gpu-preflight-${stage_name}-${attempt}.yaml"
		node_selector_block="$(build_node_selector_block "$selector")"
		avoid_node_block=""
		if [[ -n "$avoid_node" ]]; then
			avoid_node_block="$(build_node_avoidance_affinity_block "$avoid_node")"
		fi

		build_gpu_preflight_manifest "$job_name" "$image" "$gpu_count" "$node_selector_block" "$avoid_node_block" "$stage_name" |
			expand -t 2 >"$manifest_path"
		apply_staged_k8s_manifest "$manifest_path" "$namespace"

		if wait_for_gpu_preflight_job_completion "$job_name" "$namespace"; then
			echo "GPU preflight passed for ${stage_name} on attempt ${attempt}" >&2
			return 0
		fi

		failed_node="$(kubectl -n "$namespace" get pods -l job-name="$job_name" -o jsonpath='{.items[0].spec.nodeName}' 2>/dev/null || true)"
		kubectl -n "$namespace" delete job "$job_name" --ignore-not-found=true --wait=false >/dev/null 2>&1 || true
		if [[ -n "$failed_node" ]]; then
			echo "Retrying ${stage_name} GPU preflight on a different node after failure on ${failed_node}" >&2
			avoid_node="$failed_node"
		else
			echo "Retrying ${stage_name} GPU preflight" >&2
		fi
		attempt=$((attempt + 1))
	done

	echo "GPU preflight failed after ${max_attempts} attempts for ${stage_name}" >&2
	return 1
}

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

append_scene_render_sed_args_for_mode() {
	local mode="${1:-}"
	local mode_args=()

	case "$mode" in
		local)
			mode_args=(
				-e "s|__TRAIN_UPLOAD_S3__|${TRAIN_UPLOAD_S3}|g"
				-e "s|__NS_PROCESS_ARGS__|$(escape_sed_replacement "${NS_PROCESS_ARGS:-}")|g"
				-e "s|__NS_TRAIN_ARGS__|$(escape_sed_replacement "${NS_TRAIN_ARGS:-}")|g"
			)
			;;
		server)
			mode_args=(
				-e "s|__K8S_NAMESPACE__|${K8S_NAMESPACE}|g"
				-e "s|__KUBECTL_IMAGE__|${KUBECTL_IMAGE:-bitnami/kubectl:latest}|g"
			)
			;;
		*)
			echo "append_scene_render_sed_args_for_mode: unsupported mode '${mode}'" >&2
			return 2
			;;
	esac

	SCENE_RENDER_SED_ARGS+=("${mode_args[@]}")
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
	IMAGE_PULL_SECRETS_BLOCK="$image_pull_secrets_block" \
		COLMAP_GPU_RESOURCES="$colmap_gpu_resources" \
		COLMAP_NODE_AFFINITY="$colmap_node_affinity" \
		TRAIN_NODE_AFFINITY="$train_node_affinity" \
		perl -0777 -pe "$perl_script" "$src" |
		sed "${SCENE_RENDER_SED_ARGS[@]}"
}

render_scene_manifest_for_mode() {
	local mode="$1"
	local src="$2"
	local perl_script=""

	build_scene_render_sed_args_common
	append_scene_render_sed_args_for_mode "$mode"
	perl_script="$(build_scene_render_perl_script "$mode")"
	render_scene_manifest_with_perl "$src" "$perl_script"
}

stage_submit_scene_manifests() {
	local mode="$1"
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
		render_scene_manifest_for_mode "$mode" "$src" >"${tmpdir}/${staged_name}"
	done
}

stage_submit_scene_manifests_for_mode() {
	local mode="$1"
	local manifest_pairs=()

	case "$mode" in
		local)
			manifest_pairs=(
				"${root}/configs/pvc.yaml" "pvc.yaml"
				"${root}/k8s/jobs/colmap-sfm.job.yaml" "colmap-sfm.job.yaml"
				"${root}/k8s/jobs/train-3dgs.job.yaml" "train-3dgs.job.yaml"
				"${root}/k8s/jobs/upload.job.yaml" "upload.job.yaml"
				"${root}/k8s/jobs/upload-buildctx.job.yaml" "upload-buildctx.job.yaml"
			)
			;;
		server)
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

	stage_submit_scene_manifests "$mode" "${manifest_pairs[@]}"
}

submit_staged_buildctx_upload_job() {
	local mode="$1"
	local manifest_path="$2"
	local namespace="$3"
	local job_name="${4:-upload-buildctx}"
	local wait_mode="${5:-required}"

	require_buildctx_upload_inputs

	case "$mode" in
		local)
			run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"
			;;
		server)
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
	echo "  ./splat/scripts/check_job.sh ${job_name} ${namespace}" >&2
}

print_render_only_scene_output() {
	local manifest_path="$1"

	echo "Rendered manifests in: ${tmpdir}" >&2
	# Print the rendered COLMAP Job to stdout (so callers can grep for GPU resources).
	cat "$manifest_path"
}

prepare_local_scene_job_state() {
	SCENE_LOCAL_JOB_WAIT_MODE="skip"
	if [[ "$WAIT_FOR_JOBS" == "1" ]]; then
		SCENE_LOCAL_JOB_WAIT_MODE="required"
	fi

	SCENE_LOCAL_COLMAP_JOB="colmap-sfm-${SCENE_ID_K8S}-${RUN_ID_K8S}"
	SCENE_LOCAL_TRAIN_JOB="train-3dgs-${SCENE_ID_K8S}-${RUN_ID_K8S}"
	SCENE_LOCAL_UPLOAD_JOB="upload-${SCENE_ID_K8S}-${RUN_ID_K8S}"
	SCENE_LOCAL_BUILDCTX_JOB="upload-buildctx"
}

submit_local_scene_pipeline_jobs() {
	local namespace="$1"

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

	apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "$namespace"
	apply_staged_k8s_manifest "${tmpdir}/runner.yaml" "$namespace"
}

submit_server_scene_runner() {
	local namespace="$1"
	local job_name="scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}"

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
		submit_local_scene_runner "$namespace"
		;;
	*)
		echo "submit_scene.sh: unsupported mode '${MODE}'" >&2
		exit 2
		;;
esac
