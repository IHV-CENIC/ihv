#!/usr/bin/env bash

# GPU preflight helpers used by submit_scene.sh.
#
# This file is sourced after the direct scene-identity, Kubernetes-environment, and manifest
# helpers so the scene submitter stays focused on orchestration and this file owns preflight
# Job rendering and retry logic.

# build_node_selector_block renders a Kubernetes nodeSelector stanza from a selector string.
# Args:
#   $1: selector string containing comma-separated key=value or key:value pairs
build_node_selector_block() {
	local selector="${1:-}"
	local -a entries=()
	local entry key value rendered=""

	if [[ -z "$selector" ]]; then
		return 0
	fi

	IFS=',' read -r -a entries <<<"$selector"
	for entry in "${entries[@]}"; do
		# Accept either key=value or key:value because operators often copy selectors from kubectl
		# output or notebook notes that use both forms interchangeably.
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

# build_node_avoidance_affinity_block renders a nodeAffinity stanza that avoids one hostname.
# Args:
#   $1: hostname to avoid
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

# build_gpu_preflight_manifest renders the ad-hoc GPU validation Job manifest.
# Args:
#   $1: job name
#   $2: image
#   $3: gpu count
#   $4: node selector block
#   $5: avoid-node affinity block
#   $6: stage name
build_gpu_preflight_manifest() {
	local job_name="$1"
	local image="$2"
	local gpu_count="$3"
	local node_selector_block="$4"
	local avoid_node_block="$5"
	local stage_name="$6"

	# The parent submitter assembles this optional block before invoking the sourced helper.
	# shellcheck disable=SC2154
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

# print_gpu_preflight_job_diagnostics emits the describe/log tail used by failure handling.
# Args:
#   $1: job name
#   $2: namespace
#   $3: include logs flag (1|0, default: 1)
print_gpu_preflight_job_diagnostics() {
	local job_name="$1"
	local namespace="$2"
	local include_logs="${3:-1}"

	kubectl -n "$namespace" describe job "$job_name" >&2 || true
	if [[ "$include_logs" == "1" ]]; then
		kubectl -n "$namespace" logs -l job-name="$job_name" --all-containers --tail=80 --timestamps >&2 || true
	fi
}

# wait_for_gpu_preflight_job_completion waits for the validation Job to finish.
# Args:
#   $1: job name
#   $2: namespace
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
			print_gpu_preflight_job_diagnostics "$job_name" "$namespace" 1
			return 1
		fi

		i=$((i + 1))
		if [[ "$i" -ge 120 ]]; then
			echo "Timed out waiting for GPU preflight job: ${job_name}" >&2
			print_gpu_preflight_job_diagnostics "$job_name" "$namespace" 0
			return 1
		fi
		sleep 2
	done
}

# run_gpu_driver_preflight renders and runs the GPU validation Job with retries.
# Args:
#   $1: stage name
#   $2: image
#   $3: gpu count
#   $4: node selector
#   $5: namespace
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
		# The parent submitter owns the temporary manifest directory for the complete run.
		# shellcheck disable=SC2154
		manifest_path="${tmpdir}/gpu-preflight-${stage_name}-${attempt}.yaml"
		node_selector_block="$(build_node_selector_block "$selector")"
		avoid_node_block=""
		if [[ -n "$avoid_node" ]]; then
			avoid_node_block="$(build_node_avoidance_affinity_block "$avoid_node")"
		fi

		# Expand tabs before apply so the heredoc-generated YAML keeps valid indentation even though
		# the shell source itself mixes tab-indented code with space-indented manifest content.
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
			# Avoid immediately rescheduling onto the same bad GPU node when the first preflight shows a
			# driver/runtime mismatch on only one worker.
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
