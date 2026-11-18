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
  "$repo_root/storage/s3/s3_object_metadata.py"
  "$repo_root/common/config/__init__.py"
  "$repo_root/common/protocols/redis_protocol.py"
)
# shellcheck source=../../k8s/failure_logging/failure_logging_asset_paths.sh
source "$repo_root/k8s/failure_logging/failure_logging_asset_paths.sh"
while IFS= read -r relative_path; do
  [[ "$relative_path" == common/config/__init__.py ]] && continue
  source_paths+=("$repo_root/$relative_path")
done < <(failure_logging_asset_paths)
code_manifest=$(python3 "$repo_root/k8s/runtime/immutable_code_configmap.py" \
  --namespace ihv-cenic --name-prefix cvat-coordinated-backup-code "${source_paths[@]}")
code_name=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["metadata"]["name"])' <<<"$code_manifest")
printf '%s\n' "$code_manifest" | kubectl apply -f -
sed -e "s/name: cvat-coordinated-backup-code$/name: $code_name/" \
  -e "s/suspend: true$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-coordinated-backup.yaml" | kubectl apply -f -
