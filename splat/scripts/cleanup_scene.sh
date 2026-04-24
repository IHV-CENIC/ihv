#!/usr/bin/env bash
set -euo pipefail

# Delete the jobs associated with one scene/run.
#
# Both the current bounded job names and the older unsanitized legacy names are attempted so
# cleanup still works against runs created before the job-name compaction change.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./common.sh
source "${here}/common.sh"
load_scene_config
ensure_kubectl_binary

scene_id="${1:-${SCENE_ID:-}}"
run_id="${2:-${RUN_ID:-}}"
namespace="${K8S_NAMESPACE:-ihv-cenic}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
	echo "Usage: $0 <scene-id> <run-id>" >&2
	echo "Or set SCENE_ID/RUN_ID (loaded from SCENE_CONFIG_PATH)." >&2
	exit 2
fi

kubectl -n "$namespace" delete job "$(make_k8s_job_name "colmap-sfm" "$scene_id" "$run_id")" --ignore-not-found
kubectl -n "$namespace" delete job "$(make_k8s_job_name "train-3dgs" "$scene_id" "$run_id")" --ignore-not-found
kubectl -n "$namespace" delete job "colmap-sfm-${scene_id}-${run_id}" --ignore-not-found
kubectl -n "$namespace" delete job "train-3dgs-${scene_id}-${run_id}" --ignore-not-found
