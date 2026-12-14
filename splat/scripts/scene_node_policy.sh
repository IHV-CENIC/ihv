#!/usr/bin/env bash

# Purpose: Apply the shared node registry to rendered scene Jobs before submission.
# Usage: Source and pipe one manifest through constrain_scene_job_nodes <stage> [extra-avoids].
# Environment: COLMAP/TRAIN_ELIGIBLE_NODES and COLMAP/TRAIN_AVOID_NODES are comma-separated
#   hostnames; selectors and resource requests remain independent scheduling constraints.
#   GPU process scope follows the rendered Job resources, including GPU init containers.
#   The colmap and train stages name their phase, so a phase-scoped limit spares the other.
#   TRAIN_GPU_MEMORY_MIB, the GPU memory need of the scene profile, applies to the train
#   stage only. Empty or 0 adds no GPU memory selector.
# Inputs/outputs: One YAML/JSON document on stdin; constrained YAML on stdout.
# Side effects: Reads the canonical registry on every render; changes no cluster policy.
# Exit behavior: Fails closed on missing policy, conflicting pools, or malformed placement.
constrain_scene_job_nodes() {
	local stage="${1:-worker}" extra_avoids="${2:-}"
	local policy_dir policy_root python_bin pool="" avoids="" profile="dagster-runs"
	local process=""
	policy_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
	policy_root="$(cd "${policy_dir}/../.." && pwd)"
	python_bin="${PYTHON_BIN:-${PYTHON:-${policy_root}/.venv/bin/python}}"
	if [[ ! -x "$python_bin" ]] && ! command -v "$python_bin" >/dev/null 2>&1; then
		python_bin=python3
	fi
	case "$stage" in
	colmap) pool="${COLMAP_ELIGIBLE_NODES:-}"; avoids="${COLMAP_AVOID_NODES:-}"; process="video-splat-gpu" ;;
	train) pool="${TRAIN_ELIGIBLE_NODES:-}"; avoids="${TRAIN_AVOID_NODES:-}"; process="video-splat-gpu" ;;
	build) profile="ml-build"; pool="${BUILD_ELIGIBLE_NODES:-}"; avoids="${BUILD_AVOID_NODES:-}" ;;
	esac
	local policy_args=(constrain --profiles "$profile" --eligible-nodes "$pool" --avoid-nodes "${avoids},${extra_avoids}")
	if [[ -n "$process" ]]; then policy_args+=(--gpu-process "$process" --phase "$stage"); fi
	if [[ "$stage" == train && -n "${TRAIN_GPU_MEMORY_MIB:-}" ]]; then
		policy_args+=(--gpu-memory-mib "$TRAIN_GPU_MEMORY_MIB")
	fi
	"$python_bin" "${policy_root}/k8s/nodes/cluster_node_exclusions.py" "${policy_args[@]}"
}
