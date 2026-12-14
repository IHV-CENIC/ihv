#!/usr/bin/env bash

# Purpose: Render node placement and Kubernetes Job manifests for Splat GPU preflights.
# Usage: Source before scene_gpu_preflight_execution.sh and before rendering scene node selectors.
# Environment: No environment values are read directly.
# Inputs/outputs: Accepts selector, Job, image, GPU, pull-secret, and failed-node settings; emits
#   YAML fragments or a complete preflight Job manifest on stdout.
# Side effects: None; every function is a pure renderer apart from validation diagnostics.
# Exit behavior: Returns 2 for malformed selector entries and otherwise propagates output errors.

# build_node_selector_block renders a Kubernetes nodeSelector stanza from a selector string.
#
# Args:
#   $1: Selector string containing comma-separated key=value or key:value pairs.
#
# Outputs:
#   An indented nodeSelector YAML fragment on stdout, or no output for an empty selector.
#
# Returns:
#   0: The fragment was rendered successfully.
#   2: A selector entry lacks a non-empty key or value.
build_node_selector_block() {
	local selector="${1:-}"
	local -a entries=()
	local entry key value rendered="" rendered_entry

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
		printf -v rendered_entry '        %s: %s\n' "$key" "$value"
		rendered+="$rendered_entry"
	done

	printf '%s' "$rendered"
}

# build_node_avoidance_affinity_block renders node affinity that excludes one hostname.
#
# Args:
#   $1: Hostname to avoid.
#
# Outputs:
#   An indented required nodeAffinity YAML fragment, or no output for an empty hostname.
#
# Returns:
#   0: The fragment was rendered successfully.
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

# build_gpu_preflight_manifest renders the ad-hoc GPU validation Job.
#
# Args:
#   $1: Job name.
#   $2: Container image.
#   $3: GPU count.
#   $4: Rendered nodeSelector block.
#   $5: Rendered avoid-node affinity block.
#   $6: Stage name used in diagnostics.
#   $7: Optional rendered imagePullSecrets block.
#   $8: 1 to run the GPU solver probe that COLMAP GPU mapping requires, else 0 (default).
#   $9: Run deadline in seconds (default: 900). With $10 it bounds the Pod from its start on a
#       node, so it covers the image pull and the checks. Without $10 it is the Job deadline and
#       also covers the scheduling wait.
#   $10: Optional scheduling wait in seconds. The Job deadline is the run deadline plus this wait.
#
# Outputs:
#   Complete Kubernetes Job YAML on stdout.
#
# Returns:
#   0: The manifest was rendered successfully.
build_gpu_preflight_manifest() {
	local job_name="$1"
	local image="$2"
	local gpu_count="$3"
	local node_selector_block="$4"
	local avoid_node_block="$5"
	local stage_name="$6"
	local image_pull_secrets_block="${7:-}"
	local require_gpu_solver="${8:-0}"
	local deadline_seconds="${9:-900}"
	local scheduling_wait_seconds="${10:-}"
	local job_deadline_seconds="$deadline_seconds" pod_deadline_line=""
	local pod_spec_blocks="" block solver_check=""

	# The Pod deadline counts from the Pod start on a node, so a GPU queue does not shorten the
	# run. The Job deadline counts from Job creation and caps the wait plus the run.
	if [[ -n "$scheduling_wait_seconds" ]]; then
		job_deadline_seconds=$((deadline_seconds + scheduling_wait_seconds))
		printf -v pod_deadline_line '      activeDeadlineSeconds: %s\n' "$deadline_seconds"
	fi

	# The COLMAP mapper stops at this probe only after the download, features and matching.
	# Run it here so an image without the solver fails before the stage starts.
	if [[ "$require_gpu_solver" == "1" ]]; then
		printf -v solver_check '%s\n' \
			"              echo \"== ${stage_name} GPU solver ==\"" \
			"              command -v gpu_solver_capabilities >/dev/null || { echo \"gpu_solver_capabilities is missing from this image, so GPU mapping cannot run\" >&2; exit 3; }" \
			"              gpu_solver_capabilities" \
			""
	fi

	# Command substitution strips trailing newlines from rendered fragments. Restore exactly one
	# separator between each non-empty block so multiple selectors and retry affinity stay valid.
	for block in "$image_pull_secrets_block" "$node_selector_block" "$avoid_node_block"; do
		if [[ -z "$block" ]]; then
			continue
		fi
		pod_spec_blocks+="$block"
		if [[ "$block" != *$'\n' ]]; then
			pod_spec_blocks+=$'\n'
		fi
	done

	cat <<EOF
apiVersion: batch/v1
kind: Job
metadata:
  name: ${job_name}
spec:
  backoffLimit: 0
  activeDeadlineSeconds: ${job_deadline_seconds}
  ttlSecondsAfterFinished: 300
  template:
    spec:
      restartPolicy: Never
${pod_deadline_line}${pod_spec_blocks}			containers:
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

${solver_check}              echo "OK"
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
