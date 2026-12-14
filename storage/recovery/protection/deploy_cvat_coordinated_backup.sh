#!/usr/bin/env bash
# Purpose: Install an encrypted, coordinated CVAT recovery schedule.
# Usage: ./storage/recovery/protection/deploy_cvat_coordinated_backup.sh [--enable]
# Side effects: Updates the East recovery CronJob. A new CronJob starts suspended, an existing
#   one keeps its live suspended state, and --enable starts it after recovery qualification.
set -euo pipefail
if [[ "$#" != 0 && ("${1:-}" != --enable || "$#" != 1) ]]; then
  printf '%s\n' 'Use no arguments or --enable after recovery qualification.' >&2
  exit 2
fi
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
"$repo_root/k8s/jobs/apply_keeping_suspend.sh" \
  "$repo_root/storage/k8s/cvat-coordinated-backup.yaml" ihv-cenic cvat-coordinated-backup-east "$@"
