#!/bin/sh
# Purpose: Install one LaunchAgent on this Mac from a staged repository bundle.
# Usage: install_launchagent.sh ENV_FILE RUNNER INSTALLED_RUNNER PLIST [--run-first] <env-text
#   remote_mac_launchagent.sh runs this file over SSH after it syncs the bundle. RUNNER and
#   PLIST are paths in the bundle. The plist file name without .plist is the agent label.
# Input: The environment text on standard input.
# Side effects: Replaces ENV_FILE with mode 0600 in a 0700 directory. Installs the runner with
#   mode 0755 and the plist with mode 0644 in ~/Library/LaunchAgents. With --run-first, runs
#   the installed runner once and ignores its result. Then reloads the agent with launchctl.
#   ~/Library/Logs/ihv holds the StandardOutPath of each IHV plist.
# Exit: 2 for a bad argument or empty input. ENV_FILE stays unchanged in both cases.

set -eu

if [ $# -lt 4 ] || [ $# -gt 5 ] || { [ $# -eq 5 ] && [ "$5" != --run-first ]; }; then
  echo "Usage: install_launchagent.sh ENV_FILE RUNNER INSTALLED_RUNNER PLIST [--run-first]" >&2
  exit 2
fi
env_file=$1
runner=$2
installed_runner=$3
plist=$4
label=$(basename "$plist" .plist)
installed_plist="$HOME/Library/LaunchAgents/$label.plist"
env_dir=$(dirname "$env_file")

mkdir -p "$env_dir" "$(dirname "$installed_runner")" "$HOME/Library/LaunchAgents" \
  "$HOME/Library/Logs/ihv"
chmod 700 "$env_dir"
# Only the environment file gets the private umask. The preflight keeps the login umask.
(umask 077 && cat >"$env_file.new")
if [ ! -s "$env_file.new" ]; then
  rm -f "$env_file.new"
  echo "The environment text is empty. $env_file stays unchanged." >&2
  exit 2
fi
chmod 600 "$env_file.new"
mv "$env_file.new" "$env_file"
install -m 0755 "$runner" "$installed_runner"
install -m 0644 "$plist" "$installed_plist"
if [ "${5:-}" = --run-first ]; then
  "$installed_runner" || true
fi

uid=$(id -u)
launchctl bootout "gui/$uid/$label" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$uid" "$installed_plist"
launchctl enable "gui/$uid/$label"
launchctl kickstart -k "gui/$uid/$label"
sleep 2
launchctl print "gui/$uid/$label"
