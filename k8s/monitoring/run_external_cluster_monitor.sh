#!/usr/bin/env bash
# Purpose: Run one external cluster-monitor observation on the Mac Studio.
# Usage: launchd runs this every minute from com.ihv.external-cluster-monitor.plist.
# Environment: IHV_EXTERNAL_CLUSTER_MONITOR_ENV and _REPO locate the environment file and the
#   staged repository bundle.
# Exit: 2 when the monitor environment file is missing or unreadable, or when
#   the project venv is missing.

set -euo pipefail

# The project venv runs Homebrew Python 3.14, the repository version. The macOS python3 is
# 3.9. storage/macos/install_macos_support.sh creates the venv.
python=/Users/ihv/Library/Scripts/ihv/upload-venv/bin/python3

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

if [[ ! -x "$python" ]]; then
  echo "Missing the project venv Python: $python" >&2
  exit 2
fi

exec "$python" -m k8s.monitoring.external_cluster_monitor "$@"
