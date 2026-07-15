#!/usr/bin/env bash
set -euo pipefail

namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

kubectl -n "$namespace" create configmap map-frontend-static \
  --from-file=index.html="$repo_root/map/frontend/index.html" \
  --from-file=app.js="$repo_root/map/frontend/app.js" \
  --from-file=boundaries.geojson="$repo_root/map/frontend/boundaries.geojson" \
  --from-file=sensors.geojson="$repo_root/map/frontend/sensors.geojson" \
  --from-file=styles.css="$repo_root/map/frontend/styles.css" \
  --dry-run=client -o yaml |
  kubectl apply -f -

kubectl -n "$namespace" apply -f "$repo_root/map/k8s/titiler.yaml"
kubectl -n "$namespace" apply -f "$repo_root/map/k8s/map-frontend.yaml"
kubectl -n "$namespace" rollout restart deployment/map-frontend

kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-frontend --timeout=180s
