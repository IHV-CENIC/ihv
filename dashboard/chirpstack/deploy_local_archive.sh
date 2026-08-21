#!/usr/bin/env bash
# Deploy the durable local ChirpStack archive; external replay requires explicit opt-in.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio.local}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
remote_bundle=/Users/ihv/chirpstack-docker/local-archive/repo
remote_report=/Users/ihv/chirpstack-docker/local-archive/rollout.json
local_report=${1:-dashboard/chirpstack/reconciliation/local-archive-rollout.json}
ssh_options=(
  -i "$identity"
  -o BatchMode=yes
  -o ConnectTimeout=10
  -o StrictHostKeyChecking=accept-new
)

cd "$repo_root"

printf -v remote_prepare 'mkdir -p %q %q' \
  "$remote_bundle/dashboard/chirpstack" \
  "$remote_bundle/dashboard/influxdb"
# The fully shell-quoted command is intentionally assembled on the trusted client.
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_prepare"
rsync -aR \
  --exclude __pycache__ \
  --exclude '*.pyc' \
  -e "ssh -i '$identity' -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new" \
  dashboard/chirpstack/__init__.py \
  dashboard/chirpstack/local_archive \
  dashboard/influxdb/line_protocol.py \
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
  'export PATH=%q; cd %q && python3 -m dashboard.chirpstack.local_archive.install --repo-root %q --apply --report %q%s' \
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
