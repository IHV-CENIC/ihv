#!/usr/bin/env bash
# Deploy the minute-level Mac Studio archive watchdog without restarting archive services.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio.local}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
smtp_namespace=${IHV_WATCHDOG_SMTP_NAMESPACE:-nrp-thingsboard}
smtp_secret=${IHV_WATCHDOG_SMTP_SECRET:-ihv-prometheus-email-smtp}
remote_bundle=/Users/ihv/chirpstack-docker/local-archive/repo
remote_env=/Users/ihv/.config/ihv/chirpstack-watchdog.env
remote_runner=/Users/ihv/Library/Scripts/ihv/run-chirpstack-archive-watchdog.sh
remote_plist=/Users/ihv/Library/LaunchAgents/com.ihv.chirpstack-archive-watchdog.plist
qos_cutoff=${IHV_ARCHIVE_QOS_CUTOFF:-}
ssh_options=(
  -i "$identity"
  -o BatchMode=yes
  -o ConnectTimeout=10
  -o StrictHostKeyChecking=accept-new
)
rsync_ssh="ssh -i '$identity' -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new"
temporary_directory=$(mktemp -d "${TMPDIR:-/tmp}/ihv-watchdog.XXXXXX")
trap 'rm -rf "$temporary_directory"' EXIT

cd "$repo_root"
# shellcheck disable=SC1091
source scripts/failure_logging_asset_paths.sh

if [[ -z "$qos_cutoff" ]]; then
  qos_cutoff=$(python3 -c '
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
print(value["post_deploy_verification"]["verified_at"])
' dashboard/chirpstack/reconciliation/local-archive-rollout.json)
fi

secret_json="$temporary_directory/smtp-secret.json"
watchdog_env="$temporary_directory/chirpstack-watchdog.env"
umask 077
kubectl -n "$smtp_namespace" get secret "$smtp_secret" -o json >"$secret_json"
python3 - "$secret_json" "$watchdog_env" "$qos_cutoff" <<'PY'
import base64
import json
import shlex
import sys

source_path, target_path, qos_cutoff = sys.argv[1:]
data = json.load(open(source_path, encoding="utf-8")).get("data", {})
keys = (
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SECURITY",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "ALERT_EMAIL_TO",
)
missing = [key for key in keys if key not in data]
if missing:
    raise SystemExit("SMTP Secret is missing required keys: " + ", ".join(missing))
values = {
    key: base64.b64decode(data[key], validate=True).decode("utf-8") for key in keys
}
values.update(
    {
        "SMTP_TIMEOUT_SECONDS": "30",
        "IHV_ARCHIVE_QOS_CUTOFF": qos_cutoff,
        "IHV_ARCHIVE_RECEIPT_MAX_AGE_SECONDS": "180",
        "IHV_ARCHIVE_BACKLOG_MAX_AGE_SECONDS": "300",
        "IHV_ARCHIVE_BACKLOG_MAX_COUNT": "300",
        "IHV_ARCHIVE_DISK_MAX_PERCENT": "85",
    }
)
with open(target_path, "w", encoding="utf-8") as handle:
    for key, value in values.items():
        handle.write(f"{key}={shlex.quote(value)}\n")
PY

alert_assets=()
while IFS= read -r relative_path; do
  alert_assets+=("$relative_path")
done < <(failure_alert_asset_paths)

printf -v remote_prepare \
  'mkdir -p %q %q %q %q %q' \
  "$remote_bundle/dashboard/chirpstack/local_archive" \
  "$remote_bundle/scripts" \
  "/Users/ihv/.config/ihv" \
  "/Users/ihv/Library/Scripts/ihv" \
  "/Users/ihv/Library/Logs/ihv"
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_prepare"
rsync -aR \
  --exclude __pycache__ \
  --exclude '*.pyc' \
  -e "$rsync_ssh" \
  dashboard/chirpstack/__init__.py \
  dashboard/chirpstack/local_archive/__init__.py \
  dashboard/chirpstack/local_archive/watchdog.py \
  dashboard/chirpstack/local_archive/run_watchdog.sh \
  dashboard/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist \
  "${alert_assets[@]}" \
  "$remote_user@$remote_host:$remote_bundle/"
scp "${ssh_options[@]}" "$watchdog_env" "$remote_user@$remote_host:$remote_env.new"

# The single-quoted format intentionally leaves the remote uid expansion for the Mac.
# shellcheck disable=SC2016
printf -v remote_install \
  'set -e; chmod 700 %q; chmod 600 %q; mv %q %q; install -m 0755 %q %q; install -m 0644 %q %q; %q; uid=$(id -u); launchctl bootout "gui/$uid/%s" >/dev/null 2>&1 || true; launchctl bootstrap "gui/$uid" %q; launchctl enable "gui/$uid/%s"; launchctl kickstart -k "gui/$uid/%s"; sleep 2; launchctl print "gui/$uid/%s"' \
  "/Users/ihv/.config/ihv" \
  "$remote_env.new" \
  "$remote_env.new" \
  "$remote_env" \
  "$remote_bundle/dashboard/chirpstack/local_archive/run_watchdog.sh" \
  "$remote_runner" \
  "$remote_bundle/dashboard/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist" \
  "$remote_plist" \
  "$remote_runner" \
  "com.ihv.chirpstack-archive-watchdog" \
  "$remote_plist" \
  "com.ihv.chirpstack-archive-watchdog" \
  "com.ihv.chirpstack-archive-watchdog" \
  "com.ihv.chirpstack-archive-watchdog"
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_install"

if [[ ${IHV_WATCHDOG_VALIDATE_EMAIL:-false} == true ]]; then
  printf -v remote_validate '%q --validate-alert-delivery' "$remote_runner"
  # shellcheck disable=SC2029
  ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_validate"
fi

echo "Mac Studio archive watchdog deployed without restarting ChirpStack or either broker."
