#!/usr/bin/env bash
# Install the local macOS LaunchAgent for IHV map service port-forwards.
#
# Purpose:
#   Create or refresh the per-user LaunchAgent and its stable runtime-wrapper copy for the
#   loopback Dagster, STAC API, and PostGIS tunnels. The optional Dagster reports rclone mount is
#   supervised by the same wrapper.
#
# Usage:
#   map/macos/install.sh
#
# Environment/configuration:
#   ~/.config/ihv/map-port-forwards.env is created once with defaults and is never overwritten by
#   later installs. Edit it to set MAP_NAMESPACE, local ports, restart delay, or report-mount
#   settings. The Kubernetes context and kubectl credentials are supplied by the caller.
#
# Outputs and side effects:
#   Writes ~/Library/LaunchAgents/com.ihv.map-port-forwards.plist, copies the runtime wrapper to
#   ~/Library/Scripts/ihv-map/run-map-port-forwards.sh, creates the log/config directories, and
#   unloads any previously loaded copy of the agent. It does not start the agent or create a
#   Kubernetes resource.
#
# Exit behavior:
#   Exits nonzero on a filesystem or command failure. Missing kubectl/rclone are warnings because
#   installation can precede tool installation; the LaunchAgent will not provide that service
#   until the missing tool is available.

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"
agent_dir="${HOME}/Library/LaunchAgents"
logs_dir="${HOME}/Library/Logs/ihv"
scripts_dir="${HOME}/Library/Scripts/ihv-map"
env_file="${HOME}/.config/ihv/map-port-forwards.env"
label="com.ihv.map-port-forwards"
plist="${agent_dir}/${label}.plist"

missing=()
command -v kubectl >/dev/null 2>&1 || missing+=("kubectl")
command -v rclone >/dev/null 2>&1 || missing+=("rclone")

if [[ ${#missing[@]} -gt 0 ]]; then
    echo "WARNING: missing tools: ${missing[*]}" >&2
    echo "Install missing tools before relying on the LaunchAgent." >&2
fi

mkdir -p "${agent_dir}" "${logs_dir}" "${scripts_dir}" "$(dirname "${env_file}")"

if [[ ! -f "${env_file}" ]]; then
  # Seed a writable env file once so operators can change ports or namespaces without editing the
  # installed LaunchAgent plist or the copied wrapper script.
    cat >"${env_file}" <<'EOF'
# IHV map local access tunnels.
# Re-run install.sh, or unload and manually start com.ihv.map-port-forwards after editing.

MAP_NAMESPACE=ihv-cenic
MAP_PORT_FORWARD_ADDRESS=127.0.0.1

MAP_DAGSTER_LOCAL_PORT=13000
MAP_STAC_API_LOCAL_PORT=8080
MAP_POSTGIS_LOCAL_PORT=15432

# Dagster report PVC access. The map-dagster-pvc rclone remote should point at:
#   https://ihv-dagster-webdav.nrp-nautilus.io
MAP_DAGSTER_REPORTS_MOUNT_ENABLED=1
MAP_DAGSTER_REPORTS_REMOTE=map-dagster-pvc:map-ingestion/reports
MAP_DAGSTER_REPORTS_MOUNT_POINT=${HOME}/mnt/map-dagster-reports
MAP_DAGSTER_REPORTS_VOLNAME=map-dagster-reports

# Delay before restarting an individual kubectl port-forward after it exits.
MAP_PORT_FORWARD_RESTART_SECONDS=5
EOF
    chmod 600 "${env_file}"
    echo "Created env file: ${env_file}"
else
    echo "Existing env file found: ${env_file} (not modified)"
fi

if ! grep -q '^MAP_DAGSTER_REPORTS_MOUNT_ENABLED=' "${env_file}"; then
    {
        printf '\n'
        printf '# Dagster reports access through the persistent ihv-dagster-webdav endpoint.\n'
        printf 'MAP_DAGSTER_REPORTS_MOUNT_ENABLED=1\n'
        printf 'MAP_DAGSTER_REPORTS_REMOTE=map-dagster-pvc:map-ingestion/reports\n'
        printf "MAP_DAGSTER_REPORTS_MOUNT_POINT=\${HOME}/mnt/map-dagster-reports\n"
        printf 'MAP_DAGSTER_REPORTS_VOLNAME=map-dagster-reports\n'
    } >>"${env_file}"
    echo "Added Dagster report PVC mount settings to ${env_file}"
fi

if ! grep -q '^MAP_PORT_FORWARD_RESTART_SECONDS=' "${env_file}"; then
    {
        printf '\n'
        printf '# Delay before restarting an individual kubectl port-forward after it exits.\n'
        printf 'MAP_PORT_FORWARD_RESTART_SECONDS=5\n'
    } >>"${env_file}"
    echo "Added MAP_PORT_FORWARD_RESTART_SECONDS to ${env_file}"
fi

# Copy the runtime wrapper into ~/Library/Scripts so the LaunchAgent points at a stable path even
# if the repo is moved or the template directory is not the launchd working directory.
cp "${here}/run-map-port-forwards.sh" "${scripts_dir}/run-map-port-forwards.sh"
chmod +x "${scripts_dir}/run-map-port-forwards.sh"

sed \
    -e "s|@@REPO_ROOT@@|${repo_root}|g" \
    -e "s|@@LOGS_DIR@@|${logs_dir}|g" \
    -e "s|@@SCRIPTS_DIR@@|${scripts_dir}|g" \
    "${here}/${label}.plist.tpl" >"${plist}"

uid="$(id -u)"
# Replace any prior loaded copy first so reruns update the agent in place instead of creating a
# stale launchd definition that still points at older paths or log locations.
launchctl bootout "gui/${uid}/${label}" >/dev/null 2>&1 || true

cat <<EOF
Installed manual LaunchAgent plist: ${plist}

Start local map access only when needed:
  launchctl bootstrap gui/${uid} ${plist}
  launchctl kickstart -k gui/${uid}/${label}

Stop local map access:
  launchctl bootout gui/${uid}/${label}

When running:
  Dagster:      http://127.0.0.1:${MAP_DAGSTER_LOCAL_PORT:-13000}
  STAC API:     http://127.0.0.1:${MAP_STAC_API_LOCAL_PORT:-8080}
  PostGIS:      postgresql://127.0.0.1:${MAP_POSTGIS_LOCAL_PORT:-15432}/ihv-cenic
  Reports PVC:  ${MAP_DAGSTER_REPORTS_MOUNT_POINT:-${HOME}/mnt/map-dagster-reports}

Logs:
  tail -f ${logs_dir}/ihv-map-port-forwards.log

Status when loaded:
  launchctl print gui/${uid}/${label}
EOF
