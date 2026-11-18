#!/usr/bin/env bash
# Purpose: Deploy the durable local ChirpStack archive to the Mac Studio over SSH.
# Usage: ./sensors/chirpstack/deploy_local_archive.sh [local-rollout-report.json]
# Environment: IHV_CHIRPSTACK_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the target
#   host. External replay stays off until you set IHV_ARCHIVE_REPLAY_ENABLED.
# Side effects: Copies the archive bundle to the remote host and writes the rollout report.
# Exit: 2 when the remote rollout report is missing.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_CHIRPSTACK_SSH_BIND_ADDRESS:-}
remote_bundle=/Users/ihv/chirpstack-docker/local-archive/repo
remote_report=/Users/ihv/chirpstack-docker/local-archive/rollout.json
local_report=${1:-tmp/tasks/sensors/chirpstack/evidence/local-archive-rollout.json}
ssh_options=(
  -i "$identity"
  -o BatchMode=yes
  -o ConnectTimeout=10
  -o StrictHostKeyChecking=accept-new
)
rsync_ssh="ssh -i '$identity' -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
if [[ -n "$bind_address" ]]; then
  ssh_options+=(-o "BindAddress=$bind_address")
  printf -v rsync_ssh '%s -o BindAddress=%q' "$rsync_ssh" "$bind_address"
fi

cd "$repo_root"
# shellcheck disable=SC1091
source k8s/failure_logging/failure_logging_asset_paths.sh

alert_assets=()
while IFS= read -r relative_path; do
  alert_assets+=("$relative_path")
done < <(failure_alert_asset_paths)

printf -v remote_prepare 'mkdir -p %q %q %q' \
  "$remote_bundle/sensors/chirpstack" \
  "$remote_bundle/sensors/influxdb" \
  "$remote_bundle/scripts"
# The fully shell-quoted command is intentionally assembled on the trusted client.
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_prepare"
rsync -aR \
  --exclude __pycache__ \
  --exclude '*.pyc' \
  -e "$rsync_ssh" \
  sensors/transport/http_transport.py \
  sensors/chirpstack/__init__.py \
  sensors/chirpstack/dragino_history_codec.py \
  sensors/chirpstack/sensor_telemetry_safety.py \
  sensors/chirpstack/local_archive \
  sensors/influxdb/line_protocol.py \
  common/values/numeric_values.py \
  "${alert_assets[@]}" \
  "$remote_user@$remote_host:$remote_bundle/"
remote_path=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin:/usr/sbin:/sbin
case ${IHV_ARCHIVE_REPLAY_ENABLED:-false} in
  true) replay_option=' --enable-replay' ;;
  false) replay_option= ;;
  *)
    echo "IHV_ARCHIVE_REPLAY_ENABLED must be true or false" >&2
    exit 2
    ;;
esac
printf -v remote_install \
  'export PATH=%q; cd %q && python3 -m sensors.chirpstack.local_archive.install --repo-root %q --apply --report %q%s' \
  "$remote_path" \
  "$remote_bundle" \
  "$remote_bundle" \
  "$remote_report" \
  "$replay_option"
# The fully shell-quoted command is intentionally assembled on the trusted client.
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_install"
scp "${ssh_options[@]}" \
  "$remote_user@$remote_host:$remote_report" \
  "$repo_root/$local_report"
