#!/usr/bin/env bash
# Purpose: Stage a repository bundle and install a LaunchAgent on the Mac Studio over SSH.
# Usage: From the repository root, source this file, call remote_mac_init, and then call the
#   other functions. The file also sources the failure-alert asset inventory.
# Functions:
#   remote_mac_init TARGET IDENTITY BIND_ADDRESS BUNDLE sets the SSH target and the remote
#     bundle directory. An empty BIND_ADDRESS keeps the default source address.
#   remote_mac_run ARG... runs one command on the target. Each argument is shell-quoted here.
#   remote_mac_sync PATH... copies repository-relative paths into the bundle. It adds the
#     failure-alert package and install_launchagent.sh.
#   remote_mac_install_launchagent ENV RUNNER INSTALLED_RUNNER PLIST [--run-first] runs the
#     synced install_launchagent.sh on the target. Standard input becomes ENV. RUNNER and
#     PLIST are repository-relative paths in the bundle.
# Side effects: The functions change files and launchd state on the remote host.
# Notes: Keep this file compatible with the macOS bash 3.2.

# shellcheck source=failure_logging_asset_paths.sh
source k8s/failure_logging/failure_logging_asset_paths.sh

remote_mac_init() {
  remote_mac_target=$1
  remote_mac_bundle=$4
  local identity=$2 bind_address=$3 option quote="'"
  remote_mac_ssh_options=(
    -i "$identity"
    -o BatchMode=yes
    -o ConnectTimeout=10
    -o StrictHostKeyChecking=accept-new
  )
  if [[ -n "$bind_address" ]]; then
    remote_mac_ssh_options+=(-o "BindAddress=$bind_address")
  fi
  # rsync splits its -e command on spaces and honors quotes, not backslashes. A doubled
  # quote inside a quoted word stands for one quote.
  remote_mac_rsync_ssh=ssh
  for option in "${remote_mac_ssh_options[@]}"; do
    remote_mac_rsync_ssh+=" '${option//$quote/$quote$quote}'"
  done
}

remote_mac_run() {
  local command
  printf -v command '%q ' "$@"
  # The command is fully quoted on this trusted client before the remote shell reads it.
  # shellcheck disable=SC2029
  ssh "${remote_mac_ssh_options[@]}" "$remote_mac_target" "$command"
}

remote_mac_sync() {
  local alert_assets=() relative_path
  while IFS= read -r relative_path; do
    alert_assets+=("$relative_path")
  done < <(failure_alert_asset_paths)
  remote_mac_run mkdir -p "$remote_mac_bundle"
  rsync -aR \
    --exclude __pycache__ \
    --exclude '*.pyc' \
    -e "$remote_mac_rsync_ssh" \
    "$@" \
    k8s/failure_logging/install_launchagent.sh \
    "${alert_assets[@]}" \
    "$remote_mac_target:$remote_mac_bundle/"
}

remote_mac_install_launchagent() {
  remote_mac_run /bin/sh "$remote_mac_bundle/k8s/failure_logging/install_launchagent.sh" \
    "$1" "$remote_mac_bundle/$2" "$3" "$remote_mac_bundle/$4" ${5:+"$5"}
}
