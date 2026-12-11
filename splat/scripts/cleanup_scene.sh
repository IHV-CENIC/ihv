#!/usr/bin/env bash
set -euo pipefail

# Delete the Jobs associated with one scene/run.
#
# Usage:
#   splat/scripts/cleanup_scene.sh <scene-id> <run-id>
#
# The current submit flow always uses the shared bounded job-name helpers, so cleanup only
# targets those canonical names.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./scene_identity.sh
source "${here}/scene_identity.sh"
# shellcheck source=../../k8s/runtime/kubectl_runtime.sh
source "${here}/../../k8s/runtime/kubectl_runtime.sh"
# Load scene defaults before resolving args so config-driven invocations can omit explicit CLI
# parameters and still inherit SCENE_ID/RUN_ID from SCENE_CONFIG_PATH.
load_scene_config
ensure_kubectl_binary

scene_id="${1:-${SCENE_ID:-}}"
run_id="${2:-${RUN_ID:-}}"
# Keep cleanup in the same default namespace as the submit helpers unless the caller overrides it.
namespace="${K8S_NAMESPACE:?set K8S_NAMESPACE}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
	echo "Usage: $0 <scene-id> <run-id>" >&2
	echo "Or set SCENE_ID/RUN_ID (loaded from SCENE_CONFIG_PATH)." >&2
	exit 2
fi

job_prefixes=(colmap-sfm train-3dgs upload scene-runner)
job_names=()
for job_prefix in "${job_prefixes[@]}"; do
	job_names+=("$(make_k8s_job_name "$job_prefix" "$scene_id" "$run_id")")
done

for job_name in "${job_names[@]}"; do
	kubectl -n "$namespace" delete job "$job_name" --ignore-not-found
done
