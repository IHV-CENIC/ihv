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
arguments=()
for source_path in "${source_paths[@]}"; do
  arguments+=("--from-file=$source_path")
done
code_hash=$(python3 - "${source_paths[@]}" <<'PYHASH'
from pathlib import Path
import hashlib
import sys
digest = hashlib.sha256()
for name in sys.argv[1:]:
    path = Path(name)
    digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
print(digest.hexdigest())
PYHASH
)
code_name="cvat-backend-backup-code-$code_hash"
kubectl -n ihv-cenic create configmap "$code_name" \
  "${arguments[@]}" --dry-run=client -o json |
  python3 -c 'import json,sys; x=json.load(sys.stdin); x["immutable"]=True; print(json.dumps(x))' |
  kubectl apply -f -
sed -e "s/name: cvat-backend-backup-code$/name: $code_name/" \
  -e "s/suspend: false$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-backend-backup.yaml" | kubectl apply -f -
