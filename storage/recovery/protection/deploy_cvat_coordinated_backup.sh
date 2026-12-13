#!/usr/bin/env bash
# Purpose: Install an encrypted, coordinated CVAT recovery schedule.
# Usage: ./storage/recovery/protection/deploy_cvat_coordinated_backup.sh [--enable]
# Side effects: Updates the East recovery CronJob.
set -euo pipefail
suspended=true
if [[ "${1:-}" == --enable && "$#" == 1 ]]; then
  suspended=false
elif [[ "$#" != 0 ]]; then
  printf '%s\n' 'Use no arguments or --enable after recovery qualification.' >&2
  exit 2
fi
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
sed "s/suspend: true$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-coordinated-backup.yaml" | kubectl apply -f -
