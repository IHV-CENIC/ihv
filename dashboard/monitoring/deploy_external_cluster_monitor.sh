#!/usr/bin/env bash
# Purpose: Deploy the independent Prometheus and Alertmanager monitor to the Mac Studio.
# Usage: ./dashboard/monitoring/deploy_external_cluster_monitor.sh
# Environment: IHV_EXTERNAL_MONITOR_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the
#   target host. _SMTP_NAMESPACE and _SMTP_SECRET name the copied SMTP credential.
#   _AUDIT_NAMESPACE, _AUDIT_SECRET, and _AUDIT_URL name the audit credential and endpoint.
#   IHV_EXTERNAL_MONITOR_VALIDATE_EMAIL sends one test alert.
# Side effects: Installs the runner, environment file, and LaunchAgent on the remote host.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_EXTERNAL_MONITOR_SSH_HOST:-ihv-mac-studio.localdomain}
remote_user=${IHV_EXTERNAL_MONITOR_SSH_USER:-ihv}
identity=${IHV_EXTERNAL_MONITOR_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_EXTERNAL_MONITOR_SSH_BIND_ADDRESS:-}
smtp_namespace=${IHV_EXTERNAL_MONITOR_SMTP_NAMESPACE:-nrp-thingsboard}
smtp_secret=${IHV_EXTERNAL_MONITOR_SMTP_SECRET:-ihv-prometheus-email-smtp}
audit_namespace=${IHV_EXTERNAL_MONITOR_AUDIT_NAMESPACE:-nrp-thingsboard}
audit_secret=${IHV_EXTERNAL_MONITOR_AUDIT_SECRET:-ihv-chirpstack-archive-deadman-token}
audit_url=${IHV_EXTERNAL_MONITOR_AUDIT_URL:-https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration?event=alert_delivery}
remote_bundle=/Users/ihv/.local/share/ihv/external-cluster-monitor/repo
remote_env=/Users/ihv/.config/ihv/external-cluster-monitor.env
remote_runner=/Users/ihv/Library/Scripts/ihv/run-external-cluster-monitor.sh
remote_plist=/Users/ihv/Library/LaunchAgents/com.ihv.external-cluster-monitor.plist
if [[ -z ${IHV_EXTERNAL_MONITOR_SSH_HOST:-} ]] \
  && command -v dscacheutil >/dev/null \
  && ! dscacheutil -q host -a name "$remote_host" | grep -q '^ip_address:'; then
  remote_host=ihv-mac-studio.local
fi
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

temporary_directory=$(mktemp -d "${TMPDIR:-/tmp}/ihv-external-monitor.XXXXXX")
trap 'rm -rf "$temporary_directory"' EXIT

cd "$repo_root"
# shellcheck disable=SC1091
source scripts/failure_logging_asset_paths.sh

secret_json="$temporary_directory/smtp-secret.json"
audit_secret_json="$temporary_directory/audit-secret.json"
monitor_env="$temporary_directory/external-cluster-monitor.env"
umask 077
kubectl -n "$smtp_namespace" get secret "$smtp_secret" -o json >"$secret_json"
kubectl -n "$audit_namespace" get secret "$audit_secret" -o json >"$audit_secret_json"
python3 - "$secret_json" "$audit_secret_json" "$monitor_env" "$audit_url" <<'PY'
import base64
import json
import shlex
import sys

source_path, audit_source_path, target_path, audit_url = sys.argv[1:]
data = json.load(open(source_path, encoding="utf-8")).get("data", {})
audit_data = json.load(open(audit_source_path, encoding="utf-8")).get("data", {})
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
if "SENSOR_INGESTION_TOKEN" not in audit_data:
    raise SystemExit("Alert audit Secret is missing SENSOR_INGESTION_TOKEN")
values = {
    key: base64.b64decode(data[key], validate=True).decode("utf-8") for key in keys
}
values.update(
    {
        "FAILURE_ALERT_AUDIT_REQUIRED": "1",
        "FAILURE_ALERT_AUDIT_URL": audit_url,
        "FAILURE_ALERT_AUDIT_TOKEN": base64.b64decode(
            audit_data["SENSOR_INGESTION_TOKEN"], validate=True
        ).decode("utf-8"),
        "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS": "5",
        "FAILURE_ALERT_AUDIT_ATTEMPTS": "2",
        "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS": "1",
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1",
        "SEND_RECOVERY_ALERTS": "1",
        "SMTP_TIMEOUT_SECONDS": "30",
        "IHV_EXTERNAL_MONITOR_TIMEOUT_SECONDS": "10",
        "IHV_EXTERNAL_RULE_EVALUATION_MAX_AGE_SECONDS": "120",
        "IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS": "420",
        "IHV_EXTERNAL_FAILURE_CONFIRMATIONS": "2",
        "IHV_EXTERNAL_RECOVERY_CONFIRMATIONS": "3",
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
  "$remote_bundle/scripts" \
  "$remote_bundle/dashboard/monitoring" \
  "/Users/ihv/.config/ihv" \
  "/Users/ihv/Library/Scripts/ihv" \
  "/Users/ihv/Library/Logs/ihv"
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_prepare"
rsync -aR \
  --exclude __pycache__ \
  --exclude '*.pyc' \
  -e "$rsync_ssh" \
  scripts/external_cluster_monitor.py \
  dashboard/monitoring/run_external_cluster_monitor.sh \
  dashboard/monitoring/com.ihv.external-cluster-monitor.plist \
  "${alert_assets[@]}" \
  "$remote_user@$remote_host:$remote_bundle/"
scp "${ssh_options[@]}" "$monitor_env" "$remote_user@$remote_host:$remote_env.new"

# The single-quoted format intentionally leaves the remote uid expansion for the Mac.
# shellcheck disable=SC2016
printf -v remote_install \
  'set -e; chmod 700 %q; chmod 600 %q; mv %q %q; install -m 0755 %q %q; install -m 0644 %q %q; uid=$(id -u); launchctl bootout "gui/$uid/%s" >/dev/null 2>&1 || true; launchctl bootstrap "gui/$uid" %q; launchctl enable "gui/$uid/%s"; launchctl kickstart -k "gui/$uid/%s"; sleep 2; launchctl print "gui/$uid/%s"' \
  "/Users/ihv/.config/ihv" \
  "$remote_env.new" \
  "$remote_env.new" \
  "$remote_env" \
  "$remote_bundle/dashboard/monitoring/run_external_cluster_monitor.sh" \
  "$remote_runner" \
  "$remote_bundle/dashboard/monitoring/com.ihv.external-cluster-monitor.plist" \
  "$remote_plist" \
  "com.ihv.external-cluster-monitor" \
  "$remote_plist" \
  "com.ihv.external-cluster-monitor" \
  "com.ihv.external-cluster-monitor" \
  "com.ihv.external-cluster-monitor"
# shellcheck disable=SC2029
ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_install"

if [[ ${IHV_EXTERNAL_MONITOR_VALIDATE_EMAIL:-false} == true ]]; then
  printf -v remote_validate '%q --validate-alert-delivery' "$remote_runner"
  # shellcheck disable=SC2029
  ssh "${ssh_options[@]}" "$remote_user@$remote_host" "$remote_validate"
fi

echo "External Prometheus and Alertmanager monitor deployed on the Mac Studio."
