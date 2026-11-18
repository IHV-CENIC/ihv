#!/usr/bin/env bash
# Purpose: Install daily encrypted CVAT backend file backups.
# Usage: ./storage/recovery/deploy_cvat_backend_backup.sh [--suspended]
# Side effects: Creates an immutable code ConfigMap and updates three backup CronJobs.
set -euo pipefail
suspended=false
if [[ "${1:-}" == --suspended && "$#" == 1 ]]; then
  suspended=true
elif [[ "$#" != 0 ]]; then
  printf '%s\n' 'Use no arguments or --suspended.' >&2
  exit 2
fi
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
source_paths=(
  "$repo_root/storage/recovery/cvat_backend_backup.py"
  "$repo_root/storage/recovery/cvat_backend_publication.py"
)
code_manifest=$(python3 "$repo_root/k8s/runtime/immutable_code_configmap.py" \
  --namespace ihv-cenic --name-prefix cvat-backend-backup-code "${source_paths[@]}")
code_name=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["metadata"]["name"])' <<<"$code_manifest")
printf '%s\n' "$code_manifest" | kubectl apply -f -
sed -e "s/name: cvat-backend-backup-code$/name: $code_name/" \
  -e "s/suspend: false$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-backend-backup.yaml" | kubectl apply -f -
