#!/usr/bin/env bash
set -euo pipefail
# Deploy the pinned TiTiler image with its source-hashed reader adapter.
namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
reader_path="$repo_root/map/tiler/ihv_titiler.py"
guard_path="$repo_root/map/tiler/public_sources.py"
reader_hash="$(cat "$reader_path" "$guard_path" | shasum -a 256 | cut -d ' ' -f 1)"
config_name="map-titiler-reader-${reader_hash:0:12}"
mkdir -p "$repo_root/tmp"
rendered="$(mktemp "$repo_root/tmp/titiler-rendered.XXXXXX")"
trap 'rm -f "$rendered"' EXIT
kubectl -n "$namespace" create configmap "$config_name" \
  --from-file="ihv_titiler.py=$reader_path" \
  --from-file="public_sources.py=$guard_path" --dry-run=client -o yaml | kubectl -n "$namespace" apply -f -
sed "s/__TITILER_READER_CONFIG__/$config_name/g" "$repo_root/map/k8s/titiler.yaml" >"$rendered"
kubectl -n "$namespace" apply -f "$rendered"
kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
