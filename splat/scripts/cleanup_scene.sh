#!/usr/bin/env bash
set -euo pipefail

# Deletes jobs for a given scene/run.

scene_id="${1:-${SCENE_ID:-}}"
run_id="${2:-${RUN_ID:-}}"
namespace="${K8S_NAMESPACE:-default}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
  echo "Usage: $0 <scene-id> <run-id>" >&2
  echo "Or set SCENE_ID and RUN_ID env vars." >&2
  exit 2
fi

kubectl -n "$namespace" delete job "colmap-sfm-${scene_id}-${run_id}" --ignore-not-found
kubectl -n "$namespace" delete job "train-3dgs-${scene_id}-${run_id}" --ignore-not-found
