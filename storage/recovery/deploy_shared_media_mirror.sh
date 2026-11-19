#!/usr/bin/env bash
# Install the East and Pacific shared-media mirrors with its schedule suspended for qualification.
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
kubectl -n ihv-cenic get pvc ihv-data-cephfs -o json | python3 -c '
import json,sys
claim=json.load(sys.stdin)
assert claim["spec"]["storageClassName"]=="rook-cephfs-pacific"
assert claim["status"]["phase"]=="Bound"
'
code_manifest=$(python3 "$repo_root/k8s/runtime/immutable_code_configmap.py" \
  --namespace ihv-cenic --name-prefix ihv-data-mirror-code \
  "$repo_root/storage/recovery/shared_media_mirror.py")
code_name=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["metadata"]["name"])' <<<"$code_manifest")
printf '%s\n' "$code_manifest" | kubectl apply -f -
for region in east pacific; do
  sed "s/name: ihv-data-mirror-code$/name: $code_name/" \
    "$repo_root/storage/k8s/ihv-data-cephfs-${region}-mirror.yaml" | kubectl apply -f -
done
printf '%s\n' 'The mirror schedule remains suspended until the seed and independent readback pass.'
