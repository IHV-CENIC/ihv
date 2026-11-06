#!/usr/bin/env bash
# Purpose: Install an encrypted, coordinated CVAT recovery schedule.
# Usage: ./storage/recovery/deploy_cvat_coordinated_backup.sh [--enable]
# Side effects: Creates immutable code and updates the East recovery CronJob.
set -euo pipefail
suspended=true
if [[ "${1:-}" == --enable && "$#" == 1 ]]; then
  suspended=false
elif [[ "$#" != 0 ]]; then
  printf '%s\n' 'Use no arguments or --enable after recovery qualification.' >&2
  exit 2
fi
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
source_paths=(
  "$repo_root/storage/recovery/byte_samples.py"
  "$repo_root/storage/recovery/cvat_backend_backup.py"
  "$repo_root/storage/recovery/cvat_backend_publication.py"
  "$repo_root/storage/recovery/cvat_cloud_copy.py"
  "$repo_root/storage/recovery/cvat_coordinated_backup.py"
  "$repo_root/storage/recovery/s3_version_copy.py"
  "$repo_root/storage/s3_object_metadata.py"
  "$repo_root/common/__init__.py"
  "$repo_root/common/redis_protocol.py"
)
arguments=()
for source_path in "${source_paths[@]}"; do
  arguments+=("--from-file=$source_path")
done
code_hash=$(python3 - "${source_paths[@]}" <<'PYHASH'
from pathlib import Path
import hashlib
import sys
files = [Path(path) for path in sys.argv[1:]]
digest = hashlib.sha256()
for path in files:
    digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
print(digest.hexdigest())
PYHASH
)
code_name="cvat-coordinated-backup-code-$code_hash"
kubectl -n ihv-cenic create configmap "$code_name" "${arguments[@]}" --dry-run=client -o json |
  python3 -c 'import json,sys; x=json.load(sys.stdin); x["immutable"]=True; print(json.dumps(x))' |
  kubectl apply -f -
sed -e "s/name: cvat-coordinated-backup-code$/name: $code_name/" \
  -e "s/suspend: true$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-coordinated-backup.yaml" | kubectl apply -f -
