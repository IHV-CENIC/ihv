#!/usr/bin/env bash
# Purpose: Deploy independent S3 and Pacific backups of direct-ODM state.
# Usage: ./storage/recovery/deploy_odm_state_backup.sh
# Side effects: Updates the backup ConfigMap, CronJobs, and dedicated Pacific claim.
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
kubectl -n ihv-cenic create configmap direct-odm-state-backup \
  --from-file="$repo_root/storage/recovery/odm_state_backup.py" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f "$repo_root/storage/recovery/odm-state-backup.yaml"
