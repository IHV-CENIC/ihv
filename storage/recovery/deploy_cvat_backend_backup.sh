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
code_hash=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' \
  "$repo_root/storage/recovery/cvat_backend_backup.py")
code_name="cvat-backend-backup-code-$code_hash"
kubectl -n ihv-cenic create configmap "$code_name" \
  --from-file="$repo_root/storage/recovery/cvat_backend_backup.py" --dry-run=client -o json |
  python3 -c 'import json,sys; x=json.load(sys.stdin); x["immutable"]=True; print(json.dumps(x))' |
  kubectl apply -f -
sed -e "s/name: cvat-backend-backup-code$/name: $code_name/" \
  -e "s/suspend: false$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-backend-backup.yaml" | kubectl apply -f -
