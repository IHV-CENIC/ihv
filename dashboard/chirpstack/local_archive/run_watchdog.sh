#!/usr/bin/env bash
# Purpose: Run one Mac Studio archive watchdog observation.
# Usage: launchd runs this every minute from com.ihv.chirpstack-archive-watchdog.plist.
# Environment: IHV_ARCHIVE_WATCHDOG_ENV and IHV_ARCHIVE_WATCHDOG_REPO locate the environment
#   file and the staged repository bundle.
# Exit: 2 when the watchdog environment file is missing or unreadable.

set -euo pipefail

watchdog_env=${IHV_ARCHIVE_WATCHDOG_ENV:-/Users/ihv/.config/ihv/chirpstack-watchdog.env}
watchdog_repo=${IHV_ARCHIVE_WATCHDOG_REPO:-/Users/ihv/chirpstack-docker/local-archive/repo}

if [[ ! -r "$watchdog_env" ]]; then
  echo "Missing readable watchdog environment: $watchdog_env" >&2
  exit 2
fi

set -a
# shellcheck disable=SC1090
source "$watchdog_env"
set +a

export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin:/usr/sbin:/sbin
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$watchdog_repo"

exec /usr/bin/python3 -m dashboard.chirpstack.local_archive.watchdog "$@"
