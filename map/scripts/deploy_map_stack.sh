#!/usr/bin/env bash
set -euo pipefail

namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${MAP_FRONTEND_IMAGE:?Set MAP_FRONTEND_IMAGE to the digest emitted by build_frontend_image_in_k8s.sh.}"

if [[ ! "${MAP_FRONTEND_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_FRONTEND_IMAGE must be an immutable image digest, not a tag: ${MAP_FRONTEND_IMAGE}" >&2
  exit 2
fi

rendered_manifest="$(mktemp)"
trap 'rm -f "$rendered_manifest"' EXIT
sed "s|__MAP_FRONTEND_IMAGE__|${MAP_FRONTEND_IMAGE}|g" \
  "$repo_root/map/k8s/map-frontend.yaml" >"$rendered_manifest"

if grep -Fq '__MAP_FRONTEND_IMAGE__' "$rendered_manifest"; then
  echo "Frontend manifest image placeholder was not rendered." >&2
  exit 2
fi

kubectl -n "$namespace" apply -f "$repo_root/map/k8s/titiler.yaml"
kubectl -n "$namespace" apply -f "$rendered_manifest"

kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-frontend --timeout=180s

deployed_image="$(kubectl -n "$namespace" get deployment/map-frontend \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="nginx")].image}')"
if [[ "$deployed_image" != "$MAP_FRONTEND_IMAGE" ]]; then
  echo "map-frontend rollout did not retain requested image digest: $deployed_image" >&2
  exit 1
fi
