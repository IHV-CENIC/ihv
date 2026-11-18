#!/usr/bin/env bash
# Purpose: Query current or retained alert history as newest-first JSON Lines.
# Usage: ./k8s/monitoring/query_alert_delivery_audit.sh [--source archive|map-history]
#   [--since RFC3339] [--limit N]
# Environment: IHV_ALERT_AUDIT_NAMESPACE, _SINCE, and _LIMIT.
# Output: One JSON object per line, newest first. Exit: 2 for invalid CLI arguments.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
exec "${PYTHON:-python3}" "$repo_root/k8s/monitoring/alert_delivery_audit_query.py" "$@"
