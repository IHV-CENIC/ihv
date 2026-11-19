#!/usr/bin/env bash
set -euo pipefail
# Deploy TiTiler with its image-owned reader.
namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 "$repo_root/k8s/runtime/manifest_namespace.py" --namespace "$namespace" \
  "$repo_root/map/k8s/titiler.yaml" | kubectl -n "$namespace" apply -f -
kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
