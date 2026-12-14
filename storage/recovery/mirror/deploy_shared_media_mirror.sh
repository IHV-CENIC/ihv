#!/usr/bin/env bash
# Install the East and Pacific shared-media mirrors. A new schedule starts suspended for
# qualification, and an existing schedule keeps its live suspended state.
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
kubectl -n ihv-cenic get pvc ihv-data-cephfs -o json | python3 -c '
import json,sys
claim=json.load(sys.stdin)
assert claim["spec"]["storageClassName"]=="rook-cephfs-pacific"
assert claim["status"]["phase"]=="Bound"
'
for region in east pacific; do
  "$repo_root/k8s/jobs/apply_keeping_suspend.sh" \
    "$repo_root/storage/k8s/ihv-data-cephfs-${region}-mirror.yaml" ihv-cenic "ihv-data-mirror-${region}"
done
printf '%s\n' 'A new mirror schedule remains suspended until the seed and independent readback pass.'
