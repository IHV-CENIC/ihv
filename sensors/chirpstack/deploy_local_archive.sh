#!/usr/bin/env bash
# Purpose: Deploy the durable local ChirpStack archive to the Mac Studio over SSH.
# Usage: ./sensors/chirpstack/deploy_local_archive.sh [local-rollout-report.json]
# Environment: IHV_CHIRPSTACK_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the target
#   host. External replay stays off until you set IHV_ARCHIVE_REPLAY_ENABLED.
# Side effects: Copies the archive bundle to the remote host and writes the rollout report.
# Exit: 2 when IHV_ARCHIVE_REPLAY_ENABLED is neither true nor false. Nothing changes remotely.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_CHIRPSTACK_SSH_BIND_ADDRESS:-}
remote_bundle=/Users/ihv/chirpstack-docker/local-archive/repo
remote_report=/Users/ihv/chirpstack-docker/local-archive/rollout.json
local_report=${1:-tmp/tasks/sensors/chirpstack/evidence/local-archive-rollout.json}
case ${IHV_ARCHIVE_REPLAY_ENABLED:-false} in
  true) replay_option=--enable-replay ;;
  false) replay_option= ;;
  *)
    echo "IHV_ARCHIVE_REPLAY_ENABLED must be true or false" >&2
    exit 2
    ;;
esac

cd "$repo_root"
# shellcheck source=../../k8s/failure_logging/remote_mac_launchagent.sh
source k8s/failure_logging/remote_mac_launchagent.sh
remote_mac_init "$remote_user@$remote_host" "$identity" "$bind_address" "$remote_bundle"

remote_mac_sync \
  sensors/transport/http_transport.py \
  sensors/chirpstack/__init__.py \
  sensors/chirpstack/dragino_history_codec.py \
  sensors/chirpstack/sensor_telemetry_safety.py \
  sensors/chirpstack/local_archive \
  sensors/influxdb/line_protocol.py \
  common/io/private_files.py \
  common/values/numeric_values.py
remote_path=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin:/usr/sbin:/sbin
# The remote shell splits the empty or single-word replay option on purpose.
# shellcheck disable=SC2016
remote_mac_run /bin/sh -c 'export PATH="$1"; cd "$2" && python3 -m sensors.chirpstack.local_archive.install --repo-root "$2" --apply --report "$3" $4' \
  sh \
  "$remote_path" \
  "$remote_bundle" \
  "$remote_report" \
  "$replay_option"
scp "${remote_mac_ssh_options[@]}" \
  "$remote_mac_target:$remote_report" \
  "$repo_root/$local_report"
