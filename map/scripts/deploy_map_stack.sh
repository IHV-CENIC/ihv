#!/usr/bin/env bash
set -euo pipefail

namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

cd "$repo_root"
npm run map:build

kubectl -n "$namespace" create configmap map-frontend-static \
  --from-file="$repo_root/map/frontend/dist" \
  --dry-run=client -o yaml |
  kubectl apply --server-side --force-conflicts --field-manager=map-frontend-deployer -f -

kubectl -n "$namespace" apply -f "$repo_root/map/k8s/titiler.yaml"
kubectl -n "$namespace" apply -f "$repo_root/map/k8s/map-frontend.yaml"
kubectl -n "$namespace" rollout restart deployment/map-frontend

kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-frontend --timeout=180s
