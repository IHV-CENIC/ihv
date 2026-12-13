#!/usr/bin/env bash
# Purpose: Deploy independent S3, Pacific, and East backups of direct-ODM state.
# Usage: ./storage/recovery/protection/deploy_odm_state_backup.sh
# Side effects: Updates the backup CronJobs and dedicated regional claims.
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
kubectl apply -f "$repo_root/storage/recovery/protection/odm-state-backup.yaml"
