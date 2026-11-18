#!/usr/bin/env bash
# Purpose: Deploy the minute-level Mac Studio archive watchdog.
# Usage: ./sensors/chirpstack/deploy_local_archive_watchdog.sh
# Environment: IHV_CHIRPSTACK_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the target
#   host. IHV_WATCHDOG_SMTP_NAMESPACE and _SECRET name the copied SMTP credential.
#   IHV_WATCHDOG_HEARTBEAT_NAMESPACE and _SECRET name the heartbeat credential.
#   IHV_ARCHIVE_QOS_CUTOFF pins the rollout cutoff.
#   IHV_WATCHDOG_VALIDATE_EMAIL sends one test alert.
# Side effects: Installs the runner, environment file, and LaunchAgent. The archive services
#   keep running throughout.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_CHIRPSTACK_SSH_BIND_ADDRESS:-}
smtp_namespace=${IHV_WATCHDOG_SMTP_NAMESPACE:-nrp-thingsboard}
smtp_secret=${IHV_WATCHDOG_SMTP_SECRET:-ihv-prometheus-email-smtp}
heartbeat_namespace=${IHV_WATCHDOG_HEARTBEAT_NAMESPACE:-ihv-cenic}
heartbeat_secret=${IHV_WATCHDOG_HEARTBEAT_SECRET:-map-sensor-ingestion-runtime}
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
if [[ -n "$bind_address" ]]; then
  ssh_options+=(-o "BindAddress=$bind_address")
  printf -v rsync_ssh '%s -o BindAddress=%q' "$rsync_ssh" "$bind_address"
fi
temporary_directory=$(mktemp -d "${TMPDIR:-/tmp}/ihv-watchdog.XXXXXX")
trap 'rm -rf "$temporary_directory"' EXIT

cd "$repo_root"
# shellcheck disable=SC1091
source k8s/failure_logging/failure_logging_asset_paths.sh

if [[ -z "$qos_cutoff" ]]; then
  qos_cutoff=$(python3 -c '
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
print(value["post_deploy_verification"]["verified_at"])
' tmp/tasks/sensors/chirpstack/evidence/local-archive-rollout.json)
fi

secret_json="$temporary_directory/smtp-secret.json"
heartbeat_secret_json="$temporary_directory/heartbeat-secret.json"
watchdog_env="$temporary_directory/chirpstack-watchdog.env"
umask 077
kubectl -n "$smtp_namespace" get secret "$smtp_secret" -o json >"$secret_json"
kubectl -n "$heartbeat_namespace" get secret "$heartbeat_secret" -o json \
  >"$heartbeat_secret_json"
python3 - \
  "$secret_json" \
  "$heartbeat_secret_json" \
  "$watchdog_env" \
  "$qos_cutoff" <<'PY'
import base64
import json
import shlex
import sys

source_path, heartbeat_source_path, target_path, qos_cutoff = sys.argv[1:]
data = json.load(open(source_path, encoding="utf-8")).get("data", {})
heartbeat_data = json.load(open(heartbeat_source_path, encoding="utf-8")).get("data", {})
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
if "SENSOR_INGESTION_TOKEN" not in heartbeat_data:
    raise SystemExit("Heartbeat Secret is missing SENSOR_INGESTION_TOKEN")
values = {
    key: base64.b64decode(data[key], validate=True).decode("utf-8") for key in keys
}
values.update(
    {
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
        "FAILURE_ALERT_AUDIT_REQUIRED": "1",
        "FAILURE_ALERT_AUDIT_URL": (
            "https://map-ihv-cenic.nrp-nautilus.io/"
            "alert-delivery-audit?event=alert_delivery"
        ),
        "FAILURE_ALERT_AUDIT_TOKEN": base64.b64decode(
            heartbeat_data["SENSOR_INGESTION_TOKEN"], validate=True
        ).decode("utf-8"),
        "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS": "5",
        "FAILURE_ALERT_AUDIT_ATTEMPTS": "2",
        "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS": "1",
        "SMTP_TIMEOUT_SECONDS": "30",
        "IHV_ARCHIVE_QOS_CUTOFF": qos_cutoff,
        "IHV_ARCHIVE_RECEIPT_MAX_AGE_SECONDS": "180",
        "IHV_ARCHIVE_BACKLOG_MAX_AGE_SECONDS": "300",
        "IHV_ARCHIVE_BACKLOG_MAX_COUNT": "300",
        "IHV_ARCHIVE_DISK_MAX_PERCENT": "85",
        "IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS": "900",
        "IHV_NIGHTLY_UPLOAD_MAX_AGE_SECONDS": "129600",
        "IHV_NEXTCLOUD_UNSORTED_ROOT": "/Volumes/ihv-studio-ext/IHV-UPLOAD/_unsorted",
        "IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS": "21600",
        "IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS": "86400",
        "IHV_ARCHIVE_HEARTBEAT_URL": (
            "https://map-ihv-cenic.nrp-nautilus.io/"
            "chirpstack-integration/watchdog-heartbeat"
        ),
        "IHV_ARCHIVE_HEARTBEAT_TOKEN": base64.b64decode(
            heartbeat_data["SENSOR_INGESTION_TOKEN"], validate=True
        ).decode("utf-8"),
        "IHV_ARCHIVE_HEARTBEAT_TIMEOUT_SECONDS": "15",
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
  "$remote_bundle/sensors/chirpstack/local_archive" \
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
  sensors/chirpstack/__init__.py \
  sensors/chirpstack/local_archive/__init__.py \
  sensors/chirpstack/local_archive/schema.py \
  sensors/chirpstack/local_archive/compose_commands.py \
  sensors/chirpstack/local_archive/watchdog.py \
  sensors/chirpstack/local_archive/watchdog_checks.py \
  sensors/chirpstack/local_archive/watchdog_state_checks.py \
  sensors/chirpstack/local_archive/watchdog_compose_checks.py \
  sensors/chirpstack/local_archive/watchdog_contracts.py \
  sensors/chirpstack/local_archive/nextcloud_temp_audit.py \
  sensors/chirpstack/local_archive/run_watchdog.sh \
  sensors/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist \
  common/values/time_helpers.py \
  storage/diagnostics/nextcloud_temp_files.py \
  "${alert_assets[@]}" \
  "$remote_user@$remote_host:$remote_bundle/"
scp "${ssh_options[@]}" "$watchdog_env" "$remote_user@$remote_host:$remote_env.new"

# The single-quoted format intentionally leaves the remote uid expansion for the Mac.
# shellcheck disable=SC2016
printf -v remote_install \
  'set -e; chmod 700 %q; chmod 600 %q; mv %q %q; install -m 0755 %q %q; install -m 0644 %q %q; %q || true; uid=$(id -u); launchctl bootout "gui/$uid/%s" >/dev/null 2>&1 || true; launchctl bootstrap "gui/$uid" %q; launchctl enable "gui/$uid/%s"; launchctl kickstart -k "gui/$uid/%s"; sleep 2; launchctl print "gui/$uid/%s"' \
  "/Users/ihv/.config/ihv" \
  "$remote_env.new" \
  "$remote_env.new" \
  "$remote_env" \
  "$remote_bundle/sensors/chirpstack/local_archive/run_watchdog.sh" \
  "$remote_runner" \
  "$remote_bundle/sensors/chirpstack/local_archive/com.ihv.chirpstack-archive-watchdog.plist" \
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
