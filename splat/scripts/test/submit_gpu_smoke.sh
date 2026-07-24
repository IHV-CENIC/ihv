#!/usr/bin/env bash
set -euo pipefail

# Submit a simple GPU smoke-test Job using the trainer image.
#
# This is the quick preflight for registry access and basic CUDA/PyTorch availability before
# starting a full training run.
# Required env vars (loaded from configs/scene.yaml by default):
#   K8S_NAMESPACE
#   TRAIN_IMAGE
# Optional:
#   TRAIN_GPU_COUNT (default: 1)
#   RUN_ID (default: timestamp)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=../scene_identity.sh
source "${root}/scripts/scene_identity.sh"
load_scene_config

require K8S_NAMESPACE
require TRAIN_IMAGE

run_id="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"
gpu_count="${TRAIN_GPU_COUNT:-1}"
namespace="$K8S_NAMESPACE"

# Render the checked-in smoke-test Job template by replacing its placeholder tokens with the
# current run/image settings.
# Args:
#   $1: template file path
render() {
	local src="$1"
	sed \
		-e "s|__RUN_ID__|${run_id}|g" \
		-e "s|__TRAIN_IMAGE__|${TRAIN_IMAGE}|g" \
		-e "s|__TRAIN_GPU_COUNT__|${gpu_count}|g" \
		"$src"
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render "${root}/k8s/jobs/gpu-smoke.job.yaml" >"${tmpdir}/gpu-smoke.job.yaml"

kubectl -n "$namespace" apply -f "${tmpdir}/gpu-smoke.job.yaml"

echo "Submitted: gpu-smoke-${run_id}" >&2
echo "Logs: kubectl -n ${namespace} logs -f job/gpu-smoke-${run_id}" >&2
