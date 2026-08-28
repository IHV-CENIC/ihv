#!/usr/bin/env bash
# Run one external cluster-monitor observation from launchd on the Mac Studio.

set -euo pipefail

monitor_env=${IHV_EXTERNAL_CLUSTER_MONITOR_ENV:-/Users/ihv/.config/ihv/external-cluster-monitor.env}
monitor_repo=${IHV_EXTERNAL_CLUSTER_MONITOR_REPO:-/Users/ihv/.local/share/ihv/external-cluster-monitor/repo}

if [[ ! -r "$monitor_env" ]]; then
  echo "Missing readable external cluster-monitor environment: $monitor_env" >&2
  exit 2
fi

set -a
# shellcheck disable=SC1090
source "$monitor_env"
set +a

export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$monitor_repo"

exec /usr/bin/python3 -m scripts.external_cluster_monitor "$@"
