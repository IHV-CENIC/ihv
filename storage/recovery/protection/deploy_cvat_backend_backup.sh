#!/usr/bin/env bash
# Purpose: Install daily encrypted CVAT backend file backups.
# Usage: ./storage/recovery/protection/deploy_cvat_backend_backup.sh [--suspended]
# Side effects: Updates three backup CronJobs.
set -euo pipefail
suspended=false
if [[ "${1:-}" == --suspended && "$#" == 1 ]]; then
  suspended=true
elif [[ "$#" != 0 ]]; then
  printf '%s\n' 'Use no arguments or --suspended.' >&2
  exit 2
fi
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
sed "s/suspend: false$/suspend: $suspended/" \
  "$repo_root/storage/k8s/cvat-backend-backup.yaml" | kubectl apply -f -
