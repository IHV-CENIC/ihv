#!/usr/bin/env bash
set -euo pipefail

# Delete the Jobs associated with one scene/run.
#
# Usage:
#   splat/scripts/cleanup_scene.sh <scene-id> <run-id>
#
# Both the current bounded job names and the older unsanitized legacy names are attempted so
# cleanup still works against runs created before the job-name compaction change. This makes the
# script safe for mixed historical clusters where older and newer naming schemes may coexist.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./common.sh
source "${here}/common.sh"
# Load scene defaults before resolving args so config-driven invocations can omit explicit CLI
# parameters and still inherit SCENE_ID/RUN_ID from SCENE_CONFIG_PATH.
load_scene_config
ensure_kubectl_binary

scene_id="${1:-${SCENE_ID:-}}"
run_id="${2:-${RUN_ID:-}}"
# Keep cleanup in the same default namespace as the submit helpers unless the caller overrides it.
namespace="${K8S_NAMESPACE:-ihv-cenic}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
	echo "Usage: $0 <scene-id> <run-id>" >&2
	echo "Or set SCENE_ID/RUN_ID (loaded from SCENE_CONFIG_PATH)." >&2
	exit 2
fi

# Delete both bounded and legacy job names so operators do not need to remember which naming
# scheme was active when a particular run was submitted, or whether the run used the local
# upload stage versus the delegated server-side scene-runner wrapper.
current_job_names=(
	"$(make_k8s_job_name "colmap-sfm" "$scene_id" "$run_id")"
	"$(make_k8s_job_name "train-3dgs" "$scene_id" "$run_id")"
	"$(make_k8s_job_name "upload" "$scene_id" "$run_id")"
	"$(make_k8s_job_name "scene-runner" "$scene_id" "$run_id")"
)
legacy_job_names=(
	"colmap-sfm-${scene_id}-${run_id}"
	"train-3dgs-${scene_id}-${run_id}"
	"upload-${scene_id}-${run_id}"
	"scene-runner-${scene_id}-${run_id}"
)

for job_name in "${current_job_names[@]}" "${legacy_job_names[@]}"; do
	kubectl -n "$namespace" delete job "$job_name" --ignore-not-found
done
