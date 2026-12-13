#!/usr/bin/env bash
# Install the East and Pacific shared-media mirrors with its schedule suspended for qualification.
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
kubectl -n ihv-cenic get pvc ihv-data-cephfs -o json | python3 -c '
import json,sys
claim=json.load(sys.stdin)
assert claim["spec"]["storageClassName"]=="rook-cephfs-pacific"
assert claim["status"]["phase"]=="Bound"
'
for region in east pacific; do
  kubectl apply -f "$repo_root/storage/k8s/ihv-data-cephfs-${region}-mirror.yaml"
done
printf '%s\n' 'The mirror schedule remains suspended until the seed and independent readback pass.'
