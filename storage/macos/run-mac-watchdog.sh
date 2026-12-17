#!/usr/bin/env bash
# Purpose: Run one Mac Studio archive watchdog observation, or one Nextcloud audit agent pass.
# Usage: launchd runs this every minute as run-chirpstack-archive-watchdog.sh from
#   com.ihv.chirpstack-archive-watchdog.plist, and every 5 minutes as
#   run-nextcloud-temp-audit.sh from com.ihv.nextcloud-temp-audit.plist. The installed file
#   name selects the module, so the install preflight of each agent runs its own module.
#   Before the module runs, the log of the agent starts again each month, and the old month
#   moves to ~/Library/Logs/ihv/archive, compressed (storage.scripts.mac_watchdog.log_rotation).
# Environment: IHV_ARCHIVE_WATCHDOG_ENV and IHV_ARCHIVE_WATCHDOG_REPO locate the environment
#   file and the staged repository bundle. IHV_WATCHDOG_LOG_DIR holds the agent logs.
# Exit: 2 when the watchdog environment file is missing or unreadable, or when
#   the project venv is missing.

set -euo pipefail

# The project venv runs Homebrew Python 3.14, the repository version. The macOS python3 is
# 3.9. storage/macos/install_macos_support.sh creates the venv.
python=/Users/ihv/Library/Scripts/ihv/upload-venv/bin/python3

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

if [[ ! -x "$python" ]]; then
  echo "Missing the project venv Python: $python" >&2
  exit 2
fi

# Each name and log path must match the StandardOutPath of its LaunchAgent plist.
case "$(basename "$0")" in
  run-nextcloud-temp-audit.sh)
    module=storage.scripts.mac_watchdog.watchdog_nextcloud_audit
    log_name=nextcloud-temp-audit.log
    ;;
  *)
    module=storage.scripts.mac_watchdog.watchdog
    log_name=chirpstack-archive-watchdog.log
    ;;
esac
log_dir=${IHV_WATCHDOG_LOG_DIR:-/Users/ihv/Library/Logs/ihv}
# A failed rotation must not stop the check, so it only writes an error line to the log.
"$python" -m storage.scripts.mac_watchdog.log_rotation "$log_dir/$log_name" ||
  echo "Log rotation failed for $log_dir/$log_name" >&2
exec "$python" -m "$module" "$@"
