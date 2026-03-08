#!/usr/bin/env bash
set -euo pipefail

# Deletes jobs for a given scene/run.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./common.sh
source "${here}/common.sh"
load_scene_config

scene_id="${1:-${SCENE_ID:-}}"
run_id="${2:-${RUN_ID:-}}"
namespace="${K8S_NAMESPACE:-ihv-cenic}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
	echo "Usage: $0 <scene-id> <run-id>" >&2
	echo "Or set SCENE_ID/RUN_ID (loaded from SCENE_CONFIG_PATH)." >&2
	exit 2
fi

kubectl -n "$namespace" delete job "colmap-sfm-${scene_id}-${run_id}" --ignore-not-found
kubectl -n "$namespace" delete job "train-3dgs-${scene_id}-${run_id}" --ignore-not-found
