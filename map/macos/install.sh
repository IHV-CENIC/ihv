#!/usr/bin/env bash
# Install the local macOS LaunchAgent for IHV map service port-forwards.
#
# Usage:
#   map/macos/install.sh
#
# The installer writes the LaunchAgent plist, seeds the per-user env file used by
# run-map-port-forwards.sh, copies the wrapper into ~/Library/Scripts so launchd can keep a
# stable absolute script path, and then bootstraps the agent immediately.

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
# Re-run or restart com.ihv.map-port-forwards after editing.

MAP_NAMESPACE=ihv-cenic
MAP_PORT_FORWARD_ADDRESS=127.0.0.1

MAP_DAGSTER_LOCAL_PORT=13000
MAP_STAC_API_LOCAL_PORT=8080
MAP_POSTGIS_LOCAL_PORT=15432
EOF
    chmod 600 "${env_file}"
    echo "Created env file: ${env_file}"
else
    echo "Existing env file found: ${env_file} (not modified)"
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
launchctl bootstrap "gui/${uid}" "${plist}"
launchctl enable "gui/${uid}/${label}" >/dev/null 2>&1 || true
launchctl kickstart -k "gui/${uid}/${label}" >/dev/null 2>&1 || true

cat <<EOF
Installed LaunchAgent: ${plist}

Local map access:
  Dagster:      http://127.0.0.1:${MAP_DAGSTER_LOCAL_PORT:-13000}
  STAC API:     http://127.0.0.1:${MAP_STAC_API_LOCAL_PORT:-8080}
  PostGIS:      postgresql://127.0.0.1:${MAP_POSTGIS_LOCAL_PORT:-15432}/ihv-cenic

Logs:
  tail -f ${logs_dir}/ihv-map-port-forwards.log

Status:
  launchctl print gui/${uid}/${label}
EOF
